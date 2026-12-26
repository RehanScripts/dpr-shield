"""
RAGShield — FastAPI Server
===========================
Exposes the environment over HTTP and WebSocket.
"""

from __future__ import annotations

import json
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from models import (
    ActionType,
    DomainType,
    RAGShieldAction,
    RAGShieldState,
    ResetResult,
    StepResult,
    TaskID,
)
from server.environment import RAGShieldEnvironment
from server.tasks import TASK_DEFINITIONS

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# ---------------------------------------------------------------------------
# Shared singleton environment
# ---------------------------------------------------------------------------

_env: RAGShieldEnvironment | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _env
    _env = RAGShieldEnvironment()
    logger.info("RAGShield environment initialised.")
    yield
    logger.info("RAGShield environment shutting down.")


def get_env() -> RAGShieldEnvironment:
    if _env is None:
        raise RuntimeError("Environment not initialised")
    return _env


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="RAGShield Environment",
    description="Multi-domain RAG hallucination control RL environment",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request/Response helpers
# ---------------------------------------------------------------------------

class ResetRequest(BaseModel):
    task_id: str
    domain: Optional[str] = None
    seed: Optional[int] = None


class StepRequest(BaseModel):
    session_id: str
    action: RAGShieldAction


# ---------------------------------------------------------------------------
# HTTP Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}


@app.post("/reset", response_model=ResetResult)
async def reset(req: ResetRequest) -> ResetResult:
    """Start a new episode. Returns initial observation and session_id."""
    try:
        task_id = TaskID(req.task_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid task_id: {req.task_id!r}. "
                            f"Valid values: {[t.value for t in TaskID]}")

    domain: Optional[DomainType] = None
    if req.domain:
        try:
            domain = DomainType(req.domain)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid domain: {req.domain!r}. "
                                f"Valid values: {[d.value for d in DomainType]}")

    try:
        result = get_env().reset(task_id=task_id, domain=domain, seed=req.seed)
    except Exception as exc:
        logger.exception("Error in /reset")
        raise HTTPException(status_code=500, detail=str(exc))

    return result


@app.post("/step", response_model=StepResult)
async def step(req: StepRequest) -> StepResult:
    """Execute one action. Returns observation, reward, done, info."""
    try:
        result = get_env().step(session_id=req.session_id, action=req.action)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        logger.exception("Error in /step")
        raise HTTPException(status_code=500, detail=str(exc))
    return result


@app.get("/state/{session_id}", response_model=RAGShieldState)
async def get_state(session_id: str) -> RAGShieldState:
    """Return the full state (including ground truth) for a session."""
    try:
        return get_env().state(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Session not found: {session_id!r}")


@app.get("/tasks")
async def list_tasks() -> list[dict[str, Any]]:
    """List all available tasks with descriptions and difficulty."""
    return [
        {
            "task_id": t["task_id"].value,
            "name": t["name"],
            "difficulty": t["difficulty"],
            "max_steps": t["max_steps"],
            "description": t["description"],
            "domains": [d.value for d in t["domains"]],
        }
        for t in TASK_DEFINITIONS
    ]


@app.get("/domains")
async def list_domains() -> list[dict[str, str]]:
    """List all supported knowledge domains."""
    return [
        {"domain": d.value, "description": _domain_description(d)}
        for d in DomainType
    ]


def _domain_description(domain: DomainType) -> str:
    descs = {
        DomainType.FINANCIAL: (
            "Fictional company financial data: earnings, SEC filings, analyst reports. "
            "Companies: NovaTech Corp, ClearBank Ltd, Axiom Industries, PrimeLine Holdings."
        ),
        DomainType.MEDICAL: (
            "Fictional drug information: dosages, contraindications, interactions. "
            "Drugs: Cardivex, Insulare, Breathomax."
        ),
        DomainType.LEGAL: (
            "Fictional case law, contracts, and regulatory compliance. "
            "Cases: Smith v. GlobalCorp (2019), Thornton v. Paragon Systems (2021)."
        ),
    }
    return descs.get(domain, "")


# ---------------------------------------------------------------------------
# WebSocket endpoint (OpenEnv standard transport)
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    """
    Persistent WebSocket session for the OpenEnv client.

    Message format (JSON):
    ----------------------
    Client → Server:
      { "type": "reset", "task_id": "...", "domain": "...", "seed": 42 }
      { "type": "step",  "session_id": "...", "action": { ... } }
      { "type": "state", "session_id": "..." }

    Server → Client:
      ResetResult / StepResult / RAGShieldState as JSON, or
      { "error": "..." } on failure.
    """
    await ws.accept()
    logger.info("WebSocket connection opened")

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_json({"error": "Invalid JSON"})
                continue

            msg_type = msg.get("type")

            if msg_type == "reset":
                try:
                    task_id = TaskID(msg.get("task_id", ""))
                    domain_str = msg.get("domain")
                    domain = DomainType(domain_str) if domain_str else None
                    seed = msg.get("seed")
                    result = get_env().reset(task_id=task_id, domain=domain, seed=seed)
                    await ws.send_text(result.model_dump_json())
                except Exception as exc:
                    await ws.send_json({"error": str(exc)})

            elif msg_type == "step":
                try:
                    session_id = msg["session_id"]
                    action = RAGShieldAction.model_validate(msg["action"])
                    result = get_env().step(session_id=session_id, action=action)
                    await ws.send_text(result.model_dump_json())
                except Exception as exc:
                    await ws.send_json({"error": str(exc)})

            elif msg_type == "state":
                try:
                    session_id = msg["session_id"]
                    result = get_env().state(session_id)
                    await ws.send_text(result.model_dump_json())
                except Exception as exc:
                    await ws.send_json({"error": str(exc)})

            else:
                await ws.send_json({"error": f"Unknown message type: {msg_type!r}"})

    except WebSocketDisconnect:
        logger.info("WebSocket connection closed")
    except Exception as exc:
        logger.exception("WebSocket error: %s", exc)
        try:
            await ws.send_json({"error": str(exc)})
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    """Run the FastAPI server process."""
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("server.app:app", host="0.0.0.0", port=port, reload=False)


if __name__ == "__main__":
    main()
