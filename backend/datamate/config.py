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
    api_port: int = 8210
    web_origins: tuple[str, ...] = ()      # pages that may use the API; empty = the local page
    api_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")


def load_settings(path: Path = ROOT / ".env") -> Settings:
    env = {**dotenv_values(path), **os.environ}

    def get(name: str, default: str = "") -> str:
        return (env.get(name) or "").strip() or default

    def many(name: str, default: str) -> tuple[str, ...]:
        return tuple(x.strip().rstrip("/") for x in get(name, default).split(",") if x.strip())

    web_port = int(get("DATAMATE_WEB_PORT", "3210"))
    origins = many("DATAMATE_WEB_ORIGINS", f"http://127.0.0.1:{web_port},http://localhost:{web_port}")
    if "*" in origins:
        raise ValueError("DATAMATE_WEB_ORIGINS must name the page, '*' is not allowed: there is no login")
    return Settings(get("GROQ_API_KEY"), get("MONGODB_URI"), get("MONGODB_DB", "datamate"),
                    many("GROQ_MODELS", DEFAULT_MODELS), int(get("DATAMATE_API_PORT", "8210")), origins,
                    many("DATAMATE_API_HOSTS", "127.0.0.1,localhost"))
