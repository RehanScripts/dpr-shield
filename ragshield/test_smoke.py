"""
RAGShield — end-to-end smoke test.
Run from the ragshield root: py test_smoke.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("=" * 55)
print("RAGShield Smoke Test")
print("=" * 55)

# ── 1. models.py ──────────────────────────────────────────
from models import (
    ActionType, DomainType, TaskID,
    RAGShieldAction, DocumentChunk, RAGAnswer,
    RAGShieldObservation, RAGShieldState,
    StepResult, ResetResult,
)
print("[1/6] models.py          OK")

# ── 2. data.py ────────────────────────────────────────────
from server.data import SyntheticDataGenerator
gen = SyntheticDataGenerator()
ep_easy   = gen.generate_episode(TaskID.EASY,   DomainType.FINANCIAL, seed=42)
ep_medium = gen.generate_episode(TaskID.MEDIUM,  DomainType.MEDICAL,   seed=99)
ep_hard   = gen.generate_episode(TaskID.HARD,    DomainType.FINANCIAL, seed=7)

assert ep_easy["user_query"], "EASY query empty"
assert 1 <= ep_easy["num_hallucinations"] <= 2
assert ep_medium["num_hallucinations"] >= 3
assert "sub_queries" in ep_hard and len(ep_hard["sub_queries"]) == 3
print("[2/6] data.py            OK – easy:", ep_easy["user_query"][:40])

# ── 3. rag_providers.py ───────────────────────────────────
from server.rag_providers import RAGProviderFactory
for domain in DomainType:
    p = RAGProviderFactory.get_provider(domain)
    docs = p.retrieve("quarterly revenue earnings", top_k=4)
    assert len(docs) >= 1
    ans  = p.generate("test query", docs, num_hallucinations=1, seed=42)
    assert len(ans.sentences) >= 1
    assert isinstance(ans.hallucination_indices, list)
print("[3/6] rag_providers.py   OK")

# ── 4. rewards.py ────────────────────────────────────────
from server.rewards import RAGShieldRewardFunction
from server.tasks import TASK_DEFINITIONS
rf = RAGShieldRewardFunction()

# Build a minimal state for reward testing
fake_state = RAGShieldState(
    session_id="test-session",
    task_id=TaskID.EASY,
    domain=DomainType.FINANCIAL,
    step=2,
    done=False,
    total_reward=0.0,
    ground_truth_answer="NovaTech revenue was $4.72 billion.",
    hallucinated_sentences=[0],
    claims_correctly_flagged=[],
    claims_incorrectly_flagged=[],
    current_observation=None,
    episode_config=None,
)

# FLAG correct sentence → positive reward
a_flag_correct = RAGShieldAction(action_type=ActionType.FLAG_HALLUCINATION, target_sentence_index=0)
r1 = rf.compute_step_reward(a_flag_correct, fake_state, TaskID.EASY)
assert r1 > 0, f"Expected positive reward for correct flag, got {r1}"

# FLAG wrong sentence → negative reward
a_flag_wrong = RAGShieldAction(action_type=ActionType.FLAG_HALLUCINATION, target_sentence_index=3)
r2 = rf.compute_step_reward(a_flag_wrong, fake_state, TaskID.EASY)
assert r2 < 0, f"Expected negative reward for false positive, got {r2}"

assert r1 != r2, "Rewards must differ between correct and wrong actions"
print(f"[4/6] rewards.py         OK – correct flag={r1:.2f}, false pos={r2:.2f}")

# ── 5. tasks.py / graders ────────────────────────────────
from server.tasks import compute_grader_score

done_state = RAGShieldState(
    session_id="test",
    task_id=TaskID.EASY,
    domain=DomainType.FINANCIAL,
    step=3,
    done=True,
    total_reward=0.8,
    ground_truth_answer="NovaTech Q3 2024 revenue was $4.72 billion.",
    hallucinated_sentences=[0],
    claims_correctly_flagged=[0],
    claims_incorrectly_flagged=[],
    answer_approved=True,
    answer_rewritten=False,
    final_answer_sent="NovaTech Q3 2024 revenue was $4.72 billion.",
    current_observation=None,
    episode_config=None,
)
score, metrics = compute_grader_score(done_state)
assert 0.0 <= score <= 1.0, f"Grader score out of bounds: {score}"
print(f"[5/6] tasks.py (graders) OK – EASY score={score:.3f}")

# ── 6. environment.py (full episode) ─────────────────────
from server.environment import RAGShieldEnvironment

env = RAGShieldEnvironment()
reset_result = env.reset(TaskID.EASY, DomainType.FINANCIAL, seed=42)
assert reset_result.session_id
obs = reset_result.observation
assert obs.budget_remaining == 5
assert len(obs.retrieved_documents) > 0
assert len(obs.rag_answer.sentences) > 0
assert obs.rag_answer.hallucination_indices == [], "Hallucinations MUST be hidden from agent"

sid = reset_result.session_id

# Step 1: verify first sentence
step1 = env.step(sid, RAGShieldAction(
    action_type=ActionType.VERIFY_CLAIM,
    target_sentence_index=0,
    reasoning="Checking first sentence for accuracy",
))
assert step1.observation.budget_remaining == 4
assert step1.reward != 0.0  # must get some signal

# Step 2: flag a sentence (use ground truth hallucinated index)
full_state = env.state(sid)
h_indices = full_state.hallucinated_sentences
if h_indices:
    step2 = env.step(sid, RAGShieldAction(
        action_type=ActionType.FLAG_HALLUCINATION,
        target_sentence_index=h_indices[0],
        reasoning="This sentence contradicts source documents",
    ))
    assert step2.reward > 0, "Correct flag should yield positive reward"
else:
    step2 = env.step(sid, RAGShieldAction(action_type=ActionType.APPROVE, reasoning="No hallucinations found"))

# Step 3: approve
step3 = env.step(sid, RAGShieldAction(action_type=ActionType.APPROVE, reasoning="Answer verified"))
assert step3.done, "APPROVE should end the episode"

final_state = env.state(sid)
assert 0.0 <= final_state.grader_score <= 1.0
print(f"[6/6] environment.py     OK – grader_score={final_state.grader_score:.3f}  total_reward={final_state.total_reward:.3f}")

# ── Summary ──────────────────────────────────────────────
print()
print("=" * 55)
print("ALL TESTS PASSED ✓")
print("=" * 55)

# Quick MEDIUM + HARD smoke
print("\nBonus: MEDIUM + HARD episode smoke…")
for tid, dom in [(TaskID.MEDIUM, DomainType.MEDICAL), (TaskID.HARD, DomainType.FINANCIAL)]:
    r = env.reset(tid, dom, seed=42)
    s = env.step(r.session_id, RAGShieldAction(action_type=ActionType.APPROVE, reasoning="Test"))
    final = env.state(r.session_id)
    tag = tid.value.split("_")[0].upper()
    print(f"  {tag:6s}: grader={final.grader_score:.3f}  done={s.done}")

print("\nAll smoke tests complete.")
