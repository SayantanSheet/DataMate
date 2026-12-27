"""Different spellings of one name and copied rows: found, told to the model, combined by code, noted."""

import json

import pandas as pd
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from datamate.agent import Agent, prompts
from datamate.agent.messy import PREFIX, combined, notes
from datamate.data import profiler
from datamate.sandbox import export_csv
from datamate.sandbox.ast_check import check_code
from datamate.store import MemoryStore

from .test_agent import FakeLLM, ask, code
from .test_api import web  # noqa: F401  (fixture)

CSV = ("Day,town,fee\n2024-01-01,Oakhaven,10\n2024-01-02,Oakhaven,20\n2024-01-03,oakhaven,30\n2024-01-04, OAKHAVEN ,40\n"
       "2024-01-05,Pellbrook,60\n2024-01-06,Pellbrook,5\n2024-01-06,Pellbrook,5\n")
TOWNS = "result = df.groupby('town', as_index=False)['fee'].sum()"
WORDS = {"en": ("Fees per town?", "they were combined", "1 row of the file is an exact copy", "Oakhaven 100, Pellbrook 70."),
         "hi": ("हर town की fee कितनी है?", "एक माना गया", "1 पंक्ति दूसरी पंक्ति की हूबहू", "Oakhaven की fee 100 है, Pellbrook की 70।"),
         "bn": ("প্রতি town-এর fee কত?", "এক ধরা হয়েছে", "1টি সারি অন্য সারির হুবহু", "Oakhaven-এর fee 100, Pellbrook-এর 70।")}


@pytest.fixture
def messy(tmp_path):
    file = tmp_path / "messy.csv"
    file.write_text(CSV)
    return file


def profile(df):
    return {**profiler.profile(df), "load": {"notes": []}}


def frame(**columns):
    return pd.DataFrame(columns)


@pytest.mark.parametrize("lang", WORDS)
def test_spellings_are_combined_and_the_user_is_told(messy, lang):
    question, together, copies, answer = WORDS[lang]
    before = messy.read_bytes()
    out, llm, _ = ask(messy, question, code(TOWNS), {"answer": answer})
    assert out["result"]["rows"] == [["Oakhaven", 100], ["Pellbrook", 70]]
    assert len(out["data_notes"]) == 2
    assert "town" in out["data_notes"][0] and "Oakhaven" in out["data_notes"][0] and together in out["data_notes"][0]
    assert copies in out["data_notes"][1]
    prompt = llm.prompts[0][-1]["content"]
    assert '"spellings":{"town":[["Oakhaven"' in prompt and '"copied_rows":1' in prompt
    assert out["attempts"][-1]["code"].startswith(PREFIX) and out["attempts"][-1]["code"].endswith(TOWNS)
    assert messy.read_bytes() == before                       # the file itself is never changed


def test_a_question_about_other_columns_has_no_spelling_note(messy):
    out, _, _ = ask(messy, "Total fee?", code("result = df['fee'].sum()"), {"answer": "170"})
    assert out["attempts"][-1]["code"] == "result = df['fee'].sum()"
    assert len(out["data_notes"]) == 1 and "counted too" in out["data_notes"][0]


def test_a_question_about_the_spellings_sees_the_raw_values(messy):
    out, _, _ = ask(messy, "How is Oakhaven spelled?", code("result = df['town'].value_counts()", keep_spellings=True),
                    {"answer": "Oakhaven is there 2 times, oakhaven 1, OAKHAVEN 1 and Pellbrook 3."})
    assert out["result"]["total_rows"] == 4 and "kept apart" in out["data_notes"][0]


@pytest.mark.parametrize("text,said", [
    ("result = df.drop_duplicates()['fee'].sum()", "it was left out"),
    ("result = df['fee'].sum()", "it was counted too"),
    ("result = df['Day'].nunique()", "copy of another row."),
    ("result = len(df.drop_duplicates(subset=['Day']))", "copy of another row.")])
def test_the_note_on_copies_says_what_the_program_did(text, said):
    p = profile(frame(Day=["a", "a", "b"], fee=[1, 1, 2]))
    assert said in notes(text, p, False, "?", None, "en")[0]


def test_follow_ups_keep_the_town_in_any_spelling(messy):
    llm = FakeLLM(code("result = df.loc[df['town'].str.lower() == 'oakhaven', 'fee'].sum()"), {"answer": "100"},
                  code("result = df.loc[df['Day'].dt.month == 1, 'fee'].sum()"), {"answer": "100"})
    agent = Agent(llm, MemoryStore(), checkpointer=InMemorySaver())
    first = agent.ask(messy, "Fees in Oakhaven?", session="s")
    assert first["filters"] == ["town: Oakhaven"] and first["result"] == 100
    second = agent.ask(messy, "Only in January?", session="s")
    assert second["carried"] == ["town: Oakhaven"] and second["result"] == 100
    assert PREFIX not in llm.prompts[2][-1]["content"]        # the history holds the program without our lines


def test_a_clean_file_changes_nothing():
    clean = profile(frame(town=["Oakhaven", "Pellbrook", "Oakhaven"], fee=[1, 2, 3]))
    assert "messy" not in clean and combined(TOWNS, clean, False) == TOWNS
    assert notes(TOWNS, clean, False, "?", None, "en") == []
    text = prompts.code_messages("Q", clean, [])[-1]["content"]
    assert not any(w in text for w in ("spellings", "copied_rows", "Problems found"))


@pytest.mark.parametrize("values", [["aB3x", "AB3X", "q"], ["Pune", "Agra", "Delhi"], ["1", "2", "2"]])
def test_codes_and_clean_names_are_left_alone(values):
    assert "messy" not in profile(frame(c=values, n=[1, 2, 3]))


def test_the_profile_for_the_model_counts_combined_names_and_masks_contacts():
    p = profile(frame(town=["Oakhaven", "oakhaven", "Pellbrook"], who=["Ann@mail.example", "ann@mail.example", "x"], n=[1, 2, 3]))
    view = json.dumps(prompts.profile_view(p))
    assert "mail.example" not in view and '"values": ["Oakhaven", "Pellbrook"]' in view
    assert "mail.example" not in " ".join(notes("result = df['who']", p, False, "?", None, "en"))


def test_the_added_lines_pass_the_check_and_the_download_uses_them(messy):
    full = combined(TOWNS, profile(pd.read_csv(messy)), False)
    assert check_code(full) == [] and combined(full, profile(pd.read_csv(messy)), False) == full
    res = export_csv(messy, full, [])
    assert res.ok and res.result.decode("utf-8-sig").split() == ["town,fee", "Oakhaven,100", "Pellbrook,70"]


def test_the_web_app_shows_the_note(web):  # noqa: F811
    s = web.upload(CSV.encode(), "messy.csv").json()
    assert any("town" in n and "not changed" in n for n in s["profile"]["notes"])
    turn = web.ask(s["id"], "Fees per town?", code(TOWNS), {"answer": "Oakhaven 100."})[-1]["turn"]
    assert "3 spellings" in turn["data_notes"][0] and "combined" in turn["data_notes"][0]
