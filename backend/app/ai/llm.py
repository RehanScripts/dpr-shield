"""One small client for any OpenAI-style chat API (Groq, Gemini, Hugging Face, or a local server)."""
from __future__ import annotations

import json
import re
import time

import httpx

from ..config import settings


class LLMError(RuntimeError):
    pass


def chat(system: str, user: str, *, as_json: bool = False, max_tokens: int = 4000) -> str:
    if not settings.llm_enabled:
        raise LLMError("No AI key is set.")
    body = {"model": settings.llm_name, "temperature": 0.1, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if as_json:
        body["response_format"] = {"type": "json_object"}
    for attempt in range(3):
        try:
            r = httpx.post(f"{settings.llm_url}/chat/completions", json=body, timeout=settings.llm_timeout,
                           headers={"Authorization": f"Bearer {settings.llm_api_key}"})
        except httpx.HTTPError as exc:
            if attempt == 2:
                raise LLMError(f"The AI service could not be reached ({type(exc).__name__}).") from exc
            time.sleep(1.5 * 2 ** attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            if attempt < 2:
                wait = r.headers.get("retry-after", "")
                time.sleep(min(20, float(wait)) if wait.replace(".", "", 1).isdigit() else 1.5 * 2 ** attempt)
                continue
            raise LLMError("The AI service is busy or over its limit. Try again in a minute.")
        if r.status_code in (401, 403):
            raise LLMError("The AI key was rejected. Check LLM_API_KEY.")
        if r.status_code == 404:
            raise LLMError(f"The AI model '{settings.llm_name}' is not available. Set LLM_MODEL to a current model.")
        if r.status_code >= 400:
            raise LLMError(f"The AI service refused the request (HTTP {r.status_code}).")
        try:
            return r.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError("The AI service sent a reply that could not be read.") from exc
    raise LLMError("The AI service did not answer.")


def chat_json(system: str, user: str) -> dict:
    raw = chat(system, user, as_json=True)
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        data = json.loads(m[0]) if m else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise LLMError("The AI service did not return valid JSON.")
    return data
