import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_session_id() -> str:
    return f"sb_{secrets.token_hex(4)}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGENTDESK_", env_file=".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8080
    frontend_origin: str = "http://localhost:3000"
    target_url: str = ""
    project_dir: Path = Field(default_factory=lambda: Path.cwd())
    session_id: str = Field(default_factory=_default_session_id)
    sandbox_mode: str = "demo"  # "demo" | "host" | "docker"
    enable_host_subprocess: bool = False
    enable_git_snapshots: bool = False
    browser_localhost_host: str = "localhost"
    audit_log_path: Path | None = None

    # API key for HTTP server auth. Empty = auth disabled (local mode).
    # Set AGENTDESK_API_KEY=your-secret to protect the HTTP endpoints.
    api_key: str = ""

    # ── Agent / autonomous mode ───────────────────────────────────────────────
    # FREE_MODE: auto-enable mocking (scenario=success), cassette replay, max audit.
    # One env var to rule them all for zero-cost local development.
    free_mode: bool = False

    # RECORD_MODE: when a cassette is missing, proxy to the real API, save cassette.
    # Requires a real API key in the forwarded request's Authorization header.
    record_mode: bool = False

    # CASSETTE_MODE: serve cassettes when available; fall through to fixtures when not.
    # Automatically enabled when free_mode=True.
    cassette_mode: bool = False

    @property
    def workspace_dir(self) -> Path:
        return self.project_dir.resolve()

    @property
    def effective_cassette_mode(self) -> bool:
        return self.cassette_mode or self.free_mode

    @property
    def effective_free_mode(self) -> bool:
        return self.free_mode


@lru_cache
def get_settings() -> Settings:
    return Settings()
