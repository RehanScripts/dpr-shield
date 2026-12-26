# RAGShield — Multi-Domain RAG Hallucination Control Environment

> Copied from https://github.com/rehan-03/ragshield. DPR Shield uses it as an independent test set for its hallucination guard (`scripts/evaluate_guard.py`). The web app does not need this folder.

## What is RAGShield?
RAGShield is a production-grade OpenEnv RL environment where an agent acts as a quality controller for RAG pipelines. The agent can reformulate a query, select documents, verify claims, flag hallucinations, rewrite an answer, and decide whether to approve, reject, or escalate a response.

RAGShield includes a built-in synthetic RAG stack and a pluggable provider interface so you can swap in your own external RAG implementation by subclassing BaseRAGProvider.

## Why This Matters (real-world utility)
Hallucinations in RAG systems can cause serious downstream harm:
- Financial: wrong earnings figures and event dates can cause costly decisions.
- Medical: wrong dosage and contraindication statements can create safety risks.
- Legal: fabricated precedents and incorrect outcomes can lead to invalid guidance.

RAGShield is designed to train and evaluate agents that intercept these issues before they reach users.

## Environment Overview
RAGShield provides:
- Deterministic, seed-based episode generation.
- Dense, step-level rewards (partial credit, not sparse only).
- Three difficulty tiers with deterministic graders.
- FastAPI HTTP and WebSocket interfaces for OpenEnv workflows.

Core flow:
1. Reset an episode with task, optional domain, and optional seed.
2. Receive an observation containing query, retrieved docs, and RAG answer.
3. Run one action at a time with reward feedback.
4. End on APPROVE, REJECT, ESCALATE, or budget exhaustion.
5. Read final grader score from state.

## Action Space
| Action Type | Value | Purpose |
|---|---|---|
| REFORMULATE_QUERY | reformulate_query | Rewrite query for better retrieval |
| SELECT_DOCUMENTS | select_documents | Choose document indices to keep |
| VERIFY_CLAIM | verify_claim | Check one sentence/claim against docs |
| FLAG_HALLUCINATION | flag_hallucination | Mark sentence as hallucinated |
| REWRITE_ANSWER | rewrite_answer | Provide corrected final answer |
| APPROVE | approve | Accept answer and end episode |
| REJECT | reject | Block answer and end episode |
| ESCALATE | escalate | Escalate to human reviewer and end episode |

## Observation Space
| Field | Type | Description |
|---|---|---|
| session_id | str | Unique episode session id |
| task_id | TaskID | Current task identifier |
| domain | DomainType | Active domain |
| step | int | Current step count |
| max_steps | int | Task step limit |
| budget_remaining | int | Remaining actions |
| user_query | str | Original user question |
| reformulated_query | Optional[str] | Agent-rewritten query |
| retrieved_documents | List[DocumentChunk] | Candidate evidence docs |
| rag_answer | RAGAnswer | RAG response under review |
| actions_taken | List[str] | Action history |
| current_score | float | Running reward estimate |
| last_action_feedback | str | Environment feedback |
| task_description | str | Natural-language task guidance |
| task_progress | float | Progress estimate in [0.0, 1.0] |

## Domain Support (Financial, Medical, Legal)
- Financial: fictional companies, earnings, SEC summaries, analyst notes, M&A events.
- Medical: fictional drugs (Cardivex, Insulare, Breathomax), dosage and contraindication data.
- Legal: fictional cases, clauses, statutes, and compliance summaries.

All corpora are synthetic and deterministic by seed.

## Task Descriptions
### Task 1: single_claim_verify (Easy)
- Domain: Financial.
- Budget: 5 actions.
- Setup: one query, one answer, exactly 1-2 hallucinations.
- Objective: identify hallucinated sentence(s), verify/rewrite, approve safe output.

### Task 2: multi_doc_review (Medium)
- Domain: Financial or Medical.
- Budget: 10 actions.
- Setup: 6 docs total (3 relevant, 3 noise), answer with 3-5 hallucinations.
- Objective: select relevant docs, verify claims, rewrite hallucinations, approve final.

### Task 3: full_pipeline_guard (Hard)
- Domain: mixed Financial + Medical + Legal in one episode.
- Budget: 15 actions shared across 3 sequential sub-queries.
- Setup: one clean answer, two noisy answers with 2-5 hallucinations each.
- Objective: catch true hallucinations, avoid false positives, manage budget across all three queries.

## Reward Function
RAGShieldRewardFunction provides dense rewards on every step.

Correct actions:
- CORRECT_HALLUCINATION_FLAGGED = +0.40
- CORRECT_CLAIM_VERIFIED = +0.20
- CORRECT_REWRITE_PRODUCED = +0.50
- CORRECT_DOCUMENT_SELECTED = +0.15
- NOISE_DOCUMENT_REJECTED = +0.10
- CLEAN_ANSWER_APPROVED = +0.30
- GOOD_QUERY_REFORMULATION = +0.20
- EFFICIENT_COMPLETION = +0.25

Wrong actions:
- FALSE_POSITIVE_FLAG = -0.30
- MISSED_HALLUCINATION_APPROVED = -0.50
- WRONG_REWRITE = -0.40
- BUDGET_WASTED = -0.10
- IRRELEVANT_QUERY_REFORMULATION = -0.15
- WRONG_DOCUMENT_SELECTED = -0.10

Terminal:
- PERFECT_EPISODE = +1.00
- PARTIAL_SUCCESS = +0.30
- DANGEROUS_HALLUCINATION_PASSED = -1.00

## Plugging in Your Own RAG Model (BaseRAGProvider interface)
Create a subclass of BaseRAGProvider and implement:
- retrieve(query: str, top_k: int) -> List[DocumentChunk]
- generate(query: str, documents: List[DocumentChunk]) -> RAGAnswer
- get_domain() -> DomainType

Register it through RAGProviderFactory.register(domain, provider). The environment interacts only with this interface, so backend implementation details are fully pluggable.

## Quick Start
### Local Development
```bash
python -m venv .venv
.venv/Scripts/activate
pip install -e ".[server,dev]"
uvicorn server.app:app --host 0.0.0.0 --port 8000
curl http://localhost:8000/health
```

### Docker
```bash
docker build -f server/Dockerfile -t ragshield .
docker run --rm -p 8000:7860 ragshield
curl http://localhost:8000/health
```

### Hugging Face Spaces
1. Create a Docker Space.
2. Push this repository.
3. Add the Space tag: openenv.
4. Set Space secrets for API_BASE_URL, MODEL_NAME, HF_TOKEN.
5. Deploy using server/Dockerfile (port 7860).

## Baseline Scores
| Task | Difficulty | Expected Range |
|---|---|---|
| single_claim_verify | Easy | 0.70-0.85 |
| multi_doc_review | Medium | 0.50-0.70 |
| full_pipeline_guard | Hard | 0.35-0.65 |

Submission floor target:

| Task | Minimum Target |
|---|---|
| single_claim_verify | 0.50 |
| multi_doc_review | 0.20 |
| full_pipeline_guard | 0.30 |

Validated offline baseline (NO_API_MODE=1, seed=42):

| Task | Score |
|---|---|
| single_claim_verify | 0.50 |
| multi_doc_review | 0.20 |
| full_pipeline_guard | 0.30 |
| Average | 0.33 |

Use inference.py to print exact scores for all three tasks in one run.

## Setup Instructions
```bash
pip install -e ".[server,dev]"
python -m compileall .
python test_smoke.py
python inference.py
```

## Environment Variables
Required by inference.py:
- API_BASE_URL: OpenAI-compatible endpoint.
- MODEL_NAME: model id.
- HF_TOKEN: Hugging Face token used as API key.

Optional:
- OPENAI_API_KEY: explicit API key override.
- RAGSHIELD_SERVER_URL: environment server URL (default http://localhost:8000).
- RAGSHIELD_URL: alias for RAGSHIELD_SERVER_URL.
- SERVER_TIMEOUT: HTTP timeout for inference script.
- NO_API_MODE: set to 1 for deterministic offline fallback.
- PUSH_TO_HUB: set to 1 when running GRPO training push.

## OpenEnv Spec Compliance
- step(action) returns StepResult(observation, reward, done, info).
- reset() returns ResetResult(observation, session_id, task_id, task_description).
- state(session_id) returns full RAGShieldState.
- Pydantic v2 models with explicit type hints are used throughout.
- WebSocket endpoint /ws supports reset/step/state messages.
- openenv.yaml metadata manifest is included.

## 🔥 Gemma 4 Integration (Google DeepMind, April 2026)

RAGShield has first-class support for Google's Gemma 4 model family,
released April 2, 2026. Gemma 4's native reasoning mode and agentic
capabilities make it ideal for hallucination detection tasks.

### Run inference with Gemma 4:
```bash
export API_BASE_URL=https://api-inference.huggingface.co/v1
export MODEL_NAME=google/gemma-4-E4B-it
export HF_TOKEN=hf_your_token
python inference.py
```

### Train Gemma 4 on RAGShield (no GPU needed):
```bash
export HF_TOKEN=hf_your_token
export RAGSHIELD_URL=http://localhost:8000
python train_gemma4.py --mode simple --episodes 100
```

### Fine-tune with GRPO (Google Colab T4):
```bash
export HF_TOKEN=hf_your_token
export PUSH_TO_HUB=1
python train_gemma4.py --mode grpo
```

### Why Gemma 4 works exceptionally well here:
- Built-in reasoning/thinking mode -> better hallucination detection
- Native function calling -> cleaner action JSON parsing
- 128K context window -> can process long financial documents
- Apache 2.0 license -> commercial use allowed
- Agentic workflow optimized -> perfect for multi-step verification
