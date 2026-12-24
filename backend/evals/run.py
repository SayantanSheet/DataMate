"""Run one question set with one pinned model.

- One model per run. When its quota is used up the run waits (or stops with --no-wait) and
  goes on where it stopped. With --fallback other models may answer; those rows are marked.
- Every finished question is written at once, so a stopped run can be resumed.
- Replies are kept on disk by exact prompt. A reused reply counts with the tokens and seconds
  it cost the first time, so the averages stay honest.
- Waiting for the rate limit is not counted as answer time; it is reported apart.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from datamate.agent import Agent
from datamate.config import ROOT, load_settings
from datamate.llm import LLM, LLMError, RateLimitError
from datamate.store import MemoryStore, cache_key

from . import questions_dev, questions_heldout
from .datasets import SHA256, frame, path_of, sha256_of
from .grade import grade

SETS = {"dev": {"superstore": questions_dev.QUESTIONS}, "heldout": questions_heldout.SETS}
RUNS = ROOT / "outputs" / "evals"           # not in git: rows hold values from the datasets
CACHE = ROOT / ".cache" / "evals"
AGENT_FILES = ("agent", "llm", "data", "sandbox")


class EvalLLM(LLM):
    """The normal client, plus a disk cache that remembers what each reply cost."""

    def __init__(self, *args: Any, folder: Path = CACHE, **kw: Any) -> None:
        super().__init__(*args, use_cache=False, **kw)
        self.folder, self._sleep = folder, self.sleep
        self.sleep = self._timed_sleep
        self.waited = self.saved_seconds = 0.0
        self.reused = 0

    def _timed_sleep(self, seconds: float) -> None:
        self.waited += seconds
        self._sleep(seconds)

    def new_question(self) -> None:
        self.waited = self.saved_seconds = 0.0
        self.reused = 0

    def ask(self, messages: list[dict], **kw: Any) -> tuple[dict, str, bool]:
        # the key holds the first model only: a fallback reply is never reused as if it were pinned
        file = self.folder / (cache_key("eval", [self.models[0], messages, kw])[5:] + ".json")
        if file.exists():
            hit = json.loads(file.read_text("utf-8"))
            self.meter.add(hit["model"], hit["prompt"], hit["completion"])
            self.saved_seconds += hit["seconds"]
            self.reused += 1
            return hit["data"], hit["model"], True
        before = {m: dict(v) for m, v in self.meter.models.items()}
        started, waited = time.monotonic(), self.waited
        data, model, _ = super().ask(messages, **kw)
        old = before.get(model, {"prompt": 0, "completion": 0})
        cost = self.meter.models.get(model, old)
        if model == self.models[0]:
            self.folder.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps({
                "data": data, "model": model, "prompt": cost["prompt"] - old["prompt"],
                "completion": cost["completion"] - old["completion"],
                "seconds": time.monotonic() - started - (self.waited - waited)},
                ensure_ascii=False), "utf-8")
        return data, model, False


def code_version() -> str:
    """Changes with any change to the agent, its prompts, the loader or the sandbox."""
    h = hashlib.sha256()
    for part in AGENT_FILES:
        for f in sorted((ROOT / "backend" / "datamate" / part).rglob("*.py")):
            h.update(f.read_bytes())
    return h.hexdigest()[:12]


def read_rows(file: Path) -> list[dict]:
    if not file.exists():
        return []
    return [json.loads(line) for line in file.read_text("utf-8").splitlines() if line.strip()]


def answer_one(agent: Agent, llm: EvalLLM, dataset: str, q: Any) -> dict:
    llm.new_question()
    started = time.monotonic()
    out = agent.ask(path_of(dataset), q.text)
    seconds = time.monotonic() - started - llm.waited + llm.saved_seconds
    return {"id": q.id, "dataset": dataset, "lang": q.lang, "skill": q.skill, "question": q.text,
            "models": sorted(out["tokens"]["models"]), "attempts": len(out["attempts"]),
            "tokens": out["tokens"]["total"], "calls": out["tokens"]["calls"],
            "seconds": round(seconds, 2), "waited": round(llm.waited, 1), "reused": llm.reused,
            "output": out}


def add_grade(row: dict, dataset: str, q: Any) -> dict:
    g = grade(q, q.reference(frame(dataset)), row["output"])
    return row | {"passed": g.passed, "type": g.type, "reason": g.reason}


def questions_of(set_name: str) -> list[tuple[str, Any]]:
    return [(d, q) for d, qs in SETS[set_name].items() for q in qs]


def run(set_name: str, label: str, model: str, *, fallback: bool = False, wait: bool = True,
        llm: EvalLLM | None = None, folder: Path = RUNS, log: Any = print) -> Path:
    todo = questions_of(set_name)
    for d in {d for d, _ in todo}:
        if not path_of(d).exists() or sha256_of(d) != SHA256[d]:
            raise SystemExit(f"{path_of(d)} is missing or is another version; see the README")
    file = folder / label / f"{set_name}.jsonl"
    if set_name == "heldout":
        others = [f for f in folder.glob("*/heldout.jsonl") if f != file and read_rows(f)]
        if others:
            raise SystemExit(f"HELD-OUT was already run ({others[0].parent.name}). It is run once.")
    version, rows = code_version(), read_rows(file)
    if any(r["version"] != version or r["pinned"] != model for r in rows):
        raise SystemExit(f"run '{label}' was made with other code or another model; use a new label")
    if llm is None:
        settings = load_settings()
        chain = (model, *(m for m in settings.models if m != model)) if fallback else (model,)
        llm = EvalLLM.from_key(settings.groq_api_key, chain, MemoryStore())
    agent, done = Agent(llm, MemoryStore()), {r["id"] for r in rows}
    file.parent.mkdir(parents=True, exist_ok=True)
    for dataset, q in todo:
        if q.id in done:
            continue
        failures = 0
        while True:
            try:
                row = answer_one(agent, llm, dataset, q)
                break
            except RateLimitError as e:
                blocked = min(llm._blocked_until.values(), default=0) - llm.clock()
                if not wait:
                    raise SystemExit(f"stopped at {q.id}: {e}. Run the same command to resume.") from None
                log(f"{q.id}: quota used up, waiting {max(blocked, 60) / 60:.0f} min")
                time.sleep(max(blocked, 60) + 2)
            except LLMError as e:      # not the agent's fault: never recorded as a wrong answer
                failures += 1
                if failures >= 3:
                    raise SystemExit(f"stopped at {q.id}: {e}. Run the same command to resume.") from None
                time.sleep(20)
        row = add_grade(row, dataset, q) | {"version": version, "pinned": model}
        with file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        log(f"{q.id} {'pass' if row['passed'] else 'FAIL'} {row['type']:<15} tries {row['attempts']} "
            f"tokens {row['tokens']:>5} {row['seconds']:>5.1f} s (+{row['waited']:.0f} s waiting)"
            f"{'' if row['models'] in ([model], []) else ' FALLBACK ' + ','.join(row['models'])}"
            f"{'' if row['passed'] else ' | ' + row['reason'][:160]}")
    return file
