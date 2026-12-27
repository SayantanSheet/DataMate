"""FastAPI app: upload, sessions, questions with live progress (SSE).

Local use only: bound to 127.0.0.1, no login. Other web pages open in the same browser must not
be able to use it, so the Host and Origin headers are checked and CORS allows only our frontend.
"""

from __future__ import annotations

import json
import logging
import queue
import shutil
import threading
import uuid
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..agent import Agent
from ..agent.graph import file_digest, profile_key
from ..config import ROOT
from ..llm import AuthError, LLMError, RateLimitError
from ..sandbox import SandboxUnavailable, export_csv, list_sheets
from . import view
from .files import MAX_UPLOAD, UploadError, display_name, save_upload, stored_path

log = logging.getLogger(__name__)
UPLOADS = ROOT / "data" / "uploads"
SAMPLE = ROOT / "samples" / "cafe_sales.csv"
LOCAL = ("http://127.0.0.1:3210", "http://localhost:3210")
HEARTBEAT = 15.0


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Source(BaseModel):
    sheet: str | None = Field(None, max_length=200)
    date_order: dict[str, Literal["day_first", "month_first"]] = Field(default_factory=dict, max_length=50)


def friendly(e: Exception) -> dict:
    """An error as one clear sentence, and its kind for the page. Raw messages stay in the log."""
    if isinstance(e, RateLimitError):
        if e.retry_after is None:
            return {"type": "error", "kind": "limit", "message": "The Groq limit is reached. Try again later."}
        minutes = max(1, round(e.retry_after / 60 + 0.49))
        when = f"{minutes} minute{'s' * (minutes > 1)}" if minutes < 90 else f"{round(minutes / 60)} hours"
        return {"type": "error", "kind": "limit", "retry_after": round(e.retry_after),
                "message": f"The daily Groq limit is reached. Try again in about {when}."}
    if isinstance(e, AuthError):
        return {"type": "error", "kind": "key", "message": "Groq did not accept the API key. Check GROQ_API_KEY in .env."}
    if isinstance(e, LLMError):
        return {"type": "error", "kind": "model", "message": "The language model did not give a usable reply. Please try again."}
    if isinstance(e, SandboxUnavailable):
        return {"type": "error", "kind": "sandbox", "message": "The sandbox (bubblewrap) can't start, so no code is run. "
                                            "Run: python -m datamate doctor"}
    if isinstance(e, PyMongoError):
        return {"type": "error", "kind": "database", "message": "The database can't be reached. Check your connection and try again."}
    return {"type": "error", "kind": "server", "message": "Something went wrong. Details are in the terminal."}


class Chats:
    """Sessions, their files and the one question that may be running."""

    def __init__(self, agent: Agent, uploads: Path) -> None:
        self.agent, self.store, self.uploads = agent, agent.store, uploads
        self.lock, self.exporting = threading.Lock(), threading.Lock()
        self.running: dict | None = None               # {"session", "question"}
        self.emit: Callable[[dict], None] | None = None
        self._announce_waits()

    def _announce_waits(self) -> None:
        """Waiting for Groq's per-minute limit is shown, not hidden."""
        sleep = getattr(self.agent.llm, "sleep", None)
        if not sleep:
            return

        def announced(seconds: float) -> None:
            if self.emit and seconds > 3:
                self.emit({"type": "wait", "seconds": round(seconds)})
            sleep(seconds)
        self.agent.llm.sleep = announced

    # -- sessions

    @staticmethod
    def threads(s: dict) -> list[str]:
        """Each topic has its own memory thread, so a new topic knows nothing of the old filters."""
        return [f"{s['_id']}-{i}" for i in range(len(s["topics"]))]

    def get(self, sid: str, change: bool = False) -> dict:
        s = self.store.get_session(sid) if len(sid) == 32 and sid.isalnum() else None
        if not s:
            raise HTTPException(404, "This chat does not exist any more.")
        if change and self.running and self.running["session"] == sid:
            raise HTTPException(409, "A question is still being answered in this chat.")
        return s

    def save(self, s: dict) -> dict:
        s["updated_at"] = datetime.now(UTC).isoformat()
        self.store.save_session(s)
        return s

    @staticmethod
    def options(topic: dict) -> dict:
        return {"encoding": None, "sheet": topic["sheet"], "date_order": topic["date_order"]}

    def path(self, s: dict) -> Path:
        path = stored_path(self.uploads, s["file"]["stored"])
        if not path.is_file():
            raise HTTPException(410, "The uploaded file is gone. Please upload it again in a new chat.")
        return path

    def describe(self, path: Path, topic: dict) -> dict:
        res = self.agent.describe_file(path, self.options(topic))
        if not res.ok:
            log.warning("profile: %s %s", res.status, res.error)
            why = {"timeout": "it takes too long to read", "memory": "it needs too much memory",
                   "crashed": "it can't be processed", "output_limit": "it has too many columns"}
            raise UploadError(f"This file can't be used: {why.get(res.status, res.error)}.", 422)
        return view.profile(res.result)

    def create(self, path: Path, name: str) -> dict:
        try:
            res = list_sheets(path)
            if not res.ok:
                log.warning("sheets: %s %s", res.status, res.error)
                raise UploadError("This file can't be read as a spreadsheet.", 422)
            sheets = res.result
            topic = {"sheet": sheets[0] if len(sheets) == 1 else None, "date_order": {}}
            choose = len(sheets) > 1
            s = {"_id": uuid.uuid4().hex, "title": name, "created_at": datetime.now(UTC).isoformat(),
                 "file": {"name": name, "stored": path.name, "size": path.stat().st_size, "sheets": sheets},
                 "topics": [topic], "profile": None if choose else self.describe(path, topic)}
            return self.save(s)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def copy_file(self, source: Path) -> Path:
        """Every chat owns its file, so deleting one chat never breaks another."""
        self.uploads.mkdir(parents=True, exist_ok=True)
        path = self.uploads / f"{uuid.uuid4().hex}{source.suffix}"
        shutil.copyfile(source, path)
        path.chmod(0o600)
        return path

    def again(self, s: dict) -> dict:
        """A fresh chat with the same file, sheet and date order."""
        path = self.copy_file(self.path(s))
        new = {"_id": uuid.uuid4().hex, "title": s["file"]["name"], "created_at": datetime.now(UTC).isoformat(),
               "file": {**s["file"], "stored": path.name}, "topics": [s["topics"][-1]], "profile": s["profile"]}
        try:
            return self.save(new)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def asked(self, s: dict) -> list[dict]:
        return self.store.questions_of(self.threads(s))

    def new_topic(self, s: dict, topic: dict | None = None) -> dict:
        """A fresh thread; an unused one is reused."""
        topic = topic or s["topics"][-1]
        if self.store.questions_of([self.threads(s)[-1]]):
            s["topics"].append(topic)
        else:
            s["topics"][-1] = topic
        return s

    def set_source(self, s: dict, source: Source) -> dict:
        sheets = s["file"]["sheets"]
        sheet = source.sheet if source.sheet is not None else s["topics"][-1]["sheet"]
        if sheets and sheet not in sheets:
            raise HTTPException(422, "This file has no sheet with that name.")
        topic = {"sheet": sheet if sheets else None, "date_order": dict(source.date_order)}
        s["profile"] = self.describe(self.path(s), topic)
        return self.save(self.new_topic(s, topic))

    def delete(self, s: dict) -> None:
        """Everything of a chat: memory threads, cached profile and replies, file, questions, then the chat itself."""
        for thread in self.threads(s):
            self.agent.checkpointer.delete_thread(f"chat-{thread}")
        path = stored_path(self.uploads, s["file"]["stored"])
        if path.is_file():
            for topic in s["topics"]:
                self.store.cache_delete(profile_key(path, self.options(topic)))
            if not self._shared(s, path):
                self.store.cache_delete_file(file_digest(path))
            path.unlink()
        self.store.delete_session(s["_id"], self.threads(s))

    def _shared(self, s: dict, path: Path) -> bool:
        """Does another chat have the same file? Then its cached replies stay until that one is deleted."""
        digest, size = file_digest(path), path.stat().st_size
        others = [stored_path(self.uploads, o["file"]["stored"]) for o in self.store.list_sessions() if o["_id"] != s["_id"]]
        return any(o.is_file() and o.stat().st_size == size and file_digest(o) == digest for o in others)

    def full_csv(self, s: dict, qid: str, at: int) -> bytes:
        """A whole result table. The program that gave the answer runs once more in the sandbox and writes
        CSV; nothing is stored and nothing goes to the model."""
        q = next((q for q in self.asked(s) if q["_id"] == qid), None)
        found = view.tables(q["result"], q["language"]) if q else []
        ran = [a["code"] for a in q["attempts"] if a["status"] == "ok"] if q else []
        if not ran or not 0 <= at < len(found):
            raise HTTPException(404, "This table does not exist any more.")
        topic = s["topics"][view.topic_of(q)]
        with self.exporting:
            res = export_csv(self.path(s), ran[-1], found[at]["path"], load_options=self.options(topic))
        if res.ok:
            return res.result
        log.warning("csv: %s %s", res.status, res.error)
        if res.status == "output_limit":
            raise HTTPException(413, "The full table is larger than 20 MB, so it can't be downloaded. "
                                     "Ask for fewer columns or add a filter.")
        raise HTTPException(422, "The full table could not be made: it "
                            + {"timeout": "took too long.", "memory": "needs too much memory."}.get(res.status, "failed."))

    # -- views

    def summary(self, s: dict) -> dict:
        return {"id": s["_id"], "title": s["title"], "file": s["file"]["name"], "updated_at": s["updated_at"],
                "asked": s["title"] != s["file"]["name"]}

    def full(self, s: dict) -> dict:
        busy = self.running
        return self.summary(s) | {
            "size": s["file"]["size"], "sheets": s["file"]["sheets"], "sheet": s["topics"][-1]["sheet"],
            "topic": len(s["topics"]) - 1, "topic_sheets": [t["sheet"] for t in s["topics"]],
            "profile": s["profile"], "turns": [view.turn(q) for q in self.asked(s)],
            "running": busy["question"] if busy and busy["session"] == s["_id"] else None}

    # -- questions

    def start(self, s: dict, question: str) -> queue.Queue:
        if s["profile"] is None:
            raise HTTPException(409, "Choose a sheet first.")
        path = self.path(s)
        with self.lock:
            if self.running:
                raise HTTPException(409, "Another question is still being answered. Please wait for it.")
            self.running = {"session": s["_id"], "question": question}
        events: queue.Queue = queue.Queue()
        self.emit = events.put
        threading.Thread(target=self._answer, args=(s, path, question, events), daemon=True).start()
        return events

    def _answer(self, s: dict, path: Path, question: str, events: queue.Queue) -> None:
        """Runs to the end even if the browser goes away; the answer is then in the history."""
        try:
            thread = self.threads(s)[-1]
            earlier = [q for q in self.store.questions_of([thread]) if q["outcome"] != "file_error"]
            if earlier and not self.agent.history(thread):          # MongoDB deletes memory after 30 days
                self.save(self.new_topic(s))
                thread = self.threads(s)[-1]
                events.put({"type": "note", "message": "This chat is older than 30 days, so its context is gone. "
                                                       "The question starts a new topic."})
            out = self.agent.ask(path, question, self.options(s["topics"][-1]), session=thread,
                                 progress=lambda stage, n: events.put({"type": "stage", "stage": stage, "try": n}))
            if s["title"] == s["file"]["name"]:
                s["title"] = question if len(question) <= 80 else question[:79] + "…"
            self.save(s)
            last = {"type": "answer", "turn": view.turn(out), "title": s["title"]}
        except Exception as e:
            if not isinstance(e, LLMError):
                log.error("question failed: %s", type(e).__name__, exc_info=not isinstance(e, PyMongoError))
            last = friendly(e)
        self.emit = None
        self.running = None
        events.put(last)


def sse(events: queue.Queue) -> Iterator[str]:
    while True:
        try:
            event = events.get(timeout=HEARTBEAT)
        except queue.Empty:
            yield ": still working\n\n"
            continue
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        if event["type"] in ("answer", "error"):
            return


def chats_of(request: Request) -> Chats:
    return request.app.state.chats


Use = Annotated[Chats, Depends(chats_of)]


def create_app(open_agent: Callable[[], Agent], uploads: Path = UPLOADS, origins: Sequence[str] = LOCAL,
               hosts: Sequence[str] = ("127.0.0.1", "localhost")) -> FastAPI:

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        for left in uploads.glob("*.part"):         # an upload cut off by a shutdown
            left.unlink(missing_ok=True)
        app.state.chats = chats = Chats(open_agent(), uploads)
        yield
        if chats.store.kind == "memory":            # without a database nobody can find these files again
            for s in chats.store.list_sessions():
                stored_path(uploads, s["file"]["stored"]).unlink(missing_ok=True)
        chats.store.close()

    app = FastAPI(title="DataMate", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def only_our_page(request: Request, call_next: Any) -> Any:
        """A form on another website can send a POST without asking CORS first."""
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin is not None and origin not in origins:
            return JSONResponse({"detail": "This page may not use DataMate."}, 403)
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))
    app.add_middleware(CORSMiddleware, allow_origins=list(origins), allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type"])

    @app.exception_handler(UploadError)
    async def refused(_: Request, e: UploadError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        long = any(x["type"] == "string_too_long" and x["loc"][-1] == "question" for x in e.errors())
        return JSONResponse({"detail": "The question is too long (1,000 characters at most)." if long
                             else "The request is not valid."}, 422)

    async def unavailable(_: Request, e: Exception) -> JSONResponse:
        log.error("%s", type(e).__name__)
        return JSONResponse({"detail": friendly(e)["message"]}, 503)
    app.add_exception_handler(PyMongoError, unavailable)
    app.add_exception_handler(SandboxUnavailable, unavailable)

    @app.get("/api/health")
    def health(chats: Use) -> dict:
        return {"ok": True, "storage": chats.store.kind}

    @app.post("/api/uploads", status_code=201)
    async def upload(request: Request, chats: Use, name: str) -> dict:
        """The raw file is the body, so it is counted while it arrives and never buffered elsewhere."""
        from starlette.concurrency import run_in_threadpool
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_UPLOAD:
            raise UploadError("The file is larger than 50 MB.", 413)
        shown = display_name(name)
        path = await save_upload(request.stream(), shown, chats.uploads)
        return chats.full(await run_in_threadpool(chats.create, path, shown))

    @app.post("/api/sample", status_code=201)
    def sample(chats: Use) -> dict:
        """A chat with the fictional café data that comes with DataMate."""
        return chats.full(chats.create(chats.copy_file(SAMPLE), SAMPLE.name))

    @app.post("/api/sessions/{sid}/again", status_code=201)
    def again(sid: str, chats: Use) -> dict:
        return chats.full(chats.again(chats.get(sid)))

    @app.get("/api/sessions")
    def sessions(chats: Use) -> list[dict]:
        return [chats.summary(s) for s in chats.store.list_sessions()]

    @app.get("/api/sessions/{sid}")
    def session(sid: str, chats: Use) -> dict:
        return chats.full(chats.get(sid))

    @app.delete("/api/sessions/{sid}", status_code=204)
    def delete(sid: str, chats: Use) -> None:
        chats.delete(chats.get(sid, change=True))

    @app.post("/api/sessions/{sid}/source")
    def source(sid: str, body: Source, chats: Use) -> dict:
        """Choose the sheet, or settle day-first / month-first dates. Starts a new topic."""
        return chats.full(chats.set_source(chats.get(sid, change=True), body))

    @app.post("/api/sessions/{sid}/topic")
    def topic(sid: str, chats: Use) -> dict:
        return chats.full(chats.save(chats.new_topic(chats.get(sid, change=True))))

    @app.get("/api/sessions/{sid}/questions/{qid}/csv")
    def full_csv(sid: str, qid: str, chats: Use, table: int = 0) -> Response:
        return Response(chats.full_csv(chats.get(sid), qid, table), media_type="text/csv; charset=utf-8",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                 "Content-Disposition": 'attachment; filename="result.csv"'})

    @app.post("/api/sessions/{sid}/ask")
    def ask(sid: str, body: Question, chats: Use) -> StreamingResponse:
        question = body.question.strip()
        if not question:
            raise HTTPException(422, "Please type a question.")
        events = chats.start(chats.get(sid), question)
        return StreamingResponse(sse(events), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return app
