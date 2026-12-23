"""MongoDB Atlas database `datamate`: answered questions and the LLM/profile cache.

If MongoDB can't be reached, MemoryStore keeps the CLI working (nothing is remembered
between runs) and the CLI says so. The URI is a secret: `redact` hides it in messages.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

_URI = re.compile(r"mongodb(\+srv)?://\S*", re.I)
# databases of other projects on the same cluster
PROTECTED_DBS = {"clipmate", "hiremate", "admin", "local", "config"}
CACHE_DAYS = 30


def redact(text: object) -> str:
    return _URI.sub("mongodb://***", str(text))


def cache_key(kind: str, payload: Any) -> str:
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return f"{kind}:" + hashlib.sha256(blob.encode()).hexdigest()


class Store(Protocol):
    kind: str

    def cache_get(self, key: str) -> dict | None: ...
    def cache_set(self, key: str, value: dict) -> None: ...
    def save_question(self, doc: dict) -> None: ...
    def close(self) -> None: ...


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self.cache: dict[str, dict] = {}
        self.questions: list[dict] = []

    def cache_get(self, key: str) -> dict | None:
        return self.cache.get(key)

    def cache_set(self, key: str, value: dict) -> None:
        self.cache[key] = value

    def save_question(self, doc: dict) -> None:
        self.questions.append(doc)

    def close(self) -> None:
        pass


class MongoStore:
    kind = "mongodb"

    def __init__(self, uri: str, db_name: str, timeout_ms: int = 6000) -> None:
        from pymongo import MongoClient

        if db_name.lower() in PROTECTED_DBS:
            raise ValueError(f"refusing to use the database '{db_name}': DataMate needs its own "
                             "(MONGODB_DB=datamate)")
        self.client = MongoClient(uri, serverSelectionTimeoutMS=timeout_ms, appname="datamate")
        self.db = self.client[db_name]
        # cached answers expire on their own (the free tier is small)
        self.db.llm_cache.create_index("expires_at", expireAfterSeconds=0)
        self.db.questions.create_index([("created_at", -1)])

    def cache_get(self, key: str) -> dict | None:
        doc = self.db.llm_cache.find_one({"_id": key}, {"value": 1})
        return doc["value"] if doc else None

    def cache_set(self, key: str, value: dict) -> None:
        t = datetime.now(UTC)
        self.db.llm_cache.replace_one(
            {"_id": key},
            {"value": value, "created_at": t, "expires_at": t + timedelta(days=CACHE_DAYS)},
            upsert=True)

    def save_question(self, doc: dict) -> None:
        self.db.questions.replace_one({"_id": doc["_id"]},
                                      {**doc, "created_at": datetime.now(UTC)}, upsert=True)

    def close(self) -> None:
        self.client.close()
