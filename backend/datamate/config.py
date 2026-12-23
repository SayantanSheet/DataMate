"""Settings from .env. Secrets stay in this object: they are never put into os.environ
(child processes would inherit them) and never appear in a repr or a log."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODELS = "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b"


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = field(default="", repr=False)
    mongodb_uri: str = field(default="", repr=False)
    mongodb_db: str = "datamate"
    models: tuple[str, ...] = tuple(DEFAULT_MODELS.split(","))


def load_settings(path: Path = ROOT / ".env") -> Settings:
    env = {**dotenv_values(path), **os.environ}

    def get(name: str, default: str = "") -> str:
        return (env.get(name) or "").strip() or default

    models = tuple(m.strip() for m in get("GROQ_MODELS", DEFAULT_MODELS).split(",") if m.strip())
    return Settings(get("GROQ_API_KEY"), get("MONGODB_URI"), get("MONGODB_DB", "datamate"), models)
