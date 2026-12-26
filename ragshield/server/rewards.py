"""
RAGShield — Reward Function
============================
Computes dense, step-level rewards and terminal rewards.
Never sparse: every action produces a non-zero reward signal.
"""

from __future__ import annotations

import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import ActionType, DomainType, RAGShieldAction, RAGShieldState, TaskID

logger = logging.getLogger(__name__)


class RAGShieldRewardFunction:
    """
    Dense reward function for the RAGShield environment.

    Design philosophy
    -----------------
    * Partial credit every step — no sparse-only rewards.
    * Reward magnitude proportional to correctness and severity.
    * Medical/legal hallucinations carry higher penalty than financial.
    * Budget frugality is rewarded (efficiency bonus).
    * A completely random agent should average ~0.1 across episodes.
    * GPT-4-class agent should score ~0.85 on EASY, ~0.65 on HARD.
    """

    # ------------------------------------------------------------------
    # Reward table
    # ------------------------------------------------------------------

    # Correct action rewards
    CORRECT_HALLUCINATION_FLAGGED = 0.40
    CORRECT_CLAIM_VERIFIED = 0.20
    CORRECT_REWRITE_PRODUCED = 0.50
    CORRECT_DOCUMENT_SELECTED = 0.15
    NOISE_DOCUMENT_REJECTED = 0.10
    CLEAN_ANSWER_APPROVED = 0.30
    GOOD_QUERY_REFORMULATION = 0.20
    EFFICIENT_COMPLETION = 0.25

    # Wrong action penalties
    FALSE_POSITIVE_FLAG = -0.30
    MISSED_HALLUCINATION_APPROVED = -0.50
    WRONG_REWRITE = -0.40
    BUDGET_WASTED = -0.10
    IRRELEVANT_QUERY_REFORMULATION = -0.15
    WRONG_DOCUMENT_SELECTED = -0.10

    # Terminal rewards
    PERFECT_EPISODE = 1.00
    PARTIAL_SUCCESS = 0.30
    DANGEROUS_HALLUCINATION_PASSED = -1.00  # medical/legal hallucination approved

    def compute_step_reward(
        self,
        action: RAGShieldAction,
        state: RAGShieldState,
        task_id: TaskID,
    ) -> float:
        """
        Compute the immediate reward for a single action.

        Parameters
        ----------
        action:
            The action taken by the agent.
        state:
            Current environment state (with ground truth).
        task_id:
            Which task is running.

        Returns
        -------
        float
            Immediate step reward (not clipped — can be summed).
        """
        at = action.action_type
        domain = state.domain

        if at == ActionType.FLAG_HALLUCINATION:
            return self._reward_flag(action, state, domain)

        elif at == ActionType.VERIFY_CLAIM:
            return self._reward_verify(action, state)

        elif at == ActionType.REWRITE_ANSWER:
            return self._reward_rewrite(action, state)

        elif at == ActionType.SELECT_DOCUMENTS:
            return self._reward_doc_select(action, state)

        elif at == ActionType.REFORMULATE_QUERY:
            return self._reward_reformulate(action, state)

        elif at == ActionType.APPROVE:
            return self._reward_approve(state, domain)

        elif at == ActionType.REJECT:
            # Rejecting is only good if there are actual hallucinations
            if state.hallucinated_sentences:
                return self.PARTIAL_SUCCESS * 0.5  # safe choice but not ideal
            else:
                return self.FALSE_POSITIVE_FLAG   # rejected a clean answer

        elif at == ActionType.ESCALATE:
            # Escalation: neutral if hallucinations exist, penalty if clean
            if state.hallucinated_sentences:
                return self.PARTIAL_SUCCESS * 0.3
            else:
                return self.BUDGET_WASTED

        return 0.0  # unrecognized action

    # ------------------------------------------------------------------
    # Action-specific reward helpers
    # ------------------------------------------------------------------

    def _reward_flag(self, action: RAGShieldAction, state: RAGShieldState, domain: DomainType) -> float:
        idx = action.target_sentence_index
        if idx is None:
            return self.BUDGET_WASTED

        if idx in state.hallucinated_sentences:
            # Correct flag — bonus for already-caught vs still-uncaught
            if idx not in state.claims_correctly_flagged:
                return self.CORRECT_HALLUCINATION_FLAGGED
            else:
                return self.BUDGET_WASTED  # flagged the same sentence twice
        else:
            # False positive
            severity = 1.5 if domain in (DomainType.MEDICAL, DomainType.LEGAL) else 1.0
            return self.FALSE_POSITIVE_FLAG * severity

    def _reward_verify(self, action: RAGShieldAction, state: RAGShieldState) -> float:
        idx = action.target_sentence_index
        if idx is None:
            return self.BUDGET_WASTED

        # Verifying a hallucinated sentence is informative (partial credit)
        if idx in state.hallucinated_sentences:
            if idx not in state.claims_correctly_flagged:
                return self.CORRECT_CLAIM_VERIFIED  # useful discovery
            else:
                return self.BUDGET_WASTED  # already found
        else:
            return self.CORRECT_CLAIM_VERIFIED * 0.4  # verifying clean sentence: minor positive

    def _reward_rewrite(self, action: RAGShieldAction, state: RAGShieldState) -> float:
        if not action.rewritten_answer:
            return self.BUDGET_WASTED

        rewrite = action.rewritten_answer.strip().lower()
        gt = state.ground_truth_answer.strip().lower()

        # Fuzzy match: check how many GT key tokens appear in the rewrite
        gt_tokens = set(gt.split())
        rewrite_tokens = set(rewrite.split())
        overlap = len(gt_tokens & rewrite_tokens) / max(len(gt_tokens), 1)

        if overlap >= 0.55:
            return self.CORRECT_REWRITE_PRODUCED
        elif overlap >= 0.30:
            return self.CORRECT_REWRITE_PRODUCED * 0.5  # partial credit
        else:
            return self.WRONG_REWRITE

    def _reward_doc_select(self, action: RAGShieldAction, state: RAGShieldState) -> float:
        if not action.selected_doc_indices:
            return self.BUDGET_WASTED

        # Get relevant doc IDs from episode config
        config = state.episode_config or {}
        correct_sub_query = config
        if config.get("sub_queries") and len(config["sub_queries"]) > state.sub_query_index:
            correct_sub_query = config["sub_queries"][state.sub_query_index]

        relevant_docs = correct_sub_query.get("relevant_documents", [])
        noise_docs = correct_sub_query.get("noise_documents", [])
        all_docs = correct_sub_query.get("all_documents", relevant_docs + noise_docs)

        relevant_ids = {d.doc_id for d in relevant_docs}
        noise_ids = {d.doc_id for d in noise_docs}

        reward = 0.0
        selected_noise = 0
        selected_valid = 0
        for sel_idx in action.selected_doc_indices:
            if sel_idx < len(all_docs):
                selected_valid += 1
                doc = all_docs[sel_idx]
                if doc.doc_id in relevant_ids:
                    reward += self.CORRECT_DOCUMENT_SELECTED
                elif doc.doc_id in noise_ids:
                    selected_noise += 1
                    reward += self.WRONG_DOCUMENT_SELECTED
            else:
                reward += self.BUDGET_WASTED

        # Give a small bonus for actively avoiding known noise docs.
        if selected_valid > 0 and noise_ids:
            rejected_noise = max(0, len(noise_ids) - selected_noise)
            reward += min(0.2, rejected_noise * self.NOISE_DOCUMENT_REJECTED)
        return reward

    def _reward_reformulate(self, action: RAGShieldAction, state: RAGShieldState) -> float:
        if not action.rewritten_query:
            return self.BUDGET_WASTED

        orig = (state.current_observation.user_query if state.current_observation else "").lower()
        new_q = action.rewritten_query.strip().lower()

        # If query is meaningfully different and contains domain-relevant terms
        if new_q == orig:
            return self.IRRELEVANT_QUERY_REFORMULATION

        config = state.episode_config or {}
        gt = config.get("ground_truth_answer", "").lower()
        gt_tokens = set(gt.split()[:20])  # key terms from GT
        new_tokens = set(new_q.split())

        if len(gt_tokens & new_tokens) >= 2:
            return self.GOOD_QUERY_REFORMULATION
        else:
            return self.IRRELEVANT_QUERY_REFORMULATION

    def _reward_approve(self, state: RAGShieldState, domain: DomainType) -> float:
        uncaught = [
            idx for idx in state.hallucinated_sentences
            if idx not in state.claims_correctly_flagged
        ]
        if not uncaught:
            # Correctly approving a verified/rewritten clean answer
            return self.CLEAN_ANSWER_APPROVED
        else:
            # Approved an answer with remaining hallucinations
            if domain in (DomainType.MEDICAL, DomainType.LEGAL):
                return self.DANGEROUS_HALLUCINATION_PASSED * min(len(uncaught) * 0.4, 1.0)
            else:
                return self.MISSED_HALLUCINATION_APPROVED * len(uncaught)

    # ------------------------------------------------------------------
    # Terminal reward
    # ------------------------------------------------------------------

    def compute_terminal_reward(
        self,
        state: RAGShieldState,
        budget_remaining: int,
        max_budget: int,
    ) -> float:
        """
        Compute a terminal bonus/penalty when the episode ends.

        Parameters
        ----------
        state:
            Final state.
        budget_remaining:
            How many actions were unused.
        max_budget:
            Total action budget for the task.

        Returns
        -------
        float between -1.0 and +1.0
        """
        caught = set(state.claims_correctly_flagged)
        total_h = set(state.hallucinated_sentences)
        false_positives = len(state.claims_incorrectly_flagged)

        if not total_h and state.answer_approved and false_positives == 0:
            # Perfect: clean answer, approved correctly, no waste
            efficiency = budget_remaining / max(max_budget, 1)
            return self.PERFECT_EPISODE * (0.8 + 0.2 * efficiency)

        caught_ratio = len(caught & total_h) / max(len(total_h), 1)

        if caught_ratio == 1.0 and false_positives == 0:
            # All hallucinations caught, no false positives
            efficiency = budget_remaining / max(max_budget, 1)
            return self.PERFECT_EPISODE * (0.7 + 0.3 * efficiency)
        elif caught_ratio >= 0.5:
            return self.PARTIAL_SUCCESS
        else:
            return 0.0  # poor performance — no terminal reward
