"""MongoDB Atlas database `datamate`: answered questions and the LLM/profile cache.

If MongoDB can't be reached, MemoryStore keeps the CLI working (nothing is remembered
between runs) and the CLI says so. The URI is a secret: `redact` hides it in messages.
"""

from __future__ import annotations

import copy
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
    def cache_set(self, key: str, value: dict, file: str = "") -> None: ...
    def cache_delete(self, key: str) -> None: ...
    def cache_delete_file(self, file: str) -> None: ...
    def save_question(self, doc: dict) -> None: ...
    def questions_of(self, threads: list[str]) -> list[dict]: ...
    def save_session(self, doc: dict) -> None: ...
    def get_session(self, sid: str) -> dict | None: ...
    def list_sessions(self) -> list[dict]: ...
    def delete_session(self, sid: str, threads: list[str]) -> None: ...
    def close(self) -> None: ...


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self.cache: dict[str, dict] = {}
        self.cache_files: dict[str, str] = {}
        self.questions: list[dict] = []
        self.sessions: dict[str, dict] = {}

    def cache_get(self, key: str) -> dict | None:
        return self.cache.get(key)

    def cache_set(self, key: str, value: dict, file: str = "") -> None:
        self.cache[key], self.cache_files[key] = value, file

    def save_question(self, doc: dict) -> None:
        self.questions.append(doc)

    def cache_delete(self, key: str) -> None:
        self.cache.pop(key, None)

    def cache_delete_file(self, file: str) -> None:
        for key in [k for k, f in self.cache_files.items() if file and f == file]:
            self.cache.pop(key, None)
            del self.cache_files[key]

    def questions_of(self, threads: list[str]) -> list[dict]:
        return [q for q in self.questions if q["session"] in threads]

    def save_session(self, doc: dict) -> None:
        self.sessions[doc["_id"]] = copy.deepcopy(doc)

    def get_session(self, sid: str) -> dict | None:
        return copy.deepcopy(self.sessions.get(sid))

    def list_sessions(self) -> list[dict]:
        return sorted(copy.deepcopy(list(self.sessions.values())), key=lambda s: s["updated_at"], reverse=True)

    def delete_session(self, sid: str, threads: list[str]) -> None:
        self.questions = [q for q in self.questions if q["session"] not in threads]
        self.sessions.pop(sid, None)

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
        self.db.llm_cache.create_index("file")
        self.db.questions.create_index([("created_at", -1)])
        self.db.questions.create_index([("session", 1), ("created_at", 1)])
        self.db.sessions.create_index([("updated_at", -1)])

    def cache_get(self, key: str) -> dict | None:
        doc = self.db.llm_cache.find_one({"_id": key}, {"value": 1})
        return doc["value"] if doc else None

    def cache_set(self, key: str, value: dict, file: str = "") -> None:
        """`file` is the hash of the file the value was made from, so that it can go with the file."""
        t = datetime.now(UTC)
        self.db.llm_cache.replace_one(
            {"_id": key},
            {"value": value, "file": file, "created_at": t, "expires_at": t + timedelta(days=CACHE_DAYS)},
            upsert=True)

    def save_question(self, doc: dict) -> None:
        self.db.questions.replace_one({"_id": doc["_id"]},
                                      {**doc, "created_at": datetime.now(UTC)}, upsert=True)

    def cache_delete(self, key: str) -> None:
        self.db.llm_cache.delete_one({"_id": key})

    def cache_delete_file(self, file: str) -> None:
        if file:
            self.db.llm_cache.delete_many({"file": file})

    # -- web sessions: one document per chat; its questions are found by thread name

    def questions_of(self, threads: list[str]) -> list[dict]:
        return list(self.db.questions.find({"session": {"$in": threads}}).sort("created_at", 1))

    def save_session(self, doc: dict) -> None:
        self.db.sessions.replace_one({"_id": doc["_id"]}, doc, upsert=True)

    def get_session(self, sid: str) -> dict | None:
        return self.db.sessions.find_one({"_id": sid})

    def list_sessions(self) -> list[dict]:
        return list(self.db.sessions.find().sort("updated_at", -1).limit(200))

    def delete_session(self, sid: str, threads: list[str]) -> None:
        self.db.questions.delete_many({"session": {"$in": threads}})
        self.db.sessions.delete_one({"_id": sid})

    def close(self) -> None:
        self.client.close()
