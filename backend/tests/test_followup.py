"""Conversations: what is remembered, for how long, and what the LLM gets to see."""

import pandas as pd
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from datamate import cli
from datamate.agent import Agent
from datamate.agent.indian import add_lakh, group_digits, in_lakh
from datamate.agent.numbers import find_numbers, unsupported_numbers
from evals.grade import in_text
from datamate.sandbox import list_sheets
from datamate.store import MemoryStore

from .test_agent import GOOD, FakeLLM, code

WEST = "result = df.loc[df['Region'] == 'West', 'Sales'].sum()"


def agent(*replies, saver=None):
    llm = FakeLLM(*replies)
    return Agent(llm, MemoryStore(), checkpointer=saver or InMemorySaver()), llm


def test_a_follow_up_sees_the_earlier_question_and_code(csv_file):
    a, llm = agent(code(GOOD), {"answer": "West sold 40.5."},
                   code(WEST, full_question="Sales of the West region?"), {"answer": "West sold 40.5."})
    first = a.ask(csv_file, "Sales per region?", session="s")
    out = a.ask(csv_file, "Only the West?", session="s")
    assert "Conversation so far" not in llm.prompts[0][-1]["content"]
    prompt = llm.prompts[2][-1]["content"]
    assert "Sales per region?" in prompt and GOOD[:40] in prompt and "Only the West?" in prompt
    assert out["full_question"] == "Sales of the West region?" and out["result"] == 40.5
    assert "Meaning in this conversation: Sales of the West region?" in llm.prompts[3][-1]["content"]
    assert first["full_question"] == "Sales per region?"
    assert [h["question"] for h in a.history("s")] == ["Sales per region?", "Only the West?"]


def test_sessions_and_single_questions_do_not_mix(csv_file):
    a, llm = agent(*[r for _ in range(4) for r in (code(GOOD), {"answer": "West sold 40.5."})])
    a.ask(csv_file, "Sales per region?", session="one")
    a.ask(csv_file, "Again?", session="two")
    a.ask(csv_file, "And now?")
    a.ask(csv_file, "And now?")
    assert all("Conversation so far" not in p[-1]["content"] for p in llm.prompts)


def test_a_conversation_survives_a_restart_and_keeps_four_turns(csv_file):
    saver = InMemorySaver()
    for i in range(6):
        a, llm = agent(code(GOOD), {"answer": "West sold 40.5."}, saver=saver)      # a new process
        a.ask(csv_file, f"Question {'abcdef'[i]}?", session="s")
    assert [h["question"][-2] for h in a.history("s")] == list("cdef")
    assert "Question e?" in llm.prompts[0][-1]["content"] and "Question a?" not in llm.prompts[0][-1]["content"]


def test_nothing_of_the_last_answer_leaks_into_the_next(csv_file):
    a, _ = agent(code(GOOD), {"answer": "It is 99."}, {"answer": "It is 98."},
                 {"action": "cannot_answer", "message": "There is no profit column."},
                 *[code("result = 1/0")] * 3)
    assert a.ask(csv_file, "Sales?", session="s")["answer_source"] == "code"
    out = a.ask(csv_file, "Profit?", session="s")
    assert out["outcome"] == "cannot_answer" and out["result"] is None and out["attempts"] == []
    assert out["number_check"] == "" and out["rewrites"] == 0 and out["chart"] is None
    out = a.ask(csv_file, "Broken?", session="s")
    assert out["outcome"] == "failed" and len(out["attempts"]) == 3


def test_another_file_starts_a_new_conversation(csv_file, tmp_path):
    other = tmp_path / "other.csv"
    other.write_text("Region,Sales\nWest,1\n")
    a, llm = agent(*[r for _ in range(2) for r in (code(GOOD), {"answer": "West."})])
    a.ask(csv_file, "Sales?", session="s")
    a.ask(other, "And here?", session="s")
    assert "Conversation so far" not in llm.prompts[2][-1]["content"] and len(a.history("s")) == 1


def test_numbers_cannot_enter_through_the_rewritten_question(csv_file):
    a, _ = agent(code(GOOD), {"answer": "West sold 40.5."},
                 code(GOOD, full_question="Did sales reach 777?"), {"answer": "West: 40.5, not 777."},
                 {"answer": "West sold 40.5."})
    a.ask(csv_file, "Sales?", session="s")
    out = a.ask(csv_file, "And now?", session="s")
    assert out["full_question"] == "And now?" and out["rewrites"] == 1 and "777" not in out["answer"]


def test_numbers_from_an_earlier_question_are_allowed_but_not_from_an_earlier_result(csv_file):
    a, _ = agent(code(GOOD), {"answer": "West sold 40.5 in 2024."},
                 code(WEST, full_question="Sales of West in 2024?"), {"answer": "In 2024 West sold 40.5, East 20."},
                 {"answer": "In 2024 West sold 40.5."})
    a.ask(csv_file, "Sales per region in 2024?", session="s")
    out = a.ask(csv_file, "Only West?", session="s")
    assert out["answer"] == "In 2024 West sold 40.5." and out["rewrites"] == 1      # 20 is not in this result


def test_contacts_stay_hidden_in_the_history(tmp_path):
    f = tmp_path / "p.csv"
    f.write_text("Name,Mail,V\nAnn,ann@mail.com,5\nBo,bo@mail.com,3\n")
    c = code("result = df.sort_values('V', ascending=False)", full_question="Mail of Ann?")
    a, llm = agent(c, {"answer": "Ann has 5."}, c, {"answer": "Ann has 5."}, c, {"answer": "Ann: ann@mail.com."})
    a.ask(f, "Who is best?", session="s")
    a.ask(f, "And next?", session="s")           # only the LLM's own rewording says "mail"
    assert all("@mail.com" not in m["content"] for p in llm.prompts for m in p)
    a.ask(f, "Her email?", session="s")          # the user asks for it
    assert "@mail.com" not in llm.prompts[4][-1]["content"] and "ann@mail.com" in llm.prompts[5][-1]["content"]


def test_a_question_without_letters_keeps_the_language(csv_file):
    a, _ = agent(code(GOOD), {"answer": "West में 40.5 बिक्री हुई।"},
                 code("y = 2025\n" + GOOD), {"answer": "West में 40.5।"})
    a.ask(csv_file, "2024 में बिक्री?", session="s")
    assert a.ask(csv_file, "2025?", session="s")["language"] == "hi"


def test_a_session_needs_a_checkpointer(csv_file):
    with pytest.raises(ValueError, match="checkpointer"):
        Agent(FakeLLM(), MemoryStore()).ask(csv_file, "?", session="s")


def test_chart_proposal_is_checked_and_returned(csv_file):
    c = {"type": "bar", "x": "Region", "y": "Sales", "color": None}
    a, _ = agent(code(GOOD), {"answer": "West sold 40.5.", "chart": c},
                 code(WEST), {"answer": "40.5", "chart": c})
    assert a.ask(csv_file, "Sales per region?")["chart"] == c
    out = a.ask(csv_file, "Sales in the West?")            # a single number
    assert out["chart"] is None and "no result table" in out["chart_note"]


# --- lakh and crore -------------------------------------------------------------------------------

@pytest.mark.parametrize("text,language,expected", [
    ("बिक्री 2,297,200.86 रही।", "hi", "बिक्री 22,97,200.86 (22.97 लाख) रही।"),
    ("বিক্রি ২,২৯৭,২০০.৮৬ হয়েছে।", "bn", "বিক্রি ২২,৯৭,২০০.৮৬ (২২.৯৭ লাখ) হয়েছে।"),
    ("লাভ 45,000,000।", "bn", "লাভ 4,50,00,000 (4.50 কোটি)।"),
    ("घाटा -156,131.29 है।", "hi", "घाटा -1,56,131.29 (-1.56 लाख) है।"),
    ("बिक्री 22.97 लाख रही।", "hi", "बिक्री 22.97 लाख रही।"),
    ("बिक्री 2,297,200.86 (22.97 लाख) रही।", "hi", "बिक्री 22,97,200.86 (22.97 लाख) रही।"),
    ("99,999 ग्राहक", "hi", "99,999 ग्राहक"), ("कोड 7654321", "hi", "कोड 7654321"),    # not in the result
    ("Sales were 2,297,200.86.", "en", "Sales were 2,297,200.86."),
])
def test_lakh_next_to_big_numbers(text, language, expected):
    result = {"a": 2297200.8603, "b": 45000000, "c": -156131.2857, "d": 99999}
    got = add_lakh(text, result, language)
    assert got == expected
    # the new commas change nothing for the number lock
    assert [n.value for n in find_numbers(got)][:1] == [n.value for n in find_numbers(text)][:1]


@pytest.mark.parametrize("number,grouped", [
    ("469,764.06", "4,69,764.06"), ("469764.06", "4,69,764.06"), ("-12345678", "-1,23,45,678"), ("999", "999"),
    ("1234", "1,234"), ("१२३४५६७.५", "१२,३४,५६७.५"), ("৪৬৯,৭৬৪", "৪,৬৯,৭৬৪"), ("1234567890", "1,23,45,67,890"),
])
def test_indian_digit_groups(number, grouped):
    assert group_digits(number) == grouped


def test_the_lock_and_the_grader_accept_indian_groups():
    for text in ("कुल 4,69,764.06 (4.70 लाख)", "মোট ৪,৬৯,৭৬৪.০৬ (৪.৭০ লাখ)"):
        assert unsupported_numbers(text, 469764.0612, "?") == []
        assert in_text(text, 469764.0612)
    assert in_text("कुल 4,69,764.06", 469764.0612) and not in_text("कुल 4,69,765.06", 469764.0612)
    assert unsupported_numbers("कुल 4,69,765.06", 469764.0612, "?") == ["4,69,765.06"]


def test_lakh_edges():
    assert in_lakh(99999.99, "hi") == "" and in_lakh(1e5, "hi") == "1.00 लाख"
    assert in_lakh(9999999, "bn") == "1.00 কোটি" and in_lakh(5e6, "en") == ""


def test_hindi_answer_and_table_show_lakh(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("Region,Sales\nWest,2297200.86\nEast,5\n")
    a, _ = agent(code(GOOD), {"answer": "West में 2,297,200.86 की बिक्री हुई।"})
    out = a.ask(f, "किस region में सबसे ज़्यादा बिक्री?")
    assert out["answer"] == "West में 22,97,200.86 (22.97 लाख) की बिक्री हुई।"
    assert "22,97,200.86 (22.97 लाख)" in cli._table(out["result"], language="hi")
    assert "लाख" not in cli._table(out["result"])


# --- Excel sheets and the chat command -----------------------------------------------------------

@pytest.fixture
def book(tmp_path):
    f = tmp_path / "two sheets.xlsx"
    with pd.ExcelWriter(f) as w:
        pd.DataFrame({"Region": ["West"], "Sales": [1.5]}).to_excel(w, sheet_name="Year 1", index=False)
        pd.DataFrame({"Region": ["West"], "Sales": [7.5]}).to_excel(w, sheet_name="Year 2", index=False)
    return f


def test_sheet_choice(book, csv_file, monkeypatch, capsys):
    assert list_sheets(book).result == ["Year 1", "Year 2"] and list_sheets(csv_file).result == []
    assert cli._choose_sheet(str(book), "Year 2") == "Year 2" and cli._choose_sheet(str(book), "2") == "Year 2"
    assert cli._choose_sheet(str(book), None) == "Year 1" and "--sheet" in capsys.readouterr().err
    replies = iter(["9", "2"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda *a: next(replies))
    assert cli._choose_sheet(str(book), None) == "Year 2"


def test_chat_command(book, monkeypatch, capsys):
    a, llm = agent(code(WEST), {"answer": "West sold 7.5."},
                   code(WEST, full_question="Sales of the West?"), {"answer": "West sold 7.5."})
    monkeypatch.setattr(cli, "_open_agent", lambda args: (a, a.store))
    lines = iter(["Sales?", "And West?", "/code", "/what", "/new", "/exit"])
    monkeypatch.setattr("builtins.input", lambda *x: next(lines))
    assert cli.main(["chat", str(book), "--sheet", "2", "--session", "abc"]) == 0
    text = capsys.readouterr().out
    assert "Session abc" in text and "understood as: Sales of the West?" in text and WEST in text
    assert len(a.history("abc")) == 2
