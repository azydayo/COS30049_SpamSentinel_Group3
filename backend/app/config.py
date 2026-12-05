"""Runtime settings read from environment variables, with safe local defaults."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

# SQLite file inside backend/, independent of the current directory.
DEFAULT_DATABASE_URL = "sqlite:///" + (Path(__file__).resolve().parents[1] / "app.db").as_posix()

# Registry of model versions, next to the model files.
DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "models" / "registry.json"

# The fine-tuned LLM adapter (text only, trained on all three datasets). Its weights are not in git.
DEFAULT_LLM_ADAPTER = Path(__file__).resolve().parents[2] / "models" / "llm_lora_pooled_text"

DEV_SECRET = "dev-secret-change-me-not-for-deployment"  # only for local development; never for a deployment


@dataclass
class Settings:
    """Everything the app needs to start; tests build their own instance."""

    database_url: str = DEFAULT_DATABASE_URL
    jwt_secret: str = DEV_SECRET
    active_model: str | None = None
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])
    repo_root: Path = Path(__file__).resolve().parents[2]
    registry_path: Path = DEFAULT_REGISTRY_PATH
    demo_password: str = "spamsentinel-demo"
    dev_secret: bool = True
    # The optional LLM second opinion. Off unless switched on (get_settings switches it on by default),
    # so tests and scripts that build Settings themselves never load a 3-billion-parameter model.
    llm_enabled: bool = False
    llm_adapter_dir: Path = DEFAULT_LLM_ADAPTER
    llm_preload: bool = True  # start loading in the background at start-up, so the first request is quick


def get_settings() -> Settings:
    """Build Settings from the environment, warning when the dev JWT secret is in use."""
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        log.warning("JWT_SECRET is not set; using the development secret (not safe for deployment)")
    origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173")
    return Settings(
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        jwt_secret=secret or DEV_SECRET,
        active_model=os.environ.get("ACTIVE_MODEL") or None,
        cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
        registry_path=Path(os.environ.get("REGISTRY_PATH") or DEFAULT_REGISTRY_PATH),
        demo_password=os.environ.get("DEMO_PASSWORD", "spamsentinel-demo"),
        dev_secret=not secret,
        llm_enabled=_on(os.environ.get("LLM", "on")),
        llm_adapter_dir=Path(os.environ.get("LLM_ADAPTER") or DEFAULT_LLM_ADAPTER),
        llm_preload=_on(os.environ.get("LLM_PRELOAD", "on")),
    )


def _on(value: str) -> bool:
    """A switch read from the environment: anything but off, 0, false or no means on."""
    return value.strip().lower() not in ("off", "0", "false", "no")
