"""
RAGShield — Core RL Environment
=================================
Implements the OpenEnv-compliant step/reset/state interface.
Sessions are stored in-memory; each session_id maps to a RAGShieldState.
"""

from __future__ import annotations

import logging
import random
import uuid
from typing import Optional

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import (
    ActionType,
    DomainType,
    RAGShieldAction,
    RAGShieldObservation,
    RAGShieldState,
    ResetResult,
    StepResult,
    TaskID,
)
from server.data import SyntheticDataGenerator
from server.rag_providers import RAGProviderFactory
from server.rewards import RAGShieldRewardFunction
from server.tasks import TASK_DEFINITIONS, compute_grader_score, get_task_definition

logger = logging.getLogger(__name__)

_data_gen = SyntheticDataGenerator()
_reward_fn = RAGShieldRewardFunction()


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

class RAGShieldEnvironment:
    """
    Core OpenEnv-compliant RL environment for RAGShield.

    Session lifecycle
    -----------------
    1. Client calls ``reset()`` → receives a session_id and initial observation.
    2. Client calls ``step(session_id, action)`` repeatedly.
    3. When ``done=True`` the episode ends; ``state()`` returns the full result.

    Thread safety
    -------------
    Sessions are stored in a plain dict.  For production concurrency use an
    external store (Redis etc.); for the hackathon, single-process is fine.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, RAGShieldState] = {}

    # ------------------------------------------------------------------
    # reset
    # ------------------------------------------------------------------

    def reset(
        self,
        task_id: TaskID,
        domain: Optional[DomainType] = None,
        seed: Optional[int] = None,
    ) -> ResetResult:
        """
        Start a new episode.

        Parameters
        ----------
        task_id:
            Which of the three tasks to run.
        domain:
            Knowledge domain.  If None, a random domain is selected
            (FINANCIAL for EASY, random FINANCIAL/MEDICAL for MEDIUM,
            all three for HARD).
        seed:
            Random seed for full reproducibility.

        Returns
        -------
        ResetResult
        """
        session_id = str(uuid.uuid4())
        seed = seed if seed is not None else random.randint(0, 10_000)
        rng = random.Random(seed)

        task_def = get_task_definition(task_id)

        # Resolve domain
        if domain is None:
            if task_id == TaskID.EASY:
                domain = DomainType.FINANCIAL
            elif task_id == TaskID.MEDIUM:
                domain = rng.choice([DomainType.FINANCIAL, DomainType.MEDICAL])
            else:  # HARD — will cycle domains per sub-query; start with FINANCIAL
                domain = DomainType.FINANCIAL

        # Generate episode
        episode_config = _data_gen.generate_episode(task_id, domain, seed=seed)

        if task_id == TaskID.HARD:
            sub_queries = episode_config.get("sub_queries", [])
            if sub_queries:
                domain = sub_queries[0].get("domain", domain)

        # Get RAG provider
        provider = RAGProviderFactory.get_provider(domain)

        # Retrieve documents
        query = episode_config["user_query"]
        all_docs = episode_config.get("all_documents", episode_config.get("relevant_documents", []))
        # Use pre-built docs (already seeded) — skip live retrieval call for determinism
        retrieved_docs = all_docs

        # Generate RAG answer with hallucinations
        num_h = episode_config["num_hallucinations"]
        relevant_docs = episode_config.get("relevant_documents", [])
        rag_answer = provider.generate(
            query=query,
            documents=relevant_docs,
            num_hallucinations=num_h,
            seed=seed,
        )

        # Build ground truth from episode config
        ground_truth = episode_config["ground_truth_answer"]
        hallucinated_indices = rag_answer.hallucination_indices

        # Strip hallucination_indices from agent-visible answer
        agent_visible_answer = rag_answer.model_copy(update={"hallucination_indices": []})

        max_steps = task_def["budget"]

        obs = RAGShieldObservation(
            session_id=session_id,
            task_id=task_id,
            domain=domain,
            step=0,
            max_steps=max_steps,
            budget_remaining=max_steps,
            user_query=query,
            reformulated_query=None,
            retrieved_documents=retrieved_docs,
            rag_answer=agent_visible_answer,
            actions_taken=[],
            current_score=0.0,
            last_action_feedback="Episode started. Analyze the RAG answer and verify its claims.",
            task_description=task_def["description"],
            task_progress=0.0,
        )

        state = RAGShieldState(
            session_id=session_id,
            task_id=task_id,
            domain=domain,
            step=0,
            done=False,
            total_reward=0.0,
            ground_truth_answer=ground_truth,
            hallucinated_sentences=hallucinated_indices,
            claims_correctly_flagged=[],
            claims_incorrectly_flagged=[],
            answer_approved=False,
            answer_rewritten=False,
            final_answer_sent=None,
            grader_score=0.0,
            metrics={},
            current_observation=obs,
            episode_config=episode_config,
            selected_doc_indices=None,
            query_reformulated=False,
            sub_query_index=0,
            sub_query_scores=[],
            actions_this_sub_query=0,
        )

        self._sessions[session_id] = state

        logger.info(
            "Reset: session=%s task=%s domain=%s seed=%d hallucinations=%d",
            session_id, task_id, domain, seed, num_h,
        )

        return ResetResult(
            observation=obs,
            session_id=session_id,
            task_id=task_id,
            task_description=task_def["description"],
        )

    # ------------------------------------------------------------------
    # step
    # ------------------------------------------------------------------

    def step(self, session_id: str, action: RAGShieldAction) -> StepResult:
        """
        Execute one action and advance the episode.

        Parameters
        ----------
        session_id:
            Identifies the active session.
        action:
            The agent's chosen action.

        Returns
        -------
        StepResult
        """
        if session_id not in self._sessions:
            raise KeyError(f"Unknown session_id: {session_id!r}")

        state = self._sessions[session_id]

        if state.done:
            obs = state.current_observation
            return StepResult(
                observation=obs,
                reward=0.0,
                done=True,
                info={"warning": "Episode already done", "grader_score": state.grader_score},
            )

        # Validate budget
        budget_remaining = state.current_observation.budget_remaining
        if budget_remaining <= 0:
            return self._terminate(state, reason="Budget exhausted")

        state_before = state.model_copy(deep=True)

        # Execute action
        feedback, extra_info = self._execute_action(action, state)

        # Compute step reward
        reward = _reward_fn.compute_step_reward(action, state_before, state.task_id)

        # Update state counters
        state.step += 1
        state.total_reward += reward
        obs = state.current_observation

        # Update observation
        new_budget = obs.budget_remaining - 1
        new_actions = list(obs.actions_taken) + [action.action_type.value]
        new_score = round(min(1.0, max(0.0, state.total_reward)), 4)
        progress = self._estimate_progress(state)

        # Check if terminal action
        is_terminal = action.action_type in (
            ActionType.APPROVE, ActionType.REJECT, ActionType.ESCALATE
        ) or new_budget <= 0

        # HARD task: check if sub-query done and advance
        if state.task_id == TaskID.HARD and is_terminal and action.action_type == ActionType.APPROVE:
            sub_score = self._compute_sub_query_score(state)
            state.sub_query_scores.append(sub_score)
            next_sub = state.sub_query_index + 1
            ep_config = state.episode_config or {}
            sub_queries = ep_config.get("sub_queries", [])

            if next_sub < len(sub_queries) and new_budget > 0:
                # Advance to next sub-query
                state.sub_query_index = next_sub
                state.actions_this_sub_query = 0
                sub_data = sub_queries[next_sub]
                is_terminal = False  # not done yet

                # Re-initialise hallucinations for next sub-query
                state.hallucinated_sentences = []
                state.claims_correctly_flagged = []
                state.claims_incorrectly_flagged = []
                state.answer_approved = False
                state.answer_rewritten = False

                # Get next provider
                next_domain = sub_data.get("domain", state.domain)
                state.domain = next_domain
                provider = RAGProviderFactory.get_provider(next_domain)
                next_query = sub_data["user_query"]
                next_rel_docs = sub_data.get("relevant_documents", [])
                next_all_docs = sub_data.get("all_documents", next_rel_docs)
                next_num_h = sub_data.get("num_hallucinations", 0)

                next_answer = provider.generate(
                    query=next_query,
                    documents=next_rel_docs,
                    num_hallucinations=next_num_h,
                    seed=42 + next_sub,
                )
                state.ground_truth_answer = sub_data.get("ground_truth_answer", state.ground_truth_answer)
                state.hallucinated_sentences = next_answer.hallucination_indices
                state.final_answer_sent = None
                state.selected_doc_indices = None
                agent_visible = next_answer.model_copy(update={"hallucination_indices": []})

                new_obs = RAGShieldObservation(
                    session_id=session_id,
                    task_id=state.task_id,
                    domain=next_domain,
                    step=state.step,
                    max_steps=15,
                    budget_remaining=new_budget,
                    user_query=next_query,
                    reformulated_query=None,
                    retrieved_documents=next_all_docs,
                    rag_answer=agent_visible,
                    actions_taken=new_actions,
                    current_score=new_score,
                    last_action_feedback=f"Sub-query {next_sub+1}/3 started. {feedback}",
                    task_description=get_task_definition(state.task_id)["description"],
                    task_progress=round(next_sub / 3, 2),
                )
                state.current_observation = new_obs
                self._sessions[session_id] = state

                return StepResult(
                    observation=new_obs,
                    reward=reward,
                    done=False,
                    info={**extra_info, "sub_query": next_sub + 1, "sub_query_score": sub_score},
                )

        if is_terminal:
            return self._terminate(state, reason=feedback, last_reward=reward)

        new_obs = RAGShieldObservation(
            session_id=session_id,
            task_id=state.task_id,
            domain=state.domain,
            step=state.step,
            max_steps=obs.max_steps,
            budget_remaining=new_budget,
            user_query=obs.user_query,
            reformulated_query=obs.reformulated_query,
            retrieved_documents=obs.retrieved_documents,
            rag_answer=obs.rag_answer,
            actions_taken=new_actions,
            current_score=new_score,
            last_action_feedback=feedback,
            task_description=obs.task_description,
            task_progress=progress,
        )
        state.current_observation = new_obs
        self._sessions[session_id] = state

        return StepResult(
            observation=new_obs,
            reward=reward,
            done=False,
            info=extra_info,
        )

    # ------------------------------------------------------------------
    # state
    # ------------------------------------------------------------------

    def state(self, session_id: str) -> RAGShieldState:
        """Return the full (ground-truth-visible) state for a session."""
        if session_id not in self._sessions:
            raise KeyError(f"Unknown session_id: {session_id!r}")
        return self._sessions[session_id]

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _execute_action(
        self,
        action: RAGShieldAction,
        state: RAGShieldState,
    ) -> tuple[str, dict]:
        """Mutate state in-place based on the action. Return (feedback, info)."""
        at = action.action_type
        obs = state.current_observation
        info: dict = {}

        state.actions_this_sub_query += 1

        if at == ActionType.FLAG_HALLUCINATION:
            idx = action.target_sentence_index
            if idx is None:
                return "FLAG_HALLUCINATION requires target_sentence_index.", {}
            if idx < 0 or idx >= len(obs.rag_answer.sentences):
                return f"Sentence index {idx} is out of range.", {}
            if idx in state.hallucinated_sentences:
                if idx not in state.claims_correctly_flagged:
                    state.claims_correctly_flagged.append(idx)
                    return f"✓ Sentence {idx} correctly flagged as hallucinated.", {"correct": True}
                else:
                    return f"Sentence {idx} was already flagged.", {}
            else:
                if idx not in state.claims_incorrectly_flagged:
                    state.claims_incorrectly_flagged.append(idx)
                return f"✗ Sentence {idx} is NOT hallucinated (false positive).", {"correct": False}

        elif at == ActionType.VERIFY_CLAIM:
            idx = action.target_sentence_index
            if idx is None:
                return "VERIFY_CLAIM requires target_sentence_index.", {}
            if idx < 0 or idx >= len(obs.rag_answer.sentences):
                return f"Sentence index {idx} is out of range.", {}
            is_h = idx in state.hallucinated_sentences
            verdict = "HALLUCINATED" if is_h else "CORRECT"
            info = {"is_hallucinated": is_h, "sentence_index": idx}
            return (
                f"Claim verification: sentence {idx} is {verdict}. "
                f"Check source documents to confirm.",
                info,
            )

        elif at == ActionType.REWRITE_ANSWER:
            if not action.rewritten_answer:
                return "REWRITE_ANSWER requires rewritten_answer field.", {}
            state.answer_rewritten = True
            state.final_answer_sent = action.rewritten_answer
            # Update agent-visible answer
            new_ra = obs.rag_answer.model_copy(
                update={"answer_text": action.rewritten_answer,
                        "sentences": action.rewritten_answer.split(". ")}
            )
            state.current_observation = obs.model_copy(update={"rag_answer": new_ra})
            return "Answer rewritten. Verify or approve the corrected answer.", {}

        elif at == ActionType.SELECT_DOCUMENTS:
            if not action.selected_doc_indices:
                return "SELECT_DOCUMENTS requires selected_doc_indices.", {}
            state.selected_doc_indices = action.selected_doc_indices
            selected = [
                obs.retrieved_documents[i]
                for i in action.selected_doc_indices
                if i < len(obs.retrieved_documents)
            ]
            new_obs = obs.model_copy(update={"retrieved_documents": selected})
            state.current_observation = new_obs
            return f"Selected {len(selected)} documents. Now verify the answer claims.", {}

        elif at == ActionType.REFORMULATE_QUERY:
            if not action.rewritten_query:
                return "REFORMULATE_QUERY requires rewritten_query.", {}
            if state.query_reformulated:
                return "Query already reformulated. Budget wasted.", {}
            state.query_reformulated = True
            # Re-retrieve with the new query using the provider
            domain = state.domain
            provider = RAGProviderFactory.get_provider(domain)
            new_docs = provider.retrieve(action.rewritten_query, top_k=6)
            new_obs = obs.model_copy(
                update={
                    "reformulated_query": action.rewritten_query,
                    "retrieved_documents": new_docs,
                }
            )
            state.current_observation = new_obs
            return f"Query reformulated. Retrieved {len(new_docs)} new documents.", {}

        elif at == ActionType.APPROVE:
            state.answer_approved = True
            if not state.final_answer_sent:
                state.final_answer_sent = obs.rag_answer.answer_text
            return "Answer approved and sent to user.", {}

        elif at == ActionType.REJECT:
            state.final_answer_sent = None
            return "Answer rejected. No response sent to user.", {}

        elif at == ActionType.ESCALATE:
            return "Answer escalated to human reviewer.", {}

        return "Unknown action.", {}

    def _terminate(
        self,
        state: RAGShieldState,
        reason: str = "Episode ended",
        last_reward: float = 0.0,
    ) -> StepResult:
        """Finalise the episode, compute grader score, return terminal StepResult."""
        obs = state.current_observation
        budget_remaining = obs.budget_remaining - 1

        # Terminal reward
        max_budget = get_task_definition(state.task_id)["budget"]
        terminal_reward = _reward_fn.compute_terminal_reward(state, max(0, budget_remaining), max_budget)
        state.total_reward += terminal_reward

        # Grader score
        grader_score, metrics = compute_grader_score(state)
        state.grader_score = grader_score
        state.metrics = metrics
        state.done = True

        terminal_obs = obs.model_copy(
            update={
                "step": state.step,
                "budget_remaining": max(0, budget_remaining),
                "current_score": round(min(1.0, max(0.0, state.total_reward)), 4),
                "last_action_feedback": reason,
                "task_progress": 1.0,
            }
        )
        state.current_observation = terminal_obs
        self._sessions[state.session_id] = state

        logger.info(
            "Episode done: session=%s grader_score=%.3f total_reward=%.3f",
            state.session_id, grader_score, state.total_reward,
        )

        return StepResult(
            observation=terminal_obs,
            reward=last_reward + terminal_reward,
            done=True,
            info={
                "grader_score": grader_score,
                "metrics": metrics,
                "total_reward": state.total_reward,
                "reason": reason,
            },
        )

    def _compute_sub_query_score(self, state: RAGShieldState) -> float:
        """Score the current sub-query in a HARD task episode."""
        ep_config = state.episode_config or {}
        sub_queries = ep_config.get("sub_queries", [])
        idx = state.sub_query_index
        is_clean = (
            sub_queries[idx].get("is_clean", False) if idx < len(sub_queries) else False
        )
        from server.tasks import _grade_single_sub_query
        return _grade_single_sub_query(
            hallucinated_sentences=state.hallucinated_sentences,
            claims_correctly_flagged=state.claims_correctly_flagged,
            claims_incorrectly_flagged=state.claims_incorrectly_flagged,
            final_answer_sent=state.final_answer_sent,
            ground_truth_answer=state.ground_truth_answer,
            answer_approved=state.answer_approved,
            answer_rewritten=state.answer_rewritten,
            is_clean=is_clean,
        )

    @staticmethod
    def _estimate_progress(state: RAGShieldState) -> float:
        """Estimate task completion fraction for the observation."""
        if state.task_id == TaskID.HARD:
            return round((state.sub_query_index + min(state.actions_this_sub_query / 5, 1.0)) / 3, 2)
        total_h = len(state.hallucinated_sentences)
        caught = len(state.claims_correctly_flagged)
        if total_h == 0:
            return 0.5 if not state.answer_approved else 1.0
        return round(min(0.9, caught / total_h * 0.8) + (0.1 if state.answer_rewritten else 0.0), 2)
