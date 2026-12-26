"""Settings. Every value can be overridden in the environment or in .env."""
from __future__ import annotations

import secrets
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).resolve().parent / "data"

# All three providers used across the original repositories speak the same
# OpenAI-style chat API, so one client covers them.
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash"),
    "huggingface": ("https://router.huggingface.co/v1", "openai/gpt-oss-120b"),
    "custom": ("", ""),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    storage_dir: Path = ROOT / "storage"
    frontend_dist: Path = ROOT / "frontend" / "dist"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    jwt_secret: str = ""
    token_hours: int = 12
    demo_users: bool = True

    max_upload_mb: int = 50
    max_pages: int = 600
    ocr_max_pages: int = 60
    workers: int = 2

    llm_provider: str = "groq"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_timeout: float = 60.0

    @property
    def llm_url(self) -> str:
        return (self.llm_base_url or PROVIDERS.get(self.llm_provider, ("", ""))[0]).rstrip("/")

    @property
    def llm_name(self) -> str:
        return self.llm_model or PROVIDERS.get(self.llm_provider, ("", ""))[1]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key and self.llm_url and self.llm_name)

    def secret(self) -> str:
        """JWT secret from the environment, or one generated once and kept on disk."""
        if self.jwt_secret:
            return self.jwt_secret
        path = self.storage_dir / ".jwt_secret"
        if not path.exists():
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(secrets.token_urlsafe(48))
            path.chmod(0o600)
        return path.read_text().strip()


settings = Settings()
