"""The agent as a LangGraph graph.

    profile -> write_code -> check_code -> run_code -> check_result -> write_answer -> check_answer
                   ^             |            |             |               ^               |
                   +-------------+------------+-------------+               +--- 1 rewrite --+
                                                                                     -> remember
                        any failure, up to 3 tries                      then a plain code-made answer

The LLM is called in only two nodes (write_code, write_answer). Everything else is code.
"""

from __future__ import annotations

import hashlib
import re
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..llm import LLM
from ..sandbox import SandboxResult, profile_file, run_code
from ..sandbox.ast_check import check_code
from ..store import Store, cache_key
from . import prompts
from .calendar_order import in_calendar_order
from .carry import carry, filters_of, scope_line
from .charts import check_chart
from .indian import add_lakh
from .labels import asked_count, bad_wording, drop_currency, fix_wording, mentioned, missing_labels
from .messy import combined, notes
from .numbers import DIGITS, _collect, unsupported_numbers
from .trends import fix_trend

MAX_TRIES = 3
RETRY_TEMPERATURE = 0.3   # per failed try: at 0 a model may repeat the same mistake
MAX_HISTORY = 4       # earlier turns the LLM sees
HISTORY_ROWS = 5
PROFILE_VERSION = 3   # raise this when the profile format changes
# what the user sees while a question is answered
STAGES = {"profile": "profiling", "write_code": "writing", "check_code": "running", "run_code": "running",
          "check_result": "checking", "write_answer": "answer", "check_answer": "answer"}

LANGUAGES = {"en": "the language and script of the question", "hi": "Hindi (Devanagari script)",
             "bn": "Bengali (Bengali script)"}
SCRIPTS = {"hi": re.compile(r"[\u0904-\u0939]"), "bn": re.compile(r"[\u0985-\u09B9]")}
TEXT = {
    "period": {"en": "Period used", "hi": "अवधि", "bn": "সময়কাল"},
    "result": {"en": "Here is the result:", "hi": "यह रहा परिणाम:", "bn": "ফলাফল এখানে:"},
    "failed": {
        "en": "I could not answer this: the code failed on every try. The last code and error are shown.",
        "hi": "मैं इसका जवाब नहीं दे सका: कोड हर कोशिश में असफल रहा। आख़िरी कोड और error दिखाए गए हैं।",
        "bn": "আমি এর উত্তর দিতে পারিনি: প্রতিবারই কোড ব্যর্থ হয়েছে। শেষ কোড ও error দেখানো হয়েছে।"},
    "missing": {"en": "This file does not have the data needed for that. Its columns are: ",
                "hi": "इस फ़ाइल में इसके लिए ज़रूरी डेटा नहीं है। इसके कॉलम हैं: ",
                "bn": "এই ফাইলে এর জন্য দরকারি তথ্য নেই। এর কলামগুলো হলো: "},
    "unclear": {"en": "Please say more exactly what you want. The columns are: ",
                "hi": "कृपया थोड़ा और स्पष्ट पूछें। कॉलम हैं: ",
                "bn": "অনুগ্রহ করে আরও স্পষ্ট করে বলুন। কলামগুলো হলো: "},
}


class State(TypedDict, total=False):
    question: str
    file_name: str
    path: str
    load_options: dict
    language: str          # en | hi | bn
    profile: dict
    action: str            # code | clarify | cannot_answer
    code: str
    message: str
    assumptions: str
    keep_spellings: bool   # the question is about the spellings themselves (messy.py)
    attempts: list[dict]   # {code, status, error, model, cached}
    last_run: dict
    result: Any
    draft: str
    rewrites: int
    problem: str
    answer: str
    answer_source: str     # llm | code
    outcome: str           # answered | clarify | cannot_answer | failed | file_error
    chart: dict | None     # {type, x, y, color}, checked against the result
    chart_note: str        # why a proposed chart was dropped
    # kept between the questions of one session by the checkpointer:
    file_key: str          # the file the conversation is about
    history: list[dict]    # {question, full_question, language, code, result, outcome, answer, top}
    full_question: str     # the question with what it takes over from the conversation
    filters: list[str]     # what the code filters by, read from the code
    carried: list[str]     # those of them that code put back
    scope: str             # a line that names the filters that no longer apply
    top: int               # "top 3" of this question or the one it follows


def detect_language(text: str) -> str:
    """By script, in code. Romanised Hindi counts as 'en': the answer copies its script."""
    counts = {lang: len(rx.findall(text)) for lang, rx in SCRIPTS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else "en"


def result_problem(result: Any) -> str:
    """Why a result can't be right, or ''. Written as advice for the next try."""
    empty = ("the result is empty. Check filter values against the profile (spelling, case, dates). "
             "If nothing matches for real, return a dict with the count 0.")
    if result is None or result == [] or result == {} or result == "":
        return empty
    if isinstance(result, dict):
        if result.get("type") == "table":
            rows = result["rows"]
            if not rows:
                return empty
            numeric = [j for j in range(len(result["columns"]))
                       if any(isinstance(r[j], (int, float)) for r in rows)]
            blank = [result["columns"][j] for j in range(len(result["columns"]))
                     if all(r[j] is None for r in rows)]
            if blank and not numeric:
                return f"these result columns are completely empty: {blank}"
        elif all(v is None for v in result.values()):
            return "every value in the result is empty (NaN)"
        else:
            for k, v in result.items():
                if isinstance(v, dict) and v.get("type") == "table" and not v["rows"]:
                    return f"'{k}' is empty. " + empty
    if isinstance(result, str) and result.startswith("<"):
        return "the result is a Python object, not data; put values or a DataFrame in `result`"
    return ""


def period_line(answer: str, result: Any, question: str, language: str) -> str:
    """"Period used: ..." when the code chose the period and the answer doesn't give both dates.
    Written by code from the result, so it is always exact. '' when the user named a year."""
    if not isinstance(result, dict) or re.search(r"\b(19|20)\d\d\b", question.translate(DIGITS)):
        return ""
    if result.get("type") == "table":
        cols, rows = result["columns"], result["rows"]
        if not {"period_start", "period_end"} <= set(cols):
            return ""
        i, j = cols.index("period_start"), cols.index("period_end")
        periods = {(str(r[i]), str(r[j])) for r in rows}
        if len(periods) != 1:      # e.g. one period per row: the table shows them
            return ""
        start, end = periods.pop()
    else:
        start, end = str(result.get("period_start")), str(result.get("period_end"))
    dates = [d[:10] for d in (start, end)]
    if not all(re.fullmatch(r"\d{4}-\d\d-\d\d", d) for d in dates) or all(d in answer for d in dates):
        return ""
    return f"\n{TEXT['period'][language]}: {dates[0]} – {dates[1]}"


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def profile_key(path: Path, load_options: dict) -> str:
    return cache_key("profile", [PROFILE_VERSION, file_digest(path), path.suffix, load_options])


class Agent:
    def __init__(self, llm: LLM, store: Store, *, checkpointer: Any = None,
                 run: Callable[..., SandboxResult] = run_code,
                 describe: Callable[..., SandboxResult] = profile_file) -> None:
        self.llm, self.store, self.run, self.describe = llm, store, run, describe
        self.checkpointer = checkpointer
        self._progress: Callable[[str, int], None] | None = None
        self.graph = self._build().compile(checkpointer=checkpointer)

    def _build(self) -> StateGraph:
        g = StateGraph(State)
        for name in ("profile", "write_code", "check_code", "run_code", "check_result",
                     "write_answer", "check_answer", "no_code", "give_up", "remember"):
            g.add_node(name, self._watched(name))
        g.add_edge(START, "profile")
        g.add_conditional_edges("profile", lambda s: "stop" if s.get("outcome") else "go",
                                {"go": "write_code", "stop": END})
        g.add_conditional_edges(
            "write_code", lambda s: "code" if s["action"] == "code" else "no_code",
            {"code": "check_code", "no_code": "no_code"})
        for node, following in (("check_code", "run_code"), ("run_code", "check_result"),
                                ("check_result", "write_answer")):
            g.add_conditional_edges(node, self._after_step,
                                    {"ok": following, "retry": "write_code", "give_up": "give_up"})
        g.add_edge("write_answer", "check_answer")
        g.add_conditional_edges("check_answer", lambda s: "done" if s.get("answer") else "rewrite",
                                {"done": "remember", "rewrite": "write_answer"})
        g.add_edge("no_code", "remember")
        g.add_edge("give_up", "remember")
        g.add_edge("remember", END)
        return g

    def _watched(self, name: str) -> Callable[[State], State]:
        node, stage = getattr(self, f"_{name}"), STAGES.get(name)

        def step(s: State) -> State:
            if stage and self._progress:
                tries = len(s.get("attempts") or []) if name != "profile" else 0
                self._progress(stage, max(1, tries + (name == "write_code")))
            return node(s)
        return step

    def describe_file(self, path: str | Path, load_options: dict) -> SandboxResult:
        """The profile of a file, from the cache if the same bytes were profiled before."""
        path = Path(path)
        key = profile_key(path, load_options)
        if hit := self.store.cache_get(key):
            return SandboxResult("ok", result=hit)
        res = self.describe(path, load_options=load_options)
        if res.ok:
            self.store.cache_set(key, res.result)
        return res

    # -- nodes -------------------------------------------------------------------------

    def _profile(self, s: State) -> State:
        path, history = Path(s["path"]), s.get("history") or []
        # everything of this question starts empty: a session's state still holds the last one
        out: State = {"attempts": [], "rewrites": 0, "outcome": "", "answer": "", "answer_source": "",
                      "draft": "", "problem": "", "action": "", "code": "", "message": "", "keep_spellings": False,
                      "assumptions": "", "result": None, "chart": None, "chart_note": "",
                      "full_question": s["question"], "filters": [], "carried": [], "scope": "", "top": 0}
        digest = file_digest(path) if path.is_file() else ""
        self.llm.file = digest            # cached replies are deleted with the file
        out["file_key"] = cache_key("file", [digest, s["load_options"]])
        if s.get("file_key") != out["file_key"]:
            history = []                  # another file or sheet: a new conversation
        out["history"] = history
        out["language"] = detect_language(s["question"])
        if history and not re.search(r"[^\W\d_]", s["question"]):     # "2016?" has no language
            out["language"] = history[-1]["language"]
        res = self.describe_file(path, s["load_options"]) if digest else \
            self.describe(path, load_options=s["load_options"])
        if not res.ok:
            return {**out, "outcome": "file_error", "answer_source": "code",
                    "answer": f"I can't use this file: {res.error}"}
        return {**out, "profile": res.result}

    def _write_code(self, s: State) -> State:
        data, model, cached = self.llm.ask(
            prompts.code_messages(s["question"], s["profile"], s["attempts"], s["history"]),
            temperature=RETRY_TEMPERATURE * len(s["attempts"]))
        action = data.get("action")
        code = data.get("code") if isinstance(data.get("code"), str) else ""
        if action not in ("clarify", "cannot_answer"):
            action = "code"
        out: State = {"action": action, "code": code.strip(),
                      "message": str(data.get("message") or ""),
                      "keep_spellings": data.get("keep_spellings") is True,
                      "assumptions": str(data.get("assumptions") or "")[:500],
                      "full_question": self._full_question(data.get("full_question"), s)}
        if action == "code":
            attempt = {"code": out["code"], "status": "written", "error": "", "model": model,
                       "cached": cached}
            out["attempts"] = [*s["attempts"], attempt]
        return out

    def _check_code(self, s: State) -> State:
        problems = check_code(s["code"]) if s["code"] else ["the reply had no code"]
        before = next((h for h in reversed(s["history"]) if h["code"]), None)
        if problems:
            return self._mark(s, "blocked", "; ".join(problems[:5]))
        if not before:
            used = filters_of(s["code"], s["full_question"], s["profile"])
            return {**self._mark(s, "checked", ""), "filters": [f.label for f in used]}
        return self._keep_filters(s, before)

    def _keep_filters(self, s: State, before: dict) -> State:
        """A follow-up keeps the filters of the question before it (carry.py)."""
        c = carry(s["code"], s["question"], s["full_question"], s["profile"], before)
        earlier = [a["status"] for a in s["attempts"][:-1]]
        if c.problems and "filters" not in earlier and len(s["attempts"]) < MAX_TRIES:
            return self._mark(s, "filters", " ".join(c.problems))        # the model gets one chance
        restored, lost = c.restored, c.lost
        if restored and s["carried"] and "bad_result" in earlier:
            restored, lost = [], [*lost, *restored]         # with it nothing is left: leave it out and say so
        code = c.code if restored else s["code"]
        if restored and check_code(code):
            code, restored, lost = s["code"], [], [*lost, *restored]
        full, add = s["full_question"], [f.label for f in restored
                                         if not all(mentioned(v, s["full_question"]) for v in f.values_shown)]
        if c.top and asked_count(full) != c.top:
            add.append(f"top {c.top}")
        if add:
            full = f"{full} ({'; '.join(add)})"
        attempts = [*s["attempts"][:-1], {**s["attempts"][-1], "code": code}]
        kept = [f for f in c.filters if f not in c.restored or f in restored]
        return {**self._mark({**s, "attempts": attempts}, "checked", ""), "code": code, "full_question": full,
                "filters": [f.label for f in kept], "carried": [f.label for f in restored], "top": c.top,
                "scope": scope_line(c.removed, lost, c.new_topic, s["language"])}

    def _run_code(self, s: State) -> State:
        code = combined(s["code"], s["profile"], s["keep_spellings"])
        res = self.run(s["path"], code, load_options=s["load_options"])
        ran = {**s, "attempts": [*s["attempts"][:-1], {**s["attempts"][-1], "code": code}]}
        return {**self._mark(ran, res.status, res.error), "result": in_calendar_order(res.result)}

    def _check_result(self, s: State) -> State:
        problem = result_problem(s["result"])
        return self._mark(s, "bad_result" if problem else "ok", problem)

    def _write_answer(self, s: State) -> State:
        data, _, _ = self.llm.ask(
            prompts.answer_messages(s["question"], s["assumptions"], s["result"],
                                    LANGUAGES[s["language"]], s.get("draft", ""),
                                    s.get("problem", ""), s["full_question"], self._asked(s)),
            max_tokens=1500, effort="low")
        chart, note = check_chart(data.get("chart"), s["result"])
        names: set[str] = {c["name"] for c in s["profile"]["columns"]}
        _collect([s["result"], s["profile"]["sample"]], set(), names)
        text = drop_currency(str(data.get("answer") or "").strip(), " ".join([self._asked(s), *names]))
        return {"draft": fix_wording(text, s["full_question"], s["result"]),
                "chart": chart, "chart_note": note}

    def _check_answer(self, s: State) -> State:
        view = prompts.result_view(s["result"], self._asked(s))
        problem = self._text_problem(s["draft"], s, view)
        if not problem and (missing := missing_labels(s["draft"], view, s["full_question"])):
            problem = ("These names from the result are missing: " + "; ".join(missing)
                       + ". They answer the question: write them exactly like this.")
        if not problem and (clause := bad_wording(s["draft"])):
            problem = (f'"{clause}" calls a negative change growth. Say that it went down, '
                       "without a minus sign.")
        if not problem:
            period = period_line(s["draft"], s["result"], s["full_question"], s["language"])
            text = fix_trend(s["draft"], s["full_question"], s["result"], s["chart"], s["language"]) \
                or TEXT["result"][s["language"]]
            return {"answer": add_lakh(text, s["result"], s["language"]) + period + s["scope"],
                    "answer_source": "llm", "outcome": "answered", "problem": ""}
        if s["rewrites"] < 1:
            return {"rewrites": s["rewrites"] + 1, "problem": problem}
        return {"answer": TEXT["result"][s["language"]] + s["scope"], "answer_source": "code",
                "outcome": "answered", "problem": problem}

    def _no_code(self, s: State) -> State:
        """clarify / cannot_answer: the message is checked too, since no code has run."""
        columns = [c["name"] for c in s["profile"]["columns"]]
        text, source = s["message"].strip(), "llm"
        if self._text_problem(text, s, columns):
            kind = "missing" if s["action"] == "cannot_answer" else "unclear"
            text, source = TEXT[kind][s["language"]] + ", ".join(columns), "code"
        return {"answer": text, "answer_source": source, "outcome": s["action"]}

    def _give_up(self, s: State) -> State:
        return {"answer": TEXT["failed"][s["language"]], "answer_source": "code",
                "outcome": "failed", "result": None}

    def _remember(self, s: State) -> State:
        """Add this turn to the conversation. The checkpointer saves it with the session."""
        view = prompts.result_view(s["result"])
        for t in [view, *(view.values() if isinstance(view, dict) else [])]:
            if isinstance(t, dict) and t.get("type") == "table":
                t["rows"] = t["rows"][:HISTORY_ROWS]
        turn = {"question": s["question"], "full_question": s["full_question"], "language": s["language"],
                "code": s["code"] if s["outcome"] == "answered" else "", "result": view,
                "outcome": s["outcome"], "answer": s["answer"], "top": s["top"]}
        return {"history": [*s["history"], turn][-MAX_HISTORY:]}

    # -- helpers -----------------------------------------------------------------------

    @staticmethod
    def _mark(s: State, status: str, error: str) -> State:
        last = {**s["attempts"][-1], "status": status, "error": error}
        return {"attempts": [*s["attempts"][:-1], last]}

    @staticmethod
    def _after_step(s: State) -> str:
        status = s["attempts"][-1]["status"]
        if status in ("checked", "ok"):
            return "ok"
        if status in ("load_error", "crashed"):   # new code can't fix these
            return "give_up"
        return "retry" if len(s["attempts"]) < MAX_TRIES else "give_up"

    @staticmethod
    def _text_problem(text: str, s: State, evidence: Any) -> str:
        if not text:
            return "The answer was empty."
        # numbers the user typed earlier in the session count as given ("and in the West?")
        typed = " ".join([*(h["question"] for h in s["history"]), s["question"], *s["carried"]])
        if bad := unsupported_numbers(text, evidence, typed):
            return (f"These numbers are not in the result: {', '.join(bad)}. Use only numbers from "
                    "the result, and do not calculate new ones.")
        if s["language"] != "en" and not SCRIPTS[s["language"]].search(text):
            return f"The answer must be in {LANGUAGES[s['language']]}."
        return ""

    @staticmethod
    def _full_question(text: Any, s: State) -> str:
        """The LLM's version of a follow-up, unless it brings in numbers nobody has mentioned."""
        text = " ".join(text.split()) if isinstance(text, str) else ""
        if not s["history"] or not text or len(text) > 400:
            return s["question"]
        known = [[h["result"], h["full_question"]] for h in s["history"]]
        typed = " ".join([*(h["question"] for h in s["history"]), s["question"]])
        return s["question"] if unsupported_numbers(text, known, typed) else text

    @staticmethod
    def _asked(s: State) -> str:
        """What the user typed: this question and, for a follow-up, the one before."""
        follow_up = s["history"] and s["full_question"] != s["question"]
        return (s["history"][-1]["question"] + " " if follow_up else "") + s["question"]

    # -- entry point -------------------------------------------------------------------

    def ask(self, path: str | Path, question: str, load_options: dict | None = None,
            session: str | None = None, progress: Callable[[str, int], None] | None = None) -> dict:
        """Answer one question. Returns a plain dict (also saved in the store).
        Questions with the same `session` form a conversation (needs a checkpointer).
        `progress(stage, try)` is called before each step. One question at a time per Agent."""
        if session and not self.checkpointer:
            raise ValueError("a session needs a checkpointer")
        started, qid = time.monotonic(), uuid.uuid4().hex
        before = self.llm.meter
        self.llm.meter = type(before)()     # tokens are counted per question
        state: State = {"question": question.strip(), "path": str(path),
                        "file_name": Path(path).name, "load_options": load_options or {}}
        config = {"configurable": {"thread_id": f"chat-{session}" if session else qid}, "recursion_limit": 40}
        extra = {"durability": "exit"} if self.checkpointer else {}   # one write, at the end
        self._progress = progress
        try:
            final = self.graph.invoke(state, config, **extra)
        finally:
            self._progress = None
        out = {
            "_id": qid, "session": session, "file": final["file_name"], "question": final["question"],
            "full_question": final["full_question"], "filters": final["filters"], "carried": final["carried"],
            "language": final["language"], "outcome": final["outcome"],
            "answer": final["answer"], "answer_source": final["answer_source"],
            "rejected_answer": final.get("draft", "") if final.get("problem") else "",
            "number_check": final.get("problem", ""), "rewrites": final["rewrites"],
            "data_notes": notes(final["code"], final["profile"], final["keep_spellings"], final["full_question"],
                                final["result"], final["language"]) if final["outcome"] == "answered" else [],
            "assumptions": final.get("assumptions", ""), "result": final.get("result"),
            "chart": final["chart"] if final["answer_source"] == "llm" else None,
            "chart_note": final["chart_note"],
            "attempts": final["attempts"], "tokens": self.llm.meter.to_dict(),
            "seconds": round(time.monotonic() - started, 2),
        }
        self.store.save_question(out)
        return out

    def history(self, session: str) -> list[dict]:
        """The last turns of a saved conversation."""
        state = self.graph.get_state({"configurable": {"thread_id": f"chat-{session}"}})
        return state.values.get("history") or []
