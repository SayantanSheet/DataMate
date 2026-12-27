"""The web API with a fake LLM, the real sandbox and no database."""

import io
import json
import threading
import time
import zipfile

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from datamate.agent import Agent
from datamate.agent.graph import file_digest
from datamate.api import files
from datamate.api.app import SAMPLE, create_app, friendly
from datamate.api.view import examples, tables
from datamate.config import load_settings
from datamate.llm import AuthError, RateLimitError
from datamate.sandbox import SandboxResult
from datamate.store import MemoryStore

from .test_agent import FakeLLM, code

HOME = {"origin": "http://127.0.0.1:3210"}
CSV = (b"Order Date,Region,Sales\n2016-01-05,West,50\n2016-02-05,East,70\n2017-01-05,West,725000.5\n"
       b"2017-02-05,East,<img src=x onerror=alert(1)>\n").replace(b"<img src=x onerror=alert(1)>", b"200000")
YEAR = "result = df[df['Order Date'].dt.year == 2017].groupby('Region', as_index=False)['Sales'].sum()"


class Web:
    def __init__(self, folder):
        self.llm, self.store, self.saver, self.folder = FakeLLM(), MemoryStore(), InMemorySaver(), folder
        self.app = create_app(lambda: Agent(self.llm, self.store, checkpointer=self.saver), folder)
        self.http = TestClient(self.app, base_url="http://127.0.0.1:8210", headers=HOME)

    def upload(self, data=CSV, name="sales.csv"):
        return self.http.post("/api/uploads", params={"name": name}, content=data)

    def ask(self, sid, question, *replies):
        self.llm.replies += replies
        r = self.http.post(f"/api/sessions/{sid}/ask", json={"question": question})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream"), r.text
        return [json.loads(x[6:]) for x in r.text.split("\n\n") if x.startswith("data: ")]


@pytest.fixture
def web(tmp_path):
    w = Web(tmp_path / "uploads")
    with w.http:
        yield w


def xlsx(**sheets):
    out = io.BytesIO()
    with pd.ExcelWriter(out) as book:
        for name, frame in (sheets or {"One": pd.DataFrame({"Region": ["West"], "Sales": [1.5]})}).items():
            frame.to_excel(book, sheet_name=name, index=False)
    return out.getvalue()


def rezip(data, change=lambda name, body: body, extra=()):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for n in old.namelist():
            new.writestr(n, change(n, old.read(n)))
        for n, body in extra:
            new.writestr(n, body)
    return out.getvalue()


# --- upload ---------------------------------------------------------------------------------------

def test_upload_gives_a_random_name_and_a_short_profile(web):
    r = web.upload(name="../../etc/मेरी file\u202e.csv")
    s = r.json()
    assert r.status_code == 201 and s["file"] == "मेरी file.csv"
    f, = web.folder.iterdir()
    assert files.STORED.fullmatch(f.name) and f.read_bytes() == CSV and f.stat().st_mode & 0o777 == 0o600
    assert s["profile"]["rows"] == 4 and [c["name"] for c in s["profile"]["columns"]] == ["Order Date", "Region", "Sales"]
    assert f.name not in r.text and str(web.folder) not in r.text
    assert [e["lang"] for e in s["profile"]["examples"]] == ["en", "hi", "bn"]


@pytest.mark.parametrize("name,data,status,text", [
    ("a.xlsm", b"x", 415, "macros"), ("a.xls", b"x", 415, "old .xls"), ("a.exe", b"MZ", 415, "Only .csv"),
    ("a", b"x", 415, "Only .csv"), ("a.csv.py", b"x", 415, "Only .csv"),
    ("a.csv", b"", 400, "empty"), ("a.csv", b"PK\x03\x04....", 415, "zip or Excel"),
    ("a.csv", b"%PDF-1.7", 415, "a PDF"), ("a.csv", b"a,b\n\0\0\0\0,1\n", 415, "binary"),
    ("a.csv", b"\n <!DOCTYPE html><table>", 415, "web page"),
    ("a.xlsx", CSV, 415, "not an .xlsx"), ("a.xlsx", b"\xd0\xcf\x11\xe0\xa1", 415, "password-protected"),
    ("a.xlsx", b"PK\x03\x04broken", 415, "not a readable"),
    ("a.csv", b"only a header\n", 422, "no rows"),
])
def test_wrong_files_are_refused_and_leave_nothing(web, name, data, status, text):
    r = web.upload(data, name)
    assert r.status_code == status and text in r.json()["detail"]
    assert not list(web.folder.glob("*")) and web.store.sessions == {}


def test_a_renamed_macro_workbook_is_refused(web):
    macro = rezip(xlsx(), extra=[("xl/vbaProject.bin", b"x")])
    typed = rezip(xlsx(), lambda n, b: b.replace(b"spreadsheetml.sheet.main+xml", b"x").replace(
        b"openxmlformats-officedocument.x", b"ms-excel.sheet.macroEnabled.main+xml") if "Content_Types" in n else b)
    for data in (macro, typed):
        r = web.upload(data, "a.xlsx")
        assert r.status_code == 415 and "macros" in r.json()["detail"]
    docx = rezip(xlsx(), lambda n, b: b.replace(b"spreadsheetml", b"wordprocessingml") if "Content_Types" in n else b)
    assert "not an Excel workbook" in web.upload(docx, "a.xlsx").json()["detail"]


def test_zip_bombs_are_refused_without_unpacking(web):
    big = rezip(xlsx(), extra=[("xl/media/x.xml", b"0" * (40 * files.MB))])
    assert len(big) < files.MB
    started = time.monotonic()
    r = web.upload(big, "a.xlsx")
    assert r.status_code == 413 and "unpacks" in r.json()["detail"] and time.monotonic() - started < 3
    many = rezip(xlsx(), extra=[(f"x/{i}", b"") for i in range(files.MAX_PARTS)])
    assert web.upload(many, "a.xlsx").status_code == 413


def test_a_bomb_that_lies_about_its_size_can_not_unpack_more(web, tmp_path):
    big = rezip(xlsx(), extra=[("xl/media/x.xml", b"0" * (40 * files.MB))])
    real, small = (40 * files.MB).to_bytes(4, "little"), (100).to_bytes(4, "little")
    f = tmp_path / "liar.xlsx"
    f.write_bytes(big.replace(real, small))
    with zipfile.ZipFile(f) as z, pytest.raises(zipfile.BadZipFile), z.open("xl/media/x.xml") as part:
        assert len(part.read()) <= 100


def test_size_limit_is_enforced_while_the_file_arrives(web, monkeypatch):
    monkeypatch.setattr(files, "MAX_UPLOAD", 1000)
    sent = []

    def chunks():                      # no Content-Length
        for i in range(100):
            sent.append(i)
            yield b"a,b\n" * 50
    r = web.upload(chunks())
    assert r.status_code == 413 and not list(web.folder.glob("*"))
    r = web.http.post("/api/uploads", params={"name": "a.csv"}, content=b"x", headers={"content-length": str(60 * files.MB)})
    assert r.status_code == 413


def test_sheets_are_chosen_and_can_be_changed(web):
    s = web.upload(xlsx(**{"Year 1": pd.DataFrame({"Sales": [1]}), "Year 2": pd.DataFrame({"Sales": [2, 3]})}), "b.xlsx").json()
    url = f"/api/sessions/{s['id']}"
    assert s["sheets"] == ["Year 1", "Year 2"] and s["sheet"] is None and s["profile"] is None
    assert web.http.post(f"{url}/ask", json={"question": "Sum?"}).status_code == 409
    assert web.http.post(f"{url}/source", json={"sheet": "Year 9"}).status_code == 422
    s = web.http.post(f"{url}/source", json={"sheet": "Year 2"}).json()
    assert s["profile"]["rows"] == 2 and s["topic"] == 0
    assert web.ask(s["id"], "Sum?", code("result = df['Sales'].sum()"), {"answer": "5"})[-1]["turn"]["answer"] == "5"
    s = web.http.post(f"{url}/source", json={"sheet": "Year 1"}).json()
    assert s["topic"] == 1 and s["topic_sheets"] == ["Year 2", "Year 1"] and s["profile"]["rows"] == 1


def test_ambiguous_dates_can_be_settled(web):
    s = web.upload(b"Day,Sales\n01/02/2024,5\n03/04/2024,6\n").json()
    assert s["profile"]["ambiguous_dates"] == ["Day"]
    s = web.http.post(f"/api/sessions/{s['id']}/source", json={"date_order": {"Day": "day_first"}}).json()
    assert s["profile"]["ambiguous_dates"] == [] and s["profile"]["columns"][0]["type"] == "date"


# --- questions --------------------------------------------------------------------------------------

def test_progress_then_the_answer_then_history(web):
    sid = web.upload().json()["id"]
    chart = {"type": "bar", "x": "Region", "y": "Sales", "color": None}
    events = web.ask(sid, "2017 में हर region की बिक्री?", code(YEAR), {"answer": "West में 725,000.50 बिक्री।", "chart": chart})
    stages = list(dict.fromkeys(e["stage"] for e in events if e["type"] == "stage"))
    assert stages == ["profiling", "writing", "running", "checking", "answer"]
    turn = events[-1]["turn"]
    assert turn["filters"] == ["Order Date: 2017"] and turn["tokens"] == 220 and turn["attempts"][0]["code"] == YEAR
    assert turn["answer"] == "West में 7,25,000.50 (7.25 लाख) बिक्री।"
    assert turn["tables"][0]["rows"][1] == ["West", 725000.5]
    assert turn["tables"][0]["shown"][1] == ["West", "7,25,000.50 (7.25 लाख)"]
    axis = turn["figure"]["layout"]["yaxis"]
    assert "लाख" in axis["ticktext"][-1] and "width" not in turn["figure"]["layout"]
    assert "7.25 लाख" in turn["figure"]["data"][0]["text"]
    s = web.http.get(f"/api/sessions/{sid}").json()
    assert s["turns"] == [turn] and s["title"] == "2017 में हर region की बिक्री?" and s["running"] is None
    assert [x["id"] for x in web.http.get("/api/sessions").json()] == [sid]


def test_follow_up_keeps_filters_and_a_new_topic_does_not(web):
    sid = web.upload().json()["id"]
    west = "result = df.loc[df['Region'] == 'West', 'Sales'].sum()"
    web.ask(sid, "Sales in 2017?", code("result = df.loc[df['Order Date'].dt.year == 2017, 'Sales'].sum()"), {"answer": "925,000.50"})
    t = web.ask(sid, "Only the West?", code(west), {"answer": "725,000.50"})[-1]["turn"]
    assert t["carried"] == ["Order Date: 2017"] and "Order Date: 2017" in t["understood"]
    s = web.http.post(f"/api/sessions/{sid}/topic").json()
    assert s["topic"] == 1 and web.http.post(f"/api/sessions/{sid}/topic").json()["topic"] == 1    # not one per click
    web.llm.prompts.clear()
    t = web.ask(sid, "Only the West?", code(west + "\n"), {"answer": "725,050.50"})[-1]["turn"]
    assert t["carried"] == [] and t["topic"] == 1 and t["filters"] == ["Region: West"]
    assert "Conversation so far" not in web.llm.prompts[0][-1]["content"]


def test_a_chat_whose_memory_expired_says_so(web):
    sid = web.upload().json()["id"]
    web.ask(sid, "Sales?", code("result = 5"), {"answer": "5"})
    web.saver.delete_thread(f"chat-{sid}-0")
    events = web.ask(sid, "Only the West?", code("result = 6"), {"answer": "6"})
    assert any(e["type"] == "note" and "30 days" in e["message"] for e in events) and events[-1]["turn"]["topic"] == 1


class Limited(FakeLLM):
    error = RateLimitError("all Groq models org_123", 840.0)

    def ask(self, *a, **k):
        raise self.error


@pytest.mark.parametrize("error,text", [
    (RateLimitError("org_123 raw", 840.0), "try again in about 14 minutes"), (RateLimitError("org_123 raw", 7200.0), "about 2 hours"),
    (RateLimitError("org_123 raw"), "try again later"), (AuthError("org_123 raw"), "groq_api_key"),
    (ValueError("org_123 raw"), "something went wrong")])
def test_errors_are_friendly_and_the_chat_goes_on(web, error, text):
    sid = web.upload().json()["id"]
    good, web.app.state.chats.agent.llm = web.llm, (bad := Limited())
    bad.error = error
    last = web.ask(sid, "Sales?")[-1]
    assert last["type"] == "error" and text in last["message"].lower() and "org_123" not in json.dumps(last)
    good.replies.clear()
    web.app.state.chats.agent.llm = good
    assert web.ask(sid, "Sales?", code("result = 5"), {"answer": "5"})[-1]["turn"]["answer"] == "5"
    assert len(web.http.get(f"/api/sessions/{sid}").json()["turns"]) == 1


def test_one_question_at_a_time(web):
    sid, other = web.upload().json()["id"], web.upload().json()["id"]
    go, inside = threading.Event(), threading.Event()

    class Slow(FakeLLM):
        def ask(self, *a, **k):
            inside.set()
            go.wait(10)
            return super().ask(*a, **k)
    web.app.state.chats.agent.llm = Slow(code("result = 5"), {"answer": "5"})
    t = threading.Thread(target=lambda: web.http.post(f"/api/sessions/{sid}/ask", json={"question": "Sales?"}))
    t.start()
    assert inside.wait(10)
    try:
        assert web.http.post(f"/api/sessions/{other}/ask", json={"question": "Sales?"}).status_code == 409
        assert web.http.delete(f"/api/sessions/{sid}").status_code == 409
        assert web.http.get(f"/api/sessions/{sid}").json()["running"] == "Sales?"
        assert web.http.delete(f"/api/sessions/{other}").status_code == 204
    finally:
        go.set()
        t.join()
    assert web.http.get(f"/api/sessions/{sid}").json()["running"] is None


def test_deleting_a_chat_removes_file_memory_cache_and_questions(web):
    sid, other = web.upload().json()["id"], web.upload(CSV + b"2018-01-01,West,1\n").json()["id"]
    for s in (sid, other):
        web.ask(s, "Sales?", code("result = 5"), {"answer": "5"})
    web.http.post(f"/api/sessions/{sid}/topic")
    web.ask(sid, "Again?", code("result = 6"), {"answer": "6"})
    assert len(list(web.folder.iterdir())) == 2 and len(web.store.cache) == 2
    assert web.http.delete(f"/api/sessions/{sid}").status_code == 204
    assert web.http.get(f"/api/sessions/{sid}").status_code == 404
    assert len(list(web.folder.iterdir())) == 1 and len(web.store.cache) == 1
    assert [q["session"] for q in web.store.questions] == [f"{other}-0"]
    assert {t for t in web.saver.storage if web.saver.storage[t]} == {f"chat-{other}-0"}
    assert len(web.http.get(f"/api/sessions/{other}").json()["turns"]) == 1


# --- who may use it -----------------------------------------------------------------------------------

def test_only_our_own_page_can_use_the_api(web):
    evil = {"origin": "https://evil.example"}
    r = web.http.post("/api/uploads", params={"name": "a.csv"}, content=CSV, headers=evil)
    assert r.status_code == 403 and not web.folder.exists()
    assert "access-control-allow-origin" not in web.http.get("/api/sessions", headers=evil).headers
    assert web.http.get("/api/sessions").headers["access-control-allow-origin"] == HOME["origin"]
    assert web.http.get("/api/sessions", headers={"host": "evil.example"}).status_code == 400     # DNS rebinding
    pre = web.http.options("/api/sessions/x", headers=evil | {"access-control-request-method": "DELETE"})
    assert pre.status_code == 400


def test_the_server_listens_on_this_computer_only(monkeypatch):
    import uvicorn

    from datamate.api import serve
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(kw))
    assert serve.serve(8210) == 0 and seen["host"] == "127.0.0.1"


@pytest.mark.parametrize("sid", ["x", "..%2f..%2fetc", "0" * 32])
def test_unknown_chats(web, sid):
    assert web.http.get(f"/api/sessions/{sid}").status_code == 404


def test_question_length(web):
    sid = web.upload().json()["id"]
    assert [web.http.post(f"/api/sessions/{sid}/ask", json={"question": q}).status_code
            for q in ("", "   ", "x" * 1001)] == [422] * 3


# --- what the page gets ---------------------------------------------------------------------------------

def test_html_in_cells_stays_text(web):
    bad = "<img src=x onerror=alert(1)>"
    sid = web.upload(f"Region,Sales\n{bad},5\nEast,3\n".encode()).json()["id"]
    chart = {"type": "bar", "x": "Region", "y": "Sales", "color": None}
    t = web.ask(sid, "Sales per region?", code("result = df"), {"answer": f"{bad} has 5.", "chart": chart})[-1]["turn"]
    assert t["tables"][0]["rows"][0][0] == bad                    # as it is: React shows it as text
    assert "<img" not in json.dumps(t["figure"]) and "&lt;img" in json.dumps(t["figure"])   # Plotly reads markup


def test_results_of_any_shape_become_tables():
    assert tables(5, "en")[0]["shown"] == [["5"]] and tables(None, "en") == []
    t = {"type": "table", "columns": ["a"], "rows": [[1.5], [None]], "total_rows": 500}
    small, big = tables({"best": "West", "share": 12.345, "all": t}, "en")
    assert small["shown"] == [["best", "West"], ["share", "12.35"]] and small["numeric"] == [False, False]
    assert big["title"] == "all" and big["total_rows"] == 500 and big["shown"] == [["1.50"], ["-"]] and big["numeric"] == [True]


def test_examples_fit_the_file():
    def profile(*columns):
        return {"row_number_columns": [], "columns": [{"name": n, "type": t, "unique": u} for n, t, u in columns]}
    en, hi, bn = (e["text"] for e in examples(profile(("Region", "text", 4), ("Discount", "number", 9), ("Sales", "number", 99))))
    assert en == "Which Region has the highest total Sales?" and "Sales" in hi and "Sales" in bn
    assert "average rating" in examples(profile(("town", "text", 5), ("rating", "number", 5)))[0]["text"]
    assert examples(profile(("x", "text", 900)))[0]["text"] == "How many rows are there?"


# --- sample data, new chat with the same file, settings ------------------------------------------

def test_sample_data_is_the_generated_file(web):
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_cafe_data", SAMPLE.with_name("make_cafe_data.py"))
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    assert SAMPLE.read_bytes() == made.as_csv()
    r = web.http.post("/api/sample")
    assert r.status_code == 201 and r.json()["file"] == "cafe_sales.csv" and r.json()["profile"]["rows"] == 4000
    types = {c["name"]: c["type"] for c in r.json()["profile"]["columns"]}
    assert types["Order Date"] == "date" and types["Revenue (INR)"] == "number"
    web.http.delete(f"/api/sessions/{r.json()['id']}")
    assert SAMPLE.is_file() and not list(web.folder.iterdir())


def test_a_new_chat_with_the_same_file_has_its_own_copy_and_no_memory(web):
    old = web.upload().json()
    assert old["asked"] is False
    web.ask(old["id"], "Sales by region in 2017?", code(YEAR), {"answer": "West 725,000.50 and East 200,000."})
    r = web.http.post(f"/api/sessions/{old['id']}/again")
    new = r.json()
    assert r.status_code == 201 and new["id"] != old["id"] and new["turns"] == [] and not new["asked"]
    assert new["file"] == old["file"] and new["profile"] == old["profile"] and len(list(web.folder.iterdir())) == 2
    assert [s["asked"] for s in web.http.get("/api/sessions").json()] == [False, True]
    assert web.http.delete(f"/api/sessions/{old['id']}").status_code == 204
    done = web.ask(new["id"], "Sales by region?", code("result = df.groupby('Region', as_index=False)['Sales'].sum()"),
                   {"answer": "West 725,050.50 and East 200,070."})[-1]
    assert done["type"] == "answer" and done["turn"]["filters"] == [] and done["turn"]["carried"] == []


def test_a_new_chat_keeps_the_chosen_sheet(web):
    book = xlsx(One=pd.DataFrame({"Region": ["West"], "Sales": [1.5]}), Two=pd.DataFrame({"City": ["Pune"], "Units": [3]}))
    sid = web.upload(book, "a.xlsx").json()["id"]
    web.http.post(f"/api/sessions/{sid}/source", json={"sheet": "Two"})
    new = web.http.post(f"/api/sessions/{sid}/again").json()
    assert new["sheet"] == "Two" and [c["name"] for c in new["profile"]["columns"]] == ["City", "Units"]


def test_new_chat_and_sample_refuse_other_pages_and_unknown_chats(web):
    assert web.http.post(f"/api/sessions/{'a' * 32}/again").status_code == 404
    for path in ("/api/sample", f"/api/sessions/{'a' * 32}/again"):
        assert web.http.post(path, headers={"origin": "https://evil.example"}).status_code == 403


def test_web_settings_come_from_the_environment(monkeypatch, tmp_path):
    for name in ("DATAMATE_API_PORT", "DATAMATE_WEB_PORT", "DATAMATE_WEB_ORIGINS", "DATAMATE_API_HOSTS"):
        monkeypatch.delenv(name, raising=False)
    env = tmp_path / ".env"
    env.write_text("DATAMATE_WEB_PORT=4000\nDATAMATE_API_PORT=4001\n")
    s = load_settings(env)
    assert s.api_port == 4001 and s.web_origins == ("http://127.0.0.1:4000", "http://localhost:4000")
    env.write_text("DATAMATE_WEB_ORIGINS=https://data.example/\nDATAMATE_API_HOSTS=api.data.example\n")
    s = load_settings(env)
    assert s.web_origins == ("https://data.example",) and s.api_hosts == ("api.data.example",)
    app = create_app(lambda: Agent(FakeLLM(), MemoryStore(), checkpointer=InMemorySaver()), tmp_path / "u", s.web_origins, s.api_hosts)
    with TestClient(app, base_url="http://api.data.example") as http:
        assert http.post("/api/sample", headers={"origin": "https://data.example"}).status_code == 201
        assert http.post("/api/sample", headers=HOME).status_code == 403
        assert http.get("/api/health", headers={"host": "127.0.0.1"}).status_code == 400
    env.write_text("DATAMATE_WEB_ORIGINS=*\n")
    with pytest.raises(ValueError):
        load_settings(env)


def test_every_error_names_its_kind():
    kinds = [friendly(e)["kind"] for e in (RateLimitError("x", 60), AuthError("x"), RuntimeError("x"))]
    assert kinds == ["limit", "key", "server"]


# --- the whole result as CSV ------------------------------------------------------------------------

LONG = "Name,Sales\n" + "".join(f"=n{i},{i}\n" for i in range(700))


def test_download_of_all_rows(web):
    sid = web.upload(LONG.encode()).json()["id"]
    turn = web.ask(sid, "Show all rows", code("result = df[df['Sales'] > 9]"), {"answer": "There are 690 rows."})[-1]["turn"]
    assert len(turn["tables"][0]["rows"]) == 200 and turn["tables"][0]["total_rows"] == 690
    seen, stored = len(web.llm.prompts), sorted(web.folder.iterdir())
    r = web.http.get(f"/api/sessions/{sid}/questions/{turn['id']}/csv")
    lines = r.content.decode("utf-8-sig").split("\r\n")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert len(lines) == 692 and lines[1] == "'=n10,10" and lines[-2] == "'=n699,699"
    # no model call, and nothing is left on the disk
    assert len(web.llm.prompts) == seen and sorted(web.folder.iterdir()) == stored
    other = web.upload(CSV).json()["id"]
    for sid_, qid, at in ((other, turn["id"], 0), (sid, "x", 0), (sid, turn["id"], 1), (sid, turn["id"], -1)):
        assert web.http.get(f"/api/sessions/{sid_}/questions/{qid}/csv?table={at}").status_code == 404


def test_a_too_big_download_says_so(web, monkeypatch):
    sid = web.upload(LONG.encode()).json()["id"]
    turn = web.ask(sid, "Show all rows", code("result = df"), {"answer": "There are 700 rows."})[-1]["turn"]
    monkeypatch.setattr("datamate.api.app.export_csv", lambda *a, **k: SandboxResult("output_limit"))
    r = web.http.get(f"/api/sessions/{sid}/questions/{turn['id']}/csv")
    assert r.status_code == 413 and "larger than 20 MB" in r.json()["detail"]


def test_cached_replies_go_with_the_last_chat_of_a_file(web):
    one, two = web.upload().json()["id"], web.upload().json()["id"]
    digest = file_digest(next(web.folder.iterdir()))
    web.store.cache_set("llm:a", {"code": "x"}, digest)
    web.store.cache_set("llm:b", {"code": "y"}, "another file")
    web.http.delete(f"/api/sessions/{one}")
    assert web.store.cache_get("llm:a")
    web.http.delete(f"/api/sessions/{two}")
    assert web.store.cache_get("llm:a") is None and web.store.cache_get("llm:b")
