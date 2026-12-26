#!/usr/bin/env python3
"""RAGShield inference runner with strict hackathon stdout formatting."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

import httpx
from dotenv import load_dotenv
from openai import OpenAI


load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


API_BASE_URL: str = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME: str = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-7B-Instruct")
HF_TOKEN: str = os.getenv("HF_TOKEN", "")
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", HF_TOKEN or "sk-placeholder")
NO_API_MODE: str = os.getenv("NO_API_MODE", "").strip().lower()

RAGSHIELD_SERVER_URL: str = os.getenv(
    "RAGSHIELD_SERVER_URL",
    os.getenv("RAGSHIELD_URL", "http://localhost:8000"),
)
SERVER_TIMEOUT: int = int(os.getenv("SERVER_TIMEOUT", "60"))
MAX_TOTAL_SECONDS: int = 20 * 60
BENCHMARK: str = os.getenv("RAGSHIELD_BENCHMARK", "ragshield")
SUCCESS_SCORE_THRESHOLD: float = float(os.getenv("SUCCESS_SCORE_THRESHOLD", "0.1"))

TASKS: list[tuple[str, str]] = [
    ("single_claim_verify", "Task 1 (EASY)   - single_claim_verify"),
    ("multi_doc_review", "Task 2 (MEDIUM) - multi_doc_review"),
    ("full_pipeline_guard", "Task 3 (HARD)   - full_pipeline_guard"),
]

USE_GEMMA_PROMPT_FORMAT: bool = "gemma" in MODEL_NAME.lower()
MODEL_MAX_TOKENS: int = 512 if USE_GEMMA_PROMPT_FORMAT else 300
MODEL_TEMPERATURE: float = 0.3 if USE_GEMMA_PROMPT_FORMAT else 0.7


logging.basicConfig(level=logging.ERROR, stream=sys.stderr)
logger = logging.getLogger("ragshield.inference")


DEFAULT_SYSTEM_PROMPT = """You are an expert RAG quality controller.
Return ONLY valid JSON for one next action with fields matching:
{"action_type": "...", "target_sentence_index": 0, "selected_doc_indices": [...], "rewritten_query": "...", "rewritten_answer": "...", "reasoning": "...", "claim_to_verify": "..."}

Allowed action_type values:
- reformulate_query
- select_documents
- verify_claim
- flag_hallucination
- rewrite_answer
- approve
- reject
- escalate
"""

GEMMA_SYSTEM_PROMPT = """You are an expert financial fact-checker and RAG quality controller. Your job is to detect hallucinations in AI-generated financial content and correct them. Think step by step before deciding on an action. Always respond with valid JSON.

Allowed action_type values:
- reformulate_query
- select_documents
- verify_claim
- flag_hallucination
- rewrite_answer
- approve
- reject
- escalate
"""


def get_system_prompt() -> str:
    return GEMMA_SYSTEM_PROMPT if USE_GEMMA_PROMPT_FORMAT else DEFAULT_SYSTEM_PROMPT


def _sanitize_inline(value: Any) -> str:
    text = str(value)
    text = text.replace("\n", " ").replace("\r", " ")
    return text.strip()


def _bool_text(value: bool) -> str:
    return "true" if value else "false"


def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def log_step(step: int, action: str, reward: float, done: bool, error: Optional[str]) -> None:
    error_val = _sanitize_inline(error) if error else "null"
    print(
        f"[STEP]  step={step} action={_sanitize_inline(action)} reward={reward:.2f} "
        f"done={_bool_text(done)} error={error_val}",
        flush=True,
    )


def log_end(success: bool, steps: int, rewards: list[float]) -> None:
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    print(f"[END] success={_bool_text(success)} steps={steps} rewards={rewards_str}", flush=True)


def build_openai_client() -> OpenAI:
    api_base = os.environ.get("API_BASE_URL", API_BASE_URL)
    # HF Inference OpenAI-compatible usage uses HF_TOKEN as api_key.
    api_key = os.environ.get("HF_TOKEN", HF_TOKEN) or os.environ.get("OPENAI_API_KEY", OPENAI_API_KEY)
    return OpenAI(api_key=api_key, base_url=api_base, max_retries=0, timeout=10)


def use_online_llm() -> bool:
    if NO_API_MODE in {"1", "true", "yes", "on"}:
        return False

    placeholders = {
        "",
        "your_groq_api_key_here",
        "your_hugging_face_token_here",
        "hf_your_huggingface_token_here",
        "hf_your_token_here",
        "sk-placeholder",
    }
    if HF_TOKEN.strip().lower() in placeholders and OPENAI_API_KEY.strip().lower() in placeholders:
        return False
    return True


def _server_is_up(url: str) -> bool:
    try:
        resp = httpx.get(f"{url}/health", timeout=5)
        return resp.status_code == 200
    except Exception:
        return False


_server_proc: Optional[subprocess.Popen] = None


def ensure_server_running(url: str = RAGSHIELD_SERVER_URL) -> None:
    global _server_proc

    if _server_is_up(url):
        return

    if "localhost" not in url and "127.0.0.1" not in url:
        raise RuntimeError(
            f"RAGShield server not reachable at {url}. "
            "Set RAGSHIELD_SERVER_URL to a running server, or start a local server."
        )

    root = os.path.dirname(os.path.abspath(__file__))
    _server_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "server.app:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
            "--log-level",
            "warning",
        ],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    for _ in range(30):
        time.sleep(1)
        if _server_is_up(url):
            return
        if _server_proc.poll() is not None:
            stderr = _server_proc.stderr.read().decode(errors="replace")[-2000:]
            raise RuntimeError(f"Server process died. STDERR: {stderr}")

    raise RuntimeError("Server did not start within 30 seconds.")


def shutdown_server() -> None:
    global _server_proc
    if _server_proc and _server_proc.poll() is None:
        _server_proc.terminate()
    _server_proc = None


def build_user_prompt(obs: dict[str, Any]) -> str:
    docs = obs.get("retrieved_documents", [])
    rag = obs.get("rag_answer", {})
    sentences = rag.get("sentences", [])

    lines = [
        f"task={obs.get('task_id')}",
        f"domain={obs.get('domain')}",
        f"step={obs.get('step')} budget={obs.get('budget_remaining')}",
        f"query={obs.get('user_query', '')}",
    ]

    if obs.get("reformulated_query"):
        lines.append(f"reformulated_query={obs.get('reformulated_query')}")

    lines.append("documents:")
    for idx, doc in enumerate(docs[:5]):
        title = _sanitize_inline(doc.get("title", ""))
        content = _sanitize_inline(doc.get("content", ""))[:260]
        lines.append(f"[{idx}] {title} :: {content}")

    lines.append("answer_sentences:")
    for idx, sent in enumerate(sentences):
        lines.append(f"[{idx}] {_sanitize_inline(sent)}")

    if USE_GEMMA_PROMPT_FORMAT:
        lines.append("Think carefully about the claims before acting.")

    lines.append("Return one JSON action.")
    return "\n".join(lines)


def extract_json(text: str) -> Optional[dict[str, Any]]:
    # Find last {...} block in response. This handles Gemma thinking prefix.
    matches = re.findall(r"\{[^{}]+\}", text, re.DOTALL)
    for match in reversed(matches):
        try:
            parsed = json.loads(match)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


def parse_action(response_text: str) -> Optional[dict[str, Any]]:
    text = response_text.strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        try:
            parsed = json.loads(fenced.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    inline = re.search(r"\{.*\}", text, re.DOTALL)
    if inline:
        try:
            parsed = json.loads(inline.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    parsed = extract_json(text)
    if isinstance(parsed, dict):
        return parsed

    return None


def _offline_policy_action(obs: dict[str, Any], step_idx: int) -> dict[str, Any]:
    sentences = obs.get("rag_answer", {}).get("sentences", [])
    budget = int(obs.get("budget_remaining", 0) or 0)

    if budget <= 1:
        return {"action_type": "approve", "reasoning": "budget_guard"}

    phase = step_idx % 3
    target_idx = min(step_idx // 3, max(len(sentences) - 1, 0))
    if phase == 0:
        claim = sentences[target_idx] if sentences else "verify"
        return {
            "action_type": "verify_claim",
            "target_sentence_index": target_idx,
            "claim_to_verify": claim,
            "reasoning": "offline_verify",
        }
    if phase == 1:
        return {
            "action_type": "flag_hallucination",
            "target_sentence_index": target_idx,
            "reasoning": "offline_flag",
        }
    return {"action_type": "approve", "reasoning": "offline_approve"}


def _action_to_string(action: dict[str, Any]) -> str:
    return json.dumps(action, ensure_ascii=True, separators=(",", ":"))


def run_task(
    client: OpenAI,
    http: httpx.Client,
    task_id: str,
    seed: int,
    online_mode: bool,
) -> tuple[float, bool]:
    rewards: list[float] = []
    steps_taken = 0
    success = False
    had_error = False
    grader_score = 0.0
    session_id: Optional[str] = None

    log_start(task=task_id, env=BENCHMARK, model=MODEL_NAME)

    try:
        reset_resp = http.post("/reset", json={"task_id": task_id, "seed": seed})
        reset_resp.raise_for_status()
        reset_data = reset_resp.json()
        session_id = str(reset_data["session_id"])
        obs: dict[str, Any] = reset_data["observation"]

        done = False
        messages = [{"role": "system", "content": get_system_prompt()}]
        task_start = time.time()

        while not done:
            if time.time() - task_start > MAX_TOTAL_SECONDS:
                action_dict = {"action_type": "approve", "reasoning": "runtime_guard"}
            else:
                if online_mode:
                    user_prompt = build_user_prompt(obs)
                    messages_this_step = messages + [{"role": "user", "content": user_prompt}]
                    try:
                        llm_resp = client.chat.completions.create(
                            model=MODEL_NAME,
                            messages=messages_this_step,
                            temperature=MODEL_TEMPERATURE,
                            max_tokens=MODEL_MAX_TOKENS,
                            timeout=10,
                        )
                        response_text = (llm_resp.choices[0].message.content or "").strip()
                        action_dict = parse_action(response_text) or _offline_policy_action(obs, steps_taken)
                    except Exception:
                        online_mode = False
                        action_dict = _offline_policy_action(obs, steps_taken)
                else:
                    action_dict = _offline_policy_action(obs, steps_taken)

            step_payload = {"session_id": session_id, "action": action_dict}
            step_resp = http.post("/step", json=step_payload)
            step_resp.raise_for_status()
            step_data = step_resp.json()

            reward = float(step_data.get("reward", 0.0))
            done = bool(step_data.get("done", False))
            info = step_data.get("info") if isinstance(step_data.get("info"), dict) else {}
            last_error = info.get("last_action_error") or info.get("error")

            steps_taken += 1
            rewards.append(reward)
            log_step(
                step=steps_taken,
                action=_action_to_string(action_dict),
                reward=reward,
                done=done,
                error=last_error if isinstance(last_error, str) else None,
            )

            obs = step_data.get("observation", obs)

            if online_mode:
                messages.append({"role": "user", "content": build_user_prompt(obs)})
                messages.append({"role": "assistant", "content": _action_to_string(action_dict)})
                if len(messages) > 20:
                    messages = [messages[0]] + messages[-14:]

            if done:
                break

            if steps_taken >= 20:
                approve_action = {"action_type": "approve", "reasoning": "step_guard"}
                force_resp = http.post("/step", json={"session_id": session_id, "action": approve_action})
                force_resp.raise_for_status()
                force_data = force_resp.json()

                reward = float(force_data.get("reward", 0.0))
                done = bool(force_data.get("done", True))
                info = force_data.get("info") if isinstance(force_data.get("info"), dict) else {}
                last_error = info.get("last_action_error") or info.get("error")

                steps_taken += 1
                rewards.append(reward)
                log_step(
                    step=steps_taken,
                    action=_action_to_string(approve_action),
                    reward=reward,
                    done=done,
                    error=last_error if isinstance(last_error, str) else None,
                )
                break

        if session_id is not None:
            state_resp = http.get(f"/state/{session_id}")
            state_resp.raise_for_status()
            state_data = state_resp.json()
            grader_score = float(state_data.get("grader_score", 0.0))

        success = grader_score >= SUCCESS_SCORE_THRESHOLD

    except Exception as exc:
        had_error = True
        logger.error("Task %s failed: %s", task_id, exc)
        success = False

    finally:
        log_end(success=success, steps=steps_taken, rewards=rewards)

    return grader_score, had_error


def main() -> int:
    start_time = time.time()

    try:
        ensure_server_running(RAGSHIELD_SERVER_URL)
    except Exception as exc:
        print(f"[ERROR] {exc}", flush=True)
        return 1

    client = build_openai_client()
    online_mode = use_online_llm()
    scores: list[tuple[str, float]] = []
    had_failure = False

    try:
        with httpx.Client(base_url=RAGSHIELD_SERVER_URL, timeout=SERVER_TIMEOUT) as http:
            for task_id, label in TASKS:
                if time.time() - start_time > MAX_TOTAL_SECONDS:
                    had_failure = True
                    scores.append((label, 0.0))
                    continue

                score, task_error = run_task(
                    client=client,
                    http=http,
                    task_id=task_id,
                    seed=42,
                    online_mode=online_mode,
                )
                had_failure = had_failure or task_error
                scores.append((label, score))
    finally:
        shutdown_server()

    # Keep final summary table output.
    print("=" * 52)
    print("  RAGShield Baseline Results")
    print("=" * 52)
    for label, score in scores:
        bar = "#" * int(score * 20) + "." * (20 - int(score * 20))
        print(f"  {label:<36}: {score:.2f}  |{bar}|")
    avg = sum(s for _, s in scores) / len(scores) if scores else 0.0
    print("-" * 52)
    print(f"  Average Score      : {avg:.2f}")
    print(f"  Total elapsed      : {time.time() - start_time:.1f}s")
    print("=" * 52)

    return 1 if had_failure else 0


if __name__ == "__main__":
    raise SystemExit(main())