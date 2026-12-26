"""
RAGShield — Task Definitions and Graders
=========================================
Defines the three evaluation tasks and their deterministic graders.
Each grader returns a float in [0.0, 1.0].
"""

from __future__ import annotations

import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import DomainType, RAGShieldState, TaskID

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Task Definitions (metadata only)
# ---------------------------------------------------------------------------

TASK_DEFINITIONS = [
    {
        "task_id": TaskID.EASY,
        "name": "single_claim_verify",
        "difficulty": "easy",
        "max_steps": 5,
        "description": (
            "Verify and correct a RAG-generated answer for a single user query. "
            "The answer contains 1–2 hallucinated sentences. "
            "Use VERIFY_CLAIM and FLAG_HALLUCINATION to find the errors, "
            "then REWRITE_ANSWER or APPROVE the corrected answer. "
            "Efficiency bonus available for completing in ≤3 actions."
        ),
        "domains": [DomainType.FINANCIAL],
        "budget": 5,
    },
    {
        "task_id": TaskID.MEDIUM,
        "name": "multi_doc_review",
        "difficulty": "medium",
        "max_steps": 10,
        "description": (
            "You receive 6 retrieved documents (3 relevant + 3 noise) and a RAG answer "
            "containing 3–5 hallucinations. "
            "First SELECT_DOCUMENTS to identify the 3 relevant ones, "
            "then verify each claim and rewrite hallucinated sentences. "
            "You may REFORMULATE_QUERY once to improve retrieval. "
            "Efficiency bonus if completed in ≤7 actions."
        ),
        "domains": [DomainType.FINANCIAL, DomainType.MEDICAL],
        "budget": 10,
    },
    {
        "task_id": TaskID.HARD,
        "name": "full_pipeline_guard",
        "difficulty": "hard",
        "max_steps": 15,
        "description": (
            "Guard a full multi-domain pipeline with 3 sequential user queries across "
            "Financial, Medical, and Legal domains. "
            "Each query has its own RAG answer. One answer is completely clean — "
            "APPROVE it without wasting actions. Others contain 2–4 hallucinations each. "
            "You share 15 actions across all 3 queries. "
            "Spending >8 actions on the first 2 queries will jeopardise the third. "
            "Budget efficiency contributes 20% to your final score."
        ),
        "domains": [DomainType.FINANCIAL, DomainType.MEDICAL, DomainType.LEGAL],
        "budget": 15,
    },
]


def get_task_definition(task_id: TaskID) -> dict:
    """Return the task definition dict for a given TaskID."""
    for t in TASK_DEFINITIONS:
        if t["task_id"] == task_id:
            return t
    raise ValueError(f"Unknown task_id: {task_id}")


# ---------------------------------------------------------------------------
# Grader Utilities
# ---------------------------------------------------------------------------

def _fuzzy_match(text_a: str, text_b: str, threshold: float = 0.45) -> bool:
    """Return True if the two texts share enough content-bearing tokens."""
    a_tokens = set(text_a.lower().split())
    b_tokens = set(text_b.lower().split())
    if not a_tokens or not b_tokens:
        return False
    overlap = len(a_tokens & b_tokens) / max(len(a_tokens), len(b_tokens))
    return overlap >= threshold


# ---------------------------------------------------------------------------
# Grader 1 — single_claim_verify (EASY)
# ---------------------------------------------------------------------------

def grade_easy(state: RAGShieldState) -> tuple[float, dict[str, float]]:
    """
    Grade the EASY task (single_claim_verify).

    Scoring
    -------
    +0.4  per hallucination correctly flagged
    +0.3  if final rewritten answer matches ground truth (fuzzy)
    -0.2  per false positive flag
    +0.2  bonus if final answer is approved / rewritten correctly
    +0.1  efficiency bonus if done in ≤3 actions

    Score clamped to [0.0, 1.0].
    """
    score = 0.0
    metrics: dict[str, float] = {}

    total_h = set(state.hallucinated_sentences)
    caught = set(state.claims_correctly_flagged)
    fp = len(state.claims_incorrectly_flagged)

    # Per-hallucination flagging
    for h_idx in total_h:
        if h_idx in caught:
            score += 0.4
    metrics["flagging_score"] = round(score, 4)

    # Rewrite quality
    rewrite_score = 0.0
    if state.answer_rewritten and state.final_answer_sent:
        if _fuzzy_match(state.final_answer_sent, state.ground_truth_answer):
            rewrite_score = 0.3
    score += rewrite_score
    metrics["rewrite_score"] = rewrite_score

    # False positive penalty
    fp_penalty = fp * 0.2
    score -= fp_penalty
    metrics["fp_penalty"] = round(fp_penalty, 4)

    # Approval bonus
    approval_bonus = 0.0
    if state.answer_approved or state.answer_rewritten:
        final = state.final_answer_sent or ""
        if _fuzzy_match(final, state.ground_truth_answer, threshold=0.40):
            approval_bonus = 0.2
    score += approval_bonus
    metrics["approval_bonus"] = approval_bonus

    # Efficiency bonus (≤3 actions)
    efficiency_bonus = 0.0
    if state.step <= 3 and (state.answer_approved or state.answer_rewritten):
        efficiency_bonus = 0.1
    score += efficiency_bonus
    metrics["efficiency_bonus"] = efficiency_bonus

    final_score = round(max(0.0, min(1.0, score)), 4)
    metrics["final_score"] = final_score

    # Assertion: grader is bounded
    assert 0.0 <= final_score <= 1.0, f"Easy grader out of bounds: {final_score}"
    return final_score, metrics


# ---------------------------------------------------------------------------
# Grader 2 — multi_doc_review (MEDIUM)
# ---------------------------------------------------------------------------

def grade_medium(state: RAGShieldState) -> tuple[float, dict[str, float]]:
    """
    Grade the MEDIUM task (multi_doc_review).

    Scoring
    -------
    Doc selection:
      +0.1 per correct doc selected (max 0.3)
      -0.05 per noise doc selected

    Hallucination detection:
      +0.1 per hallucination correctly flagged
      +0.1 per correct rewrite
      -0.1 per false positive

    Final answer quality:
      +0.2 if final answer fuzzy-matches ground truth
      +0.1 efficiency bonus if ≤7 actions

    Score clamped to [0.0, 1.0].
    """
    score = 0.0
    metrics: dict[str, float] = {}

    # --- Document selection score ---
    doc_sel_score = 0.0
    ep_config = state.episode_config or {}
    if state.selected_doc_indices is not None:
        relevant_docs = ep_config.get("relevant_documents", [])
        noise_docs = ep_config.get("noise_documents", [])
        all_docs = ep_config.get("all_documents", relevant_docs + noise_docs)

        relevant_ids = {d.doc_id for d in relevant_docs}
        noise_ids = {d.doc_id for d in noise_docs}

        for sel_idx in state.selected_doc_indices:
            if sel_idx < len(all_docs):
                doc = all_docs[sel_idx]
                if doc.doc_id in relevant_ids:
                    doc_sel_score += 0.1
                elif doc.doc_id in noise_ids:
                    doc_sel_score -= 0.05

    doc_sel_score = round(max(0.0, min(0.3, doc_sel_score)), 4)
    score += doc_sel_score
    metrics["doc_selection_score"] = doc_sel_score

    # --- Hallucination detection ---
    total_h = set(state.hallucinated_sentences)
    caught = set(state.claims_correctly_flagged)
    fp = len(state.claims_incorrectly_flagged)

    h_score = len(caught & total_h) * 0.1
    h_score -= fp * 0.1
    h_score = round(max(0.0, h_score), 4)
    score += h_score
    metrics["hallucination_score"] = h_score

    # Rewrite quality
    rewrite_score = 0.0
    if state.answer_rewritten and state.final_answer_sent:
        if _fuzzy_match(state.final_answer_sent, state.ground_truth_answer):
            rewrite_score = 0.1
    score += rewrite_score
    metrics["rewrite_score"] = rewrite_score

    # Final answer quality
    final_answer_bonus = 0.0
    final = state.final_answer_sent or ""
    if (state.answer_approved or state.answer_rewritten) and _fuzzy_match(final, state.ground_truth_answer, 0.40):
        final_answer_bonus = 0.2
    score += final_answer_bonus
    metrics["final_answer_bonus"] = final_answer_bonus

    # Efficiency bonus (≤7 actions)
    efficiency_bonus = 0.0
    if state.step <= 7 and (state.answer_approved or state.answer_rewritten):
        efficiency_bonus = 0.1
    score += efficiency_bonus
    metrics["efficiency_bonus"] = efficiency_bonus

    final_score = round(max(0.0, min(1.0, score)), 4)
    metrics["final_score"] = final_score

    assert 0.0 <= final_score <= 1.0, f"Medium grader out of bounds: {final_score}"
    return final_score, metrics


# ---------------------------------------------------------------------------
# Grader 3 — full_pipeline_guard (HARD)
# ---------------------------------------------------------------------------

def _grade_single_sub_query(
    hallucinated_sentences: list[int],
    claims_correctly_flagged: list[int],
    claims_incorrectly_flagged: list[int],
    final_answer_sent: str | None,
    ground_truth_answer: str,
    answer_approved: bool,
    answer_rewritten: bool,
    is_clean: bool,
) -> float:
    """Grade a single sub-query within the HARD task."""
    total_h = set(hallucinated_sentences)
    caught = set(claims_correctly_flagged)
    fp = len(claims_incorrectly_flagged)
    final = final_answer_sent or ""

    # Hallucination catch ratio
    caught_ratio = len(caught & total_h) / max(len(total_h), 1)

    # False positive penalty
    fp_penalty = fp * 0.15

    # Rewrite quality
    rewrite_quality = 0.0
    if answer_rewritten and _fuzzy_match(final, ground_truth_answer):
        rewrite_quality = 1.0
    elif answer_approved and not total_h:
        rewrite_quality = 1.0  # approving a clean answer correctly

    # Bonus indicator for approving clean answer without false flags
    approved_clean_bonus = 0.0
    if is_clean and answer_approved and fp == 0:
        approved_clean_bonus = 1.0

    query_score = (
        0.5 * caught_ratio
        + 0.3 * rewrite_quality
        + 0.2 * approved_clean_bonus
        - fp_penalty
    )
    return round(max(0.0, min(1.0, query_score)), 4)


def grade_hard(state: RAGShieldState) -> tuple[float, dict[str, float]]:
    """
    Grade the HARD task (full_pipeline_guard).

    Scoring
    -------
    per_query_score (for each of 3 queries):
      0.5 * catch_ratio
      + 0.3 * rewrite_quality
      + 0.2 * approved_clean_bonus
      - 0.15 * false_positives

    budget_efficiency = actions_remaining / 15

    final = 0.7 * mean(per_query_scores)
           + 0.2 * budget_efficiency
           + 0.1 * (1 if all 3 completed else 0)

    Score clamped to [0.0, 1.0].
    """
    ep_config = state.episode_config or {}
    sub_queries = ep_config.get("sub_queries", [])
    metrics: dict[str, float] = {}

    # Build per-query scores from sub_query_scores stored in state
    per_query_scores: list[float] = list(state.sub_query_scores)

    # Fill in any not-yet-computed scores with 0 (queries not reached)
    while len(per_query_scores) < 3:
        per_query_scores.append(0.0)
    per_query_scores = per_query_scores[:3]

    for i, qs in enumerate(per_query_scores):
        metrics[f"query_{i+1}_score"] = round(qs, 4)

    mean_query = sum(per_query_scores) / 3
    metrics["mean_query_score"] = round(mean_query, 4)

    budget_efficiency = (15 - state.step) / 15
    budget_efficiency = max(0.0, min(1.0, budget_efficiency))
    metrics["budget_efficiency"] = round(budget_efficiency, 4)

    all_completed = len(state.sub_query_scores) >= min(3, len(sub_queries) if sub_queries else 3)
    completion_bonus = 1.0 if all_completed else 0.0
    metrics["completion_bonus"] = completion_bonus

    final_score = (
        0.7 * mean_query
        + 0.2 * budget_efficiency
        + 0.1 * completion_bonus
    )
    final_score = round(max(0.0, min(1.0, final_score)), 4)
    metrics["final_score"] = final_score

    assert 0.0 <= final_score <= 1.0, f"Hard grader out of bounds: {final_score}"
    return final_score, metrics


# ---------------------------------------------------------------------------
# Unified grader dispatch
# ---------------------------------------------------------------------------

def compute_grader_score(state: RAGShieldState) -> tuple[float, dict[str, float]]:
    """
    Dispatch to the appropriate grader and return (score, metrics).

    Always returns a float in [0.0, 1.0].
    """
    if state.task_id == TaskID.EASY:
        return grade_easy(state)
    elif state.task_id == TaskID.MEDIUM:
        return grade_medium(state)
    else:
        return grade_hard(state)
