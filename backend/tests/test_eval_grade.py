"""The grader and the runner, without a real model."""

import json

import pytest

from evals import run as runner
from evals.grade import grade, mentions
from evals.report import summary
from evals.run import EvalLLM
from evals.spec import AnyOf, AskBack, Conversation, Items, Number, Pairs, Question, Refuse, Winner
from datamate.llm import RateLimitError
from datamate.store import MemoryStore

REGIONS = ("Central", "East", "South", "West")


def table(columns, *rows):
    return {"type": "table", "columns": columns, "rows": [list(r) for r in rows], "total_rows": len(rows)}


def check(checks, answer, result, lang="en", skill="filter", **kw):
    out = {"outcome": "answered", "answer": answer, "result": result, "answer_source": "llm",
           "number_check": "", "attempts": [], **kw}
    return grade(Question("X", lang, skill, "?", None), checks, out)


@pytest.mark.parametrize("want,answer,ok", [
    (Number(434.6267), "It was 434.63.", True), (Number(434.6267), "It was 435.", True),
    (Number(434.6267), "It was 434.", False), (Number(434.6267), "It was 400.", False),
    (Number(2297200.86), "It was 2.3 million.", True), (Number(2297200.86), "It was 2 million.", False),
    (Number(2297200.86), "कुल 22.97 लाख", True),
    (Number(5009), "5,009 orders", True), (Number(5009), "5,010 orders", False),
    (Number(-0.2247, percent=True), "It fell 0.22%.", True), (Number(-0.2247, percent=True), "It was -0.22%", True),
    (Number(-0.2247, percent=True), "It grew 0.22%.", False),
    (Number(5.5), "It was -5.5.", False), (Number(0.8712), "It is 0.87.", True), (Number(0.8712), "It is 87%.", False),
])
def test_numbers(want, answer, ok):
    assert check([want], answer, want.value).passed == ok


def test_winner_must_come_first():
    w = [Winner("West", 33.4, REGIONS)]
    t = table(["Region", "g"], ("West", 33.4), ("South", 31.3))
    assert check(w, "West grew most, then South.", t).passed
    assert check(w, "South grew most, then West.", t).type == "answer text"      # the result was right
    assert check(w, "South grew most.", table(["Region", "g"], ("South", 31.3))).type == "wrong filter"
    assert "nowhere" in check(w, "West.", table(["Region", "g"], ("West", 12.0))).reason
    november = [Winner(("November", "नवंबर", "2017-11"), None, (("May",), ("November", "नवंबर", "2017-11")))]
    for text in ("November 2017", "नवंबर में", "in 2017-11"):
        assert check(november, text, None).passed, text


def test_items_as_a_set_or_in_order():
    t = table(["Region", "v"], ("West", 3.0), ("East", 2.0))
    as_set = [Items(("East", "West"), REGIONS, values=(2.0, 3.0))]
    ordered = [Items(("West", "East"), REGIONS, ordered=True)]
    assert check(as_set, "West and East.", t).passed and check(as_set, "East and West.", t).passed
    assert check(as_set, "West leads.", t).passed                # the table shows the rest
    assert "not expected" in check(as_set, "West, East, South.", t).reason
    assert "missing" in check(as_set, "West.", table(["Region", "v"], ("West", 3.0))).reason
    assert "wrong value for East" in check(as_set, "West and East.",
                                           table(["Region", "v"], ("West", 3.0), ("East", 9.0))).reason
    assert check(ordered, "West, East.", t).passed
    assert "wrong order" in check(ordered, "East, West.", t).reason


def test_pairs():
    p = [Pairs((("East", "Phones"), ("West", "Chairs")), ("Phones", "Chairs", "Paper"))]
    right = table(["Region", "s"], ("East", "Phones"), ("West", "Chairs"))
    assert check(p, "East: Phones; West: Chairs.", right).passed
    assert check(p, "Phones lead in East and Chairs in West.", right).passed
    wrong = table(["Region", "s"], ("East", "Chairs"), ("West", "Phones"))
    assert not check(p, "East: Chairs; West: Phones.", wrong).passed


def test_longer_names_win():
    assert mentions("West Virginia, then New York City", ("Virginia", "West Virginia", "New York City", "New York")
                    ) == ["West Virginia", "New York City"]


def test_failure_types():
    n = [Number(5)]
    assert check([Refuse()], "No such column.", None, outcome="cannot_answer").passed
    assert check([Refuse()], "It is 5.", 5).type == "missed refusal"
    assert check(n, "No.", None, outcome="cannot_answer").type == "wrong refusal"
    assert check(n, "Which one?", None, outcome="clarify").type == "needless question"
    assert check(n, "x", None, outcome="failed",
                 attempts=[{"status": "error", "error": "KeyError"}]).type == "code failed"
    g = check(n, "Here is the result:", {"n": 5}, answer_source="code", number_check="bad number 6")
    assert g.type == "lock rejection" and "table is right" in g.reason
    assert check(n, "It is 5.", 5, lang="hi").type == "language"
    assert check(n, "It is 6.", 6, skill="date logic").type == "date logic"
    assert check(n, "Many.", 5).type == "answer text"
    g = check([Winner("West", 5.0)], "There is no second region because the result contains only West with 5.",
              table(["Region", "v"], ("West", 5.0)))
    assert g.type == "answer text" and "denies" in g.reason
    assert check([Number(11)], "For 11 rows the sex is not recorded.", 11).passed


# --- runner --------------------------------------------------------------------------------------

class Api(EvalLLM):
    """EvalLLM with scripted replies in place of Groq."""

    def __init__(self, folder, script):
        super().__init__(None, ("m",), MemoryStore(), folder=folder)
        self.script = script

    def _ask_model(self, model, *a):
        item = self.script.pop(0)
        if isinstance(item, Exception):
            self._blocked_until[model] = self.clock() + 100
            raise item
        self.meter.add(model, 100, 10)
        return item


REPLIES = [{"action": "code", "code": "result = int(df['V'].sum())"}, {"answer": "The sum is 6."},
           {"action": "code", "code": "result = int(df['V'].max())"}, {"answer": "The highest is 3."}]


@pytest.fixture
def small(tmp_path, monkeypatch):
    f = tmp_path / "d.csv"
    f.write_text("N,V\na,1\nb,2\nc,3\n")
    qs = [Question("S1", "en", "total", "Sum of V?", lambda d: [Number(6)]),
          Question("S2", "en", "ranking", "Highest V?", lambda d: [Number(2)])]
    monkeypatch.setattr(runner, "SETS", {"dev": {"d": qs}, "heldout": {"d": qs}})
    monkeypatch.setattr(runner, "path_of", lambda d: f)
    monkeypatch.setattr(runner, "sha256_of", lambda d: "x")
    monkeypatch.setattr(runner, "SHA256", {"d": "x"})
    monkeypatch.setattr(runner, "frame", lambda d: None)
    return tmp_path


def go(small, script, label="a", set_name="dev", **kw):
    llm = Api(small / "cache", script)
    file = runner.run(set_name, label, "m", llm=llm, folder=small / "runs", log=lambda *a: None, **kw)
    return [json.loads(x) for x in file.read_text().splitlines()]


def test_run_stops_at_the_quota_and_resumes(small):
    script = [*REPLIES[:3], RateLimitError("limit")]
    with pytest.raises(SystemExit, match="stopped at S2"):
        go(small, script, wait=False)
    rows = go(small, REPLIES[3:])                 # only the one missing call is made
    assert [(r["id"], r["passed"], r["tokens"], r["reused"]) for r in rows] == [
        ("S1", True, 220, 0), ("S2", False, 220, 1)]
    assert rows[1]["type"] == "wrong ranking" and rows[1]["models"] == ["m"]
    # the same prompts in a new run cost no calls, and count their original tokens
    again = go(small, [], label="b")
    assert [r["tokens"] for r in again] == [220, 220] and [r["reused"] for r in again] == [2, 2]


def test_the_default_temperature_does_not_change_the_cache_key(tmp_path):
    llm, ask = Api(tmp_path, [{"x": 1}, {"x": 2}]), [{"role": "user", "content": "q"}]
    assert llm.ask(ask)[2] is False and llm.ask(ask, temperature=0.0)[2] is True
    assert llm.ask(ask, temperature=0.3)[0] == {"x": 2}


def test_a_run_never_mixes_versions(small, monkeypatch):
    go(small, list(REPLIES))
    monkeypatch.setattr(runner, "code_version", lambda: "other")
    with pytest.raises(SystemExit, match="other code"):
        go(small, [])


def test_any_of_and_asking_back():
    either = [AnyOf(((Number(5),), (Number(7),), (AskBack(),)))]
    assert check(either, "It is 7.", 7).passed and check(either, "Which one?", None, outcome="clarify").passed
    assert not check(either, "It is 6.", 6).passed


def test_a_conversation_is_run_in_one_session_and_scored_as_a_whole(small, monkeypatch):
    turns = (Question("C1.1", "en", "total", "Sum of V?", lambda d: [Number(6)]),
             Question("C1.2", "en", "ranking", "And the highest?", lambda d: [Number(2)]))
    monkeypatch.setattr(runner, "SETS", {"dev": {"d": [Conversation("C1", "en", turns)]}})
    rows = go(small, list(REPLIES))
    assert [(r["id"], r["case"], r["passed"]) for r in rows] == [("C1.1", "C1", True), ("C1.2", "C1", False)]
    assert rows[0]["output"]["session"] == rows[1]["output"]["session"]
    assert "| **Follow-up conversations, every turn right** | **0/1 (0%)** |" in summary({"a": rows})
    assert go(small, []) == rows              # done: nothing is asked again


def test_v2_is_locked_until_phase_6(small):
    with pytest.raises(SystemExit, match="Phase 6"):
        go(small, [], set_name="heldout-v2")


def test_heldout_runs_once(small):
    go(small, list(REPLIES), set_name="heldout")
    with pytest.raises(SystemExit, match="run once"):
        go(small, [], label="b", set_name="heldout")


def test_fallback_answers_are_marked_and_not_reused(tmp_path):
    class Two(Api):
        def _ask_model(self, model, *a):
            if model == "m":
                raise RateLimitError("limit")
            self.meter.add(model, 1, 1)
            return {"x": 1}
    llm = Two(tmp_path / "c", [])
    llm.models = ("m", "backup")
    assert llm.ask([{"role": "user", "content": "q"}])[1] == "backup"
    assert not list((tmp_path / "c").glob("*")) if (tmp_path / "c").exists() else True
    row = {"passed": True, "lang": "en", "dataset": "d", "attempts": 1, "tokens": 2, "seconds": 1.0,
           "pinned": "m", "models": ["backup"], "output": {"rewrites": 0}}
    assert "| Answered by a fallback model | 1 |" in summary({"a": [row]})
