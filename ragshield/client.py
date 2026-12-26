"""Typed OpenEnv client for RAGShield over WebSocket transport."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

import httpx
import websockets

from models import DomainType, RAGShieldAction, RAGShieldState, ResetResult, StepResult, TaskID

logger = logging.getLogger(__name__)

try:
    from openenv_core.client import EnvClient, SyncEnvClient
except Exception:
    try:
        from openenv_core import EnvClient, SyncEnvClient
    except Exception:
        class EnvClient:  # type: ignore[no-redef]
            """Fallback shim when openenv-core is unavailable."""

        class SyncEnvClient:  # type: ignore[no-redef]
            """Fallback shim when openenv-core is unavailable."""


def _http_to_ws(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.startswith("https://"):
        return "wss://" + base[len("https://"):]
    if base.startswith("http://"):
        return "ws://" + base[len("http://"):]
    return "ws://" + base


class RAGShieldEnv(EnvClient):
    """Async EnvClient implementation using the server WebSocket endpoint."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        websocket_url: Optional[str] = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        super().__init__()
        self._base_url = base_url.rstrip("/")
        self._ws_url = websocket_url or f"{_http_to_ws(self._base_url)}/ws"
        self._timeout = timeout_seconds
        self._http = httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout)
        self._ws: Optional[Any] = None
        self._ws_lock = asyncio.Lock()
        self._session_id: Optional[str] = None

    async def __aenter__(self) -> "RAGShieldEnv":
        await self._ensure_ws()
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    async def close(self) -> None:
        """Close HTTP and WebSocket resources."""
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
        await self._http.aclose()

    async def _ensure_ws(self) -> Any:
        if self._ws is None or getattr(self._ws, "closed", False):
            self._ws = await websockets.connect(self._ws_url)
        return self._ws

    async def _send_ws(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with self._ws_lock:
            ws = await self._ensure_ws()
            await ws.send(json.dumps(payload))
            raw = await ws.recv()

        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(str(data["error"]))
        if not isinstance(data, dict):
            raise RuntimeError("Server returned non-JSON payload")
        return data

    async def reset(
        self,
        task_id: TaskID,
        domain: Optional[DomainType] = None,
        seed: Optional[int] = None,
    ) -> ResetResult:
        """Start a new episode and return the initial observation."""
        payload: dict[str, Any] = {"type": "reset", "task_id": task_id.value}
        if domain is not None:
            payload["domain"] = domain.value
        if seed is not None:
            payload["seed"] = seed
        data = await self._send_ws(payload)
        result = ResetResult.model_validate(data)
        self._session_id = result.session_id
        return result

    async def step(self, action: RAGShieldAction) -> StepResult:
        """Execute one action for the active session."""
        if not self._session_id:
            raise RuntimeError("Call reset() before step().")
        payload = {
            "type": "step",
            "session_id": self._session_id,
            "action": action.model_dump(),
        }
        data = await self._send_ws(payload)
        return StepResult.model_validate(data)

    async def state(self) -> RAGShieldState:
        """Get full hidden state for the active session."""
        if not self._session_id:
            raise RuntimeError("Call reset() before state().")
        data = await self._send_ws({"type": "state", "session_id": self._session_id})
        return RAGShieldState.model_validate(data)

    async def health(self) -> dict[str, Any]:
        """Check server liveness over HTTP."""
        response = await self._http.get("/health")
        response.raise_for_status()
        return dict(response.json())

    @classmethod
    def sync(
        cls,
        base_url: str = "http://localhost:8000",
        websocket_url: Optional[str] = None,
        timeout_seconds: float = 60.0,
    ) -> "SyncRAGShieldEnv":
        """Return a SyncEnvClient-compatible wrapper."""
        return SyncRAGShieldEnv(
            base_url=base_url,
            websocket_url=websocket_url,
            timeout_seconds=timeout_seconds,
        )


class SyncRAGShieldEnv(SyncEnvClient):
    """Synchronous wrapper around RAGShieldEnv."""

    def __init__(
        self,
        base_url: str = "http://localhost:8000",
        websocket_url: Optional[str] = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        super().__init__()
        self._async_env = RAGShieldEnv(
            base_url=base_url,
            websocket_url=websocket_url,
            timeout_seconds=timeout_seconds,
        )

    def _run(self, coro: Any) -> Any:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures

                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(asyncio.run, coro)
                    return future.result()
            return loop.run_until_complete(coro)
        except RuntimeError:
            return asyncio.run(coro)

    def reset(
        self,
        task_id: TaskID,
        domain: Optional[DomainType] = None,
        seed: Optional[int] = None,
    ) -> ResetResult:
        return self._run(self._async_env.reset(task_id=task_id, domain=domain, seed=seed))

    def step(self, action: RAGShieldAction) -> StepResult:
        return self._run(self._async_env.step(action))

    def state(self) -> RAGShieldState:
        return self._run(self._async_env.state())

    def health(self) -> dict[str, Any]:
        return self._run(self._async_env.health())

    def close(self) -> None:
        """Close underlying async resources."""
        self._run(self._async_env.close())

    def __enter__(self) -> "SyncRAGShieldEnv":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
