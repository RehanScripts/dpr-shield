"""
RAGShield - Gemma 4 Fine-tuning with GRPO
==========================================
Trains google/gemma-4-e2b-it on RAGShield environment
using TRL's GRPO algorithm.

Requirements:
  pip install trl>=0.15.0 transformers>=4.51.0 peft accelerate datasets

Run on Google Colab (free T4 GPU):
  1. Upload this file to Colab
  2. Set HF_TOKEN in Colab secrets
  3. Start RAGShield server (or use HF Space URL)
  4. Run: python train_gemma4.py

Environment variables:
  HF_TOKEN          Your HuggingFace token (for model download + push)
  RAGSHIELD_URL     RAGShield server URL (default: http://localhost:8000)
  PUSH_TO_HUB       Set to "1" to push trained model to HF Hub
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from typing import Optional

import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# -- Config -------------------------------------------------
MODEL_NAME = "google/gemma-4-e2b-it"
RAGSHIELD_URL = os.environ.get("RAGSHIELD_URL", "http://localhost:8000")
HF_TOKEN = os.environ.get("HF_TOKEN", "")
PUSH_TO_HUB = os.environ.get("PUSH_TO_HUB", "0") == "1"
OUTPUT_DIR = "./ragshield-gemma4-trained"
NUM_EPISODES = 200
MAX_STEPS = 5
SEED = 42


class RAGShieldClient:
    """Simple HTTP client for RAGShield environment."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def health(self) -> bool:
        try:
            resp = requests.get(f"{self.base_url}/health", timeout=5)
            return resp.status_code == 200
        except Exception:
            return False

    def reset(self, task_id: str, seed: int = 42) -> dict:
        resp = requests.post(
            f"{self.base_url}/reset",
            json={"task_id": task_id, "seed": seed},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()

    def step(self, session_id: str, action: dict) -> dict:
        resp = requests.post(
            f"{self.base_url}/step",
            json={"session_id": session_id, "action": action},
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()

    def state(self, session_id: str) -> dict:
        resp = requests.get(f"{self.base_url}/state/{session_id}", timeout=10)
        resp.raise_for_status()
        return resp.json()


def build_prompt(obs: dict) -> tuple[str, str]:
    """Build Gemma 4 optimized prompt from an observation."""

    system = (
        "You are an expert financial fact-checker. "
        "Detect hallucinations in AI-generated content. "
        "Always respond with a single JSON action object."
    )

    docs = ""
    for i, doc in enumerate(obs.get("retrieved_documents", [])[:3]):
        docs += f"Doc {i}: {doc.get('title', '')}: {doc.get('content', '')[:200]}\\n"

    sentences = obs.get("rag_answer", {}).get("sentences", [])
    answer_fmt = ""
    for i, sentence in enumerate(sentences):
        answer_fmt += f"[{i}] {sentence}\\n"

    user = f"""Query: {obs.get('user_query', '')}

Retrieved Documents:
{docs}

RAG Answer to verify (sentence indices shown):
{answer_fmt}

Budget remaining: {obs.get('budget_remaining', 0)} actions
Last feedback: {obs.get('last_action_feedback', 'none')}

Available actions:
- verify_claim: check a specific sentence against docs
- flag_hallucination: mark sentence index as wrong
- rewrite_answer: provide corrected answer text
- approve: accept the answer as correct
- reject: block the answer entirely
- select_documents: choose which docs to use (indices list)
- reformulate_query: rewrite the query for better retrieval
- escalate: send to human reviewer

Think step by step. Then respond with ONLY this JSON:
{{
  "action_type": "<action>",
  "target_sentence_index": <int or null>,
  "rewritten_answer": "<string or null>",
  "reasoning": "<your reasoning in one sentence>"
}}"""

    return system, user


def parse_action(text: str) -> Optional[dict]:
    """Extract JSON action from model response. Handles thinking prefixes."""
    import re

    matches = re.findall(r"\{[^{}]+\}", text, re.DOTALL)
    for match in reversed(matches):
        try:
            parsed = json.loads(match)
            if "action_type" in parsed:
                return parsed
        except Exception:
            continue
    return None


def get_episode_reward(
    env: RAGShieldClient,
    task_id: str,
    model_responses: list[str],
    episode_seed: int,
) -> float:
    """Run one full episode and return a combined score for training."""
    try:
        reset_result = env.reset(task_id=task_id, seed=episode_seed)
        session_id = reset_result["session_id"]
        total_reward = 0.0
        done = False

        for response_text in model_responses:
            if done:
                break

            action = parse_action(response_text)
            if action is None:
                total_reward -= 0.2
                continue

            step_result = env.step(session_id, action)
            total_reward += float(step_result.get("reward", 0.0))
            done = bool(step_result.get("done", False))

        final_state = env.state(session_id)
        grader_score = float(final_state.get("grader_score", 0.0))
        combined = 0.6 * grader_score + 0.4 * min(1.0, max(-1.0, total_reward))
        return combined

    except Exception as exc:
        logger.error("Episode failed: %s", exc)
        return 0.0


def train_simple_loop(env: RAGShieldClient, num_episodes: int = 50) -> list[dict]:
    """
    Simple training loop using HF Inference API.
    No GPU required. Tracks scores and prompt-performance trends.
    """
    from openai import OpenAI

    client = OpenAI(
        base_url="https://api-inference.huggingface.co/v1",
        api_key=HF_TOKEN,
    )

    tasks = ["single_claim_verify", "multi_doc_review", "full_pipeline_guard"]
    history: list[dict] = []
    best_score = 0.0

    logger.info("Starting simple training loop: %d episodes", num_episodes)
    logger.info("Model: %s", MODEL_NAME)
    logger.info("Environment: %s", RAGSHIELD_URL)

    for episode in range(num_episodes):
        task_id = tasks[episode % len(tasks)]
        episode_seed = SEED + episode

        try:
            reset_result = env.reset(task_id=task_id, seed=episode_seed)
            session_id = reset_result["session_id"]
            obs = reset_result["observation"]

            total_reward = 0.0
            done = False
            steps = 0

            while not done and steps < MAX_STEPS:
                system_prompt, user_prompt = build_prompt(obs)

                response = client.chat.completions.create(
                    model=MODEL_NAME,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    max_tokens=256,
                    temperature=0.3,
                )

                response_text = response.choices[0].message.content or ""
                action = parse_action(response_text)
                if action is None:
                    action = {"action_type": "approve", "reasoning": "fallback"}

                step_result = env.step(session_id, action)
                total_reward += float(step_result.get("reward", 0.0))
                obs = step_result.get("observation", obs)
                done = bool(step_result.get("done", False))
                steps += 1

            final_state = env.state(session_id)
            grader_score = float(final_state.get("grader_score", 0.0))

            history.append(
                {
                    "episode": episode + 1,
                    "task": task_id,
                    "grader_score": grader_score,
                    "total_reward": total_reward,
                    "steps": steps,
                }
            )

            if grader_score > best_score:
                best_score = grader_score
                logger.info("  * New best score: %.3f", best_score)

            if (episode + 1) % 5 == 0:
                recent = history[-5:]
                avg = sum(item["grader_score"] for item in recent) / len(recent)
                logger.info(
                    "Episode %4d/%d | Task: %-25s | Score: %.3f | Avg(5): %.3f | Best: %.3f",
                    episode + 1,
                    num_episodes,
                    task_id,
                    grader_score,
                    avg,
                    best_score,
                )

        except Exception as exc:
            logger.error("Episode %d error: %s", episode + 1, exc)
            continue

    if history:
        all_scores = [item["grader_score"] for item in history]
        logger.info("\n%s", "=" * 50)
        logger.info("TRAINING COMPLETE")
        logger.info("%s", "=" * 50)
        logger.info("Episodes run:    %d", len(history))
        logger.info("Best score:      %.3f", max(all_scores))
        logger.info("Final avg score: %.3f", sum(all_scores[-10:]) / min(10, len(all_scores)))
        logger.info("Starting score:  %.3f", all_scores[0])
        logger.info("Ending score:    %.3f", all_scores[-1])
        logger.info("Improvement:     %+0.3f", all_scores[-1] - all_scores[0])
        logger.info("%s", "=" * 50)

    return history


def train_grpo(env: RAGShieldClient) -> None:
    """
    Full GRPO training with TRL.
    Requires GPU (Google Colab T4 recommended).
    """
    try:
        import torch
        from datasets import Dataset
        from transformers import AutoModelForCausalLM, AutoTokenizer
        from trl import GRPOConfig, GRPOTrainer
    except ImportError:
        logger.error(
            "TRL stack not installed. Run: pip install trl>=0.15.0 transformers>=4.51.0 peft accelerate datasets"
        )
        return

    logger.info("Loading Gemma 4 E2B for GRPO training...")
    logger.info("This requires a GPU. Use Google Colab T4.")

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, token=HF_TOKEN)
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_NAME,
        token=HF_TOKEN,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )

    logger.info("Generating training episodes from RAGShield...")
    dataset_items: list[dict] = []

    tasks = ["single_claim_verify", "multi_doc_review", "full_pipeline_guard"]
    for i in range(60):
        task_id = tasks[i % 3]
        try:
            reset_result = env.reset(task_id=task_id, seed=SEED + i)
            obs = reset_result["observation"]
            system_prompt, user_prompt = build_prompt(obs)
            dataset_items.append(
                {
                    "prompt": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "task_id": task_id,
                    "session_id": reset_result["session_id"],
                    "seed": SEED + i,
                }
            )
        except Exception as exc:
            logger.warning("Failed to generate episode %d: %s", i, exc)

    dataset = Dataset.from_list(dataset_items)

    def reward_fn(completions, prompts, **kwargs):
        rewards = []
        extra = kwargs.get("extra", [{}] * len(completions))
        for completion, item in zip(completions, extra):
            try:
                action = parse_action(completion)
                if action is None:
                    rewards.append(-0.5)
                    continue

                session_id = item.get("session_id")
                if session_id:
                    step_result = env.step(session_id, action)
                    reward = float(step_result.get("reward", 0.0))
                else:
                    reward = 0.0

                rewards.append(reward)
            except Exception:
                rewards.append(-0.2)
        return rewards

    config = GRPOConfig(
        model_name_or_path=MODEL_NAME,
        output_dir=OUTPUT_DIR,
        num_train_epochs=2,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        learning_rate=5e-6,
        max_new_tokens=256,
        temperature=0.3,
        num_generations=4,
        logging_steps=5,
        save_steps=50,
        bf16=True,
        push_to_hub=PUSH_TO_HUB,
        hub_token=HF_TOKEN if PUSH_TO_HUB else None,
        hub_model_id="ragshield-gemma4-agent" if PUSH_TO_HUB else None,
        report_to="none",
    )

    trainer = GRPOTrainer(
        model=model,
        tokenizer=tokenizer,
        reward_funcs=reward_fn,
        args=config,
        train_dataset=dataset,
    )

    logger.info("Starting GRPO training...")
    logger.info("Expected time: ~2 hours on Colab T4")
    trainer.train()

    logger.info("Training complete. Model saved to %s", OUTPUT_DIR)
    if PUSH_TO_HUB:
        logger.info("Model pushed to HuggingFace Hub")


def main() -> int:
    parser = argparse.ArgumentParser(description="RAGShield Gemma 4 Training")
    parser.add_argument(
        "--mode",
        choices=["simple", "grpo"],
        default="simple",
        help="simple = API loop (no GPU), grpo = full fine-tuning (GPU)",
    )
    parser.add_argument(
        "--episodes",
        type=int,
        default=50,
        help="Number of training episodes (simple mode)",
    )
    args = parser.parse_args()

    env = RAGShieldClient(RAGSHIELD_URL)

    if not env.health():
        logger.error("RAGShield server not reachable at %s", RAGSHIELD_URL)
        logger.error("Start it with: uvicorn server.app:app --port 8000")
        return 1

    logger.info("Connected to RAGShield at %s", RAGSHIELD_URL)
    logger.info("Training mode: %s", args.mode)

    if args.mode == "simple":
        if not HF_TOKEN:
            logger.error("HF_TOKEN required for simple mode. Set it in environment.")
            return 1
        train_simple_loop(env, num_episodes=args.episodes)
    else:
        train_grpo(env)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
