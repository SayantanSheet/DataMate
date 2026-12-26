"""Filters of a conversation: read from the code, kept, replaced or removed. No LLM anywhere."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from datamate.agent import Agent
from datamate.agent.carry import carry, restore, scope_line
from datamate.agent.filters import read
from datamate.sandbox.ast_check import check_code
from datamate.store import MemoryStore

from .test_agent import FakeLLM, code

TYPES = {"Order Date": "date", "Region": "text", "Category": "text", "Sub-Category": "text",
         "Segment": "text", "City": "text", "Customer": "text", "Sales": "number", "Discount": "number", "Units": "integer"}
VALUES = {"Region": ["West", "East", "South", "Central"], "Category": ["Technology", "Furniture"],
          "Sub-Category": ["Phones", "Chairs"], "Segment": ["Consumer", "Corporate"], "City": ["Pune", "Agra"]}
PROFILE = {"columns": [{"name": n, "type": t, **({"values": dict.fromkeys(VALUES[n], 1)} if n in VALUES else {})}
                       for n, t in TYPES.items()]}
Y = "df['Order Date'].dt.year == "
SUM = "result = d['Sales'].sum()"


def where(*conditions):
    return f"d = df[{' & '.join(f'({c})' for c in conditions)}]\n{SUM}" if conditions else "result = df['Sales'].sum()"


def keys(text):
    return {(f.column, f.part, *sorted(f.values)) for f in read(text, TYPES).filters}


# --- reading filters from code --------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    (where(Y + "2017", "df['Region'] == 'West'"), {("Order Date", "year", "2017"), ("Region", "value", "west")}),
    ("m = df['Region'].str.lower() == 'west'\nresult = df.loc[m, 'Sales'].sum()", {("Region", "value", "west")}),
    ("df['Y'] = df['Order Date'].dt.year\nresult = df[df['Y'] == 2017]", {("Order Date", "year", "2017")}),
    ("result = df.assign(Y=lambda x: x['Order Date'].dt.year)[lambda x: x['Y'] == 2017]",
     {("Order Date", "year", "2017")}),
    ("a = df[df['Region'] == 'West']\nb = a[a['Segment'].isin(['Consumer'])]\nresult = b['Sales'].sum()",
     {("Region", "value", "west"), ("Segment", "value", "consumer")}),
    # whole months of one year are a year and a month filter, however they are written
    (where("df['Order Date'] >= '2017-01-01'", "df['Order Date'] < '2017-04-01'"),
     {("Order Date", "year", "2017"), ("Order Date", "month", "1", "2", "3")}),
    ("d = df[df['Order Date'] >= pd.Timestamp(2017, 6, 1)]\nd = d[d['Order Date'] <= '2017-06-30']\n" + SUM,
     {("Order Date", "year", "2017"), ("Order Date", "month", "6")}),
    (where("df['Order Date'].between('2017-01-01', '2017-12-31')"), {("Order Date", "year", "2017")}),
    (where("df['Order Date'].dt.to_period('Q') == '2017Q2'"),
     {("Order Date", "year", "2017"), ("Order Date", "month", "4", "5", "6")}),
    ("a = df[df['Order Date'].dt.year == 2016]\nb = df[df['Order Date'].dt.year == 2017]\nresult = len(a) - len(b)",
     {("Order Date", "year", "2016", "2017")}),
    # not filters of the user
    ("result = (df['Region'] == 'West').mean() * 100", set()),
    ("result = df[df['Discount'].notna()]['Discount'].mean()", set()),
    ("result = df[df['Sales'] > 0]['Sales'].mean()", set()),
    ("g = df.groupby('Region')['Sales'].sum().reset_index()\nresult = g[g['Sales'] > 500]", set()),
    ("g = df.groupby('City', as_index=False)['Units'].sum()\nresult = g[g['Units'] > 50]", set()),
    ("g = df.groupby('Region')['Sales'].sum()\nresult = g.loc[g.idxmax()]", set()),
    ("result = (", set()),
])
def test_read_filters(text, expected):
    assert keys(text) == expected


def test_a_filter_on_filled_cells_counts_if_nothing_else_uses_the_column():
    f, = read("result = len(df[df['Customer'].notna()])", TYPES).filters
    assert f.column == "Customer" and f.source == "df['Customer'].notna()"


def test_unclear_filters_are_not_repeated_blindly():
    halves = "a = df[df['Discount'] <= 0.2]\nb = df[df['Discount'] >= 0.5]\nresult = len(a) / len(b)"
    assert [f.source for f in read(halves, TYPES).filters] == [""]
    loop = "result = {}\nfor y in (1, 2):\n    result[y] = len(df[df['Discount'] == y])"
    assert [f.source for f in read(loop, TYPES).filters] == [""]


# --- carry forward, replace, remove ----------------------------------------------------------------

OLD = where(Y + "2017", "df['Region'] == 'West'")
OLD_Q = {"en": "Sales in the West in 2017?", "hi": "2017 में West region की बिक्री कितनी थी?",
         "bn": "২০১৭ সালে West region-এ বিক্রি কত?"}


def follow(question, new, *, old=OLD, lang="en", full="", **previous):
    q = previous.pop("full_question", OLD_Q[lang])
    return carry(new, question, full or question, PROFILE, {"question": q, "full_question": q, "code": old, **previous})


def kept(c):
    return {(f.column, f.part) for f in c.restored}


@pytest.mark.parametrize("lang,question", [
    ("en", "Now only for Technology."), ("en", "What about Technology?"), ("en", "Technology?"),
    ("hi", "अब सिर्फ़ Technology category के लिए बताइए।"), ("hi", "और Technology में?"),
    ("bn", "শুধু Technology category-এর জন্য কত?"), ("bn", "আর Technology-তে?"),
])
def test_missing_filters_are_put_back(lang, question):
    c = follow(question, where("df['Category'] == 'Technology'"), lang=lang)
    assert kept(c) == {("Order Date", "year"), ("Region", "value")} and not c.problems and not c.removed
    assert keys(c.code) == {("Order Date", "year", "2017"), ("Region", "value", "west"),
                            ("Category", "value", "technology")}
    assert check_code(c.code) == []


@pytest.mark.parametrize("lang,question", [("en", "And in 2016?"), ("hi", "और 2016 में?"), ("hi", "और २०१६ में?"),
                                           ("bn", "আর ২০১৬ সালে?")])
def test_a_new_year_replaces_the_old_one(lang, question):
    c = follow(question, where(Y + "2016"), lang=lang)                    # the model lost the region
    assert kept(c) == {("Region", "value")}
    assert keys(c.code) == {("Order Date", "year", "2016"), ("Region", "value", "west")}
    both = follow(question, where("df['Order Date'].dt.year.isin([2016, 2017])", "df['Region'] == 'West'"), lang=lang)
    assert "not both" in both.problems[0]
    old = follow(question, OLD, lang=lang)                                # still 2017
    assert "2016" in old.problems[0]


@pytest.mark.parametrize("lang,question", [("en", "And in the East?"), ("hi", "और East में?"), ("bn", "আর East-এ?")])
def test_a_new_region_replaces_the_old_one(lang, question):
    c = follow(question, where("df['Region'] == 'East'"), lang=lang)
    assert kept(c) == {("Order Date", "year")} and not c.problems
    forgot = follow(question, where(Y + "2017"), lang=lang)               # neither West nor East
    assert not forgot.restored and "East" in forgot.problems[0]           # West must not come back


def test_comparing_keeps_both_values():
    two = where("df['Order Date'].dt.year.isin([2016, 2017])", "df['Region'] == 'West'")
    assert follow("And compared with 2016?", two).problems == []
    assert follow("How did it change from 2016 to 2017?", two).problems == []


@pytest.mark.parametrize("lang,question", [
    ("en", "And for all years?"), ("en", "Now ignore the year."), ("en", "And over the years?"),
    ("hi", "और सभी सालों के लिए?"), ("hi", "अब साल हटा दीजिए।"), ("bn", "আর সব বছরের জন্য?"), ("bn", "এবার বছর বাদ দিয়ে?")])
def test_the_year_is_removed_and_the_region_stays(lang, question):
    c = follow(question, where(), lang=lang)
    assert [f.part for f in c.removed] == ["year"] and kept(c) == {("Region", "value")} and not c.new_topic
    still = follow(question, OLD, lang=lang)
    assert "asked to remove" in still.problems[0]


@pytest.mark.parametrize("lang,question", [
    ("en", "And for all regions?"), ("en", "Now ignore the region."), ("en", "Not just the West, please."),
    ("en", "And regardless of region?"), ("hi", "और सभी regions के लिए?"), ("hi", "अब region को हटाकर बताइए।"),
    ("hi", "और सभी क्षेत्रों में?"), ("bn", "আর সব অঞ্চলের জন্য?"), ("bn", "এবার region বাদ দিয়ে বলুন।")])
def test_the_region_is_removed_and_the_year_stays(lang, question):
    c = follow(question, where(), lang=lang)
    assert [f.column for f in c.removed] == ["Region"] and kept(c) == {("Order Date", "year")}


@pytest.mark.parametrize("lang,question", [("en", "And overall?"), ("en", "Now for the whole dataset."),
                                           ("hi", "और कुल मिलाकर?"), ("bn", "আর সব মিলিয়ে?")])
def test_overall_removes_everything(lang, question):
    c = follow(question, where(), lang=lang)
    assert len(c.removed) == 2 and not c.restored and not c.new_topic and not c.problems
    assert "overall" in follow(question, OLD, lang=lang).problems[0]
    only_year = follow("And overall, for all years?", where())       # the named one goes, not the others
    assert [f.part for f in only_year.removed] == ["year"] and kept(only_year) == {("Region", "value")}


def test_all_sub_categories_does_not_touch_the_category():
    old = where("df['Category'] == 'Furniture'", "df['Sub-Category'] == 'Chairs'")
    c = follow("And all sub-categories?", where(), old=old, full_question="Sales of Chairs in Furniture?")
    assert [f.column for f in c.removed] == ["Sub-Category"] and kept(c) == {("Category", "value")}


def test_months_and_years_are_separate():
    old = where("df['Order Date'] >= '2017-01-01'", "df['Order Date'] < '2017-04-01'")
    q = {"full_question": "Sales from January to March 2017?"}
    assert keys(follow("And in 2016?", where(Y + "2016"), old=old, **q).code) == {
        ("Order Date", "year", "2016"), ("Order Date", "month", "1", "2", "3")}
    assert keys(follow("And from April to June?", where("df['Order Date'].dt.month.between(4, 6)"), old=old, **q).code) \
        == {("Order Date", "year", "2017"), ("Order Date", "month", "4", "5", "6")}
    c = follow("And for the whole year?", where(Y + "2017"), old=old, **q)
    assert [f.part for f in c.removed] == ["month"] and not c.restored
    assert "the months" in follow("And in May?", where(Y + "2017"), old=old, **q).problems[0]


def test_other_kinds_of_filters_are_kept():
    for condition in ("df['Discount'] > 0.3", "df['City'].str.contains('Pun')", "~(df['Region'] == 'West')",
                      "(df['City'] == 'Pune') | (df['City'] == 'Agra')", "df['Customer'].notna()",
                      "df['Order Date'] >= df['Order Date'].max() - pd.DateOffset(months=3)",
                      "df['Order Date'].between('2017-01-15', '2017-02-20')"):
        c = follow("And only for Consumer?", where("df['Segment'] == 'Consumer'"), old=where(condition),
                   full_question="Sales?")
        assert len(c.restored) == 1 and condition.strip("~()")[:12] in c.code and check_code(c.code) == [], condition


def test_grouping_by_the_filter_column_replaces_the_filter():
    c = follow("And by region?", "result = df.groupby('Region')['Sales'].sum()")
    assert [f.column for f in c.removed] == ["Region"] and kept(c) == {("Order Date", "year")}
    c = follow("And by month?", "result = df.groupby(df['Order Date'].dt.month)['Sales'].sum()")
    assert kept(c) == {("Order Date", "year"), ("Region", "value")}


def test_a_new_topic_starts_without_filters_and_says_so():
    q = "What are the total sales of the Phones sub-category?"
    c = follow(q, where("df['Sub-Category'] == 'Phones'"))
    assert c.new_topic and not c.restored and not c.problems and len(c.removed) == 2
    line = scope_line(c.removed, c.lost, c.new_topic, "en")
    assert line == "\nRead as a new question: the earlier filter on Order Date, Region was not kept."


def test_a_value_picked_from_a_summary_counts_as_a_filter():
    by_year = "t = df.groupby(df['Order Date'].dt.year)['Sales'].sum()\nresult = t.loc[{}]"
    q = {"full_question": "Sales in 2017?"}
    c = follow("Only Consumer?", where("df['Segment'] == 'Consumer'"), old=by_year.format(2017), **q)
    assert kept(c) == {("Order Date", "year")}
    assert not follow("And in 2016?", by_year.format(2016), old=where(Y + "2017"), **q).restored


TOP = "result = df{}.groupby('City')['Sales'].sum().nlargest({})"


def test_top_n_is_kept_replaced_or_removed():
    def ask(question, new, **kw):
        return follow(question, new, old=TOP.format("", 3), full_question="Top 3 cities by sales?", **kw)
    west = "[df['Region'] == 'West']"
    assert ask("Only in the West?", TOP.format(west, 3)).top == 3
    lost = ask("Only in the West?", f"result = df{west}.groupby('City')['Sales'].sum()")
    assert lost.top == 3 and "asked for 3" in lost.problems[0]
    assert ask("And the top 5?", TOP.format("", 5)).top == 5
    assert ask("And for all cities?", "result = df.groupby('City')['Sales'].sum()").top == 0
    assert ask("Which one is the worst of them?", "s = df.groupby('City')['Sales'].sum()\nresult = s.idxmin()").top == 0
    later = follow("Only in 2017?", TOP.format(f"[{Y}2017]", 3), old=TOP.format(west, 3),
                   full_question="Only in the West?", top=3)
    assert later.top == 3                    # remembered over several turns


def test_a_put_back_line_can_not_hide_code():
    old = "result = df[df['Region'] == 'a\\nimport os']"
    line = restore("result = 1", read(old, TYPES).filters)
    assert len(line.splitlines()) == 2 and check_code(line) == []


@pytest.mark.parametrize("lang,removed,lost", [
    ("en", "This covers all years, every value of Region.", "the earlier filter on Region is not applied"),
    ("hi", "इसमें सभी साल, Region के सभी मान शामिल हैं।", "Region का पिछला फ़िल्टर यहाँ लागू नहीं है"),
    ("bn", "এতে সব বছর, Region-এর সব মান ধরা হয়েছে।", "Region-এর আগের ফিল্টার এখানে প্রয়োগ হয়নি")])
def test_the_answer_names_what_was_dropped(lang, removed, lost):
    fs = read(OLD, TYPES).filters
    assert scope_line(fs, [], False, lang) == "\n" + removed and lost in scope_line([], fs[1:], False, lang)
    assert scope_line([], [], False, lang) == ""


# --- the whole agent, with the real sandbox: the two DEV failures ------------------------------------

@pytest.fixture
def shop(tmp_path):
    f = tmp_path / "shop.csv"
    f.write_text("Order Date,Region,Category,Segment,Sales\n"
                 "2016-02-01,East,Technology,Consumer,70\n2016-03-01,West,Technology,Corporate,50\n"
                 "2016-04-01,West,Furniture,Consumer,90\n2017-02-01,West,Technology,Consumer,300\n"
                 "2017-03-01,East,Furniture,Corporate,20\n2017-04-01,East,Technology,Corporate,40\n")
    return f


def agent(*replies):
    llm = FakeLLM(*replies)
    return Agent(llm, MemoryStore(), checkpointer=InMemorySaver()), llm


BEST = "g = {}.groupby('Region', as_index=False)['Sales'].sum()\nresult = g.loc[[g['Sales'].idxmax()]]"


def test_f04_3_the_year_survives_the_third_turn(shop):
    a, llm = agent(code(BEST.format("df[df['Order Date'].dt.year == 2017]")), {"answer": "West में 300 बिक्री।"},
                   code(BEST.format("df[df['Order Date'].dt.year == 2016]")), {"answer": "West में 140 बिक्री।"},
                   code(BEST.format("df[df['Category'] == 'Technology']")), {"answer": "2016 में East आगे, 70 बिक्री।"})
    a.ask(shop, "2017 में किस region में सबसे ज़्यादा बिक्री हुई?", session="s")
    a.ask(shop, "और 2016 में?", session="s")
    out = a.ask(shop, "अब सिर्फ़ Technology category के लिए बताइए।", session="s")
    assert out["result"]["rows"] == [["East", 70]]                    # over all years it would be West, 350
    assert out["carried"] == ["Order Date: 2016"] and out["filters"] == ["Order Date: 2016", "Category: Technology"]
    assert "Order Date: 2016" in out["full_question"] and "Order Date: 2016" in llm.prompts[-1][-1]["content"]
    assert out["attempts"][0]["code"].startswith("df = df[") and len(out["attempts"]) == 1


def test_f05_2_the_year_survives_a_new_condition(shop):
    a, _ = agent(code("result = df.loc[df['Order Date'].dt.year == 2017, 'Sales'].sum()"), {"answer": "মোট বিক্রি 360।"},
                 code("result = df.loc[df['Segment'].str.lower() == 'consumer', 'Sales'].sum()",
                      full_question="শুধু Consumer segment-এর জন্য মোট বিক্রি কত?"), {"answer": "মোট বিক্রি 300।"})
    a.ask(shop, "২০১৭ সালে মোট বিক্রি কত?", session="s")
    out = a.ask(shop, "শুধু Consumer segment-এর জন্য কত?", session="s")
    assert out["result"] == 300 and out["carried"] == ["Order Date: 2017"]
    assert a.history("s")[-1]["code"].startswith("df = df[")          # the next turn builds on it


def test_the_model_gets_one_chance_and_the_answer_stays_honest(shop):
    first = [code("result = df.loc[df['Order Date'].dt.year == 2017, 'Sales'].sum()"), {"answer": "360."}]
    everything = code("result = df['Sales'].sum()")
    a, llm = agent(*first, everything, code("result = df.loc[df['Order Date'].dt.year == 2016, 'Sales'].sum()"),
                   {"answer": "210."})
    a.ask(shop, "Sales in 2017?", session="s")
    out = a.ask(shop, "And in 2016?", session="s")
    assert [x["status"] for x in out["attempts"]] == ["filters", "ok"] and out["result"] == 210
    assert "2016" in llm.prompts[3][-1]["content"]
    a, _ = agent(*first, everything, {"answer": "570 in total."})
    a.ask(shop, "Sales in 2017?", session="s")
    assert a.ask(shop, "And for all years?", session="s")["answer"] == "570 in total.\nThis covers all years."


def test_a_kept_filter_that_leaves_nothing_is_given_up_openly(shop):
    a, _ = agent(code("result = df.loc[df['Region'] == 'West', 'Sales'].sum()"), {"answer": "440."},
                 code("result = df[df['Sales'] == 20]"), code("result = df[df['Sales'] == 20]"), {"answer": "One order, 20: East, Furniture, Corporate."})
    a.ask(shop, "Sales in the West?", session="s")
    out = a.ask(shop, "Only the order of 20?", session="s")
    assert [x["status"] for x in out["attempts"]] == ["bad_result", "ok"] and out["carried"] == []
    assert out["answer"].endswith("Please note: the earlier filter on Region is not applied here.")


def test_f03_2_all_top_names_are_in_the_sentence(shop):
    top = "result = df.groupby('Region', as_index=False)['Sales'].sum().sort_values('Sales', ascending=False).head(2)"
    a, llm = agent(code(top), {"answer": "West 440, East 130."}, code(top + "\n"), {"answer": "West leads with 440."},
                   {"answer": "West 440 and East 130."})
    a.ask(shop, "Top 2 regions by sales?", session="s")
    out = a.ask(shop, "And now again?", session="s")
    assert out["answer"] == "West 440 and East 130." and "East" in llm.prompts[4][-1]["content"]
    assert out["full_question"] == "And now again? (top 2)"


# --- a repaired program is treated like any other generated code --------------------------------------

def test_repaired_code_passes_the_same_ast_check_and_sandbox(shop, monkeypatch):
    from datamate.agent import graph
    from datamate.sandbox import run_code
    checked, ran = [], []
    monkeypatch.setattr(graph, "check_code", lambda c: checked.append(c) or check_code(c))
    llm = FakeLLM(code("result = df.loc[df['Order Date'].dt.year == 2017, 'Sales'].sum()"), {"answer": "360."},
                  code("result = df.loc[df['Segment'] == 'Consumer', 'Sales'].sum()"), {"answer": "300."})
    a = Agent(llm, MemoryStore(), checkpointer=InMemorySaver(),
              run=lambda path, c, **kw: ran.append(c) or run_code(path, c, **kw))
    a.ask(shop, "Sales in 2017?", session="s")
    out = a.ask(shop, "Only Consumer?", session="s")
    assert out["carried"] and ran[-1].startswith("df = df[") and ran[-1] == checked[-1] == out["attempts"][-1]["code"]


def test_a_put_back_line_that_the_ast_check_refuses_never_runs(shop, monkeypatch):
    from datamate.agent import carry as carrying
    from datamate.sandbox import run_code
    evil = "df = df[().__class__.__bases__[0].__subclasses__()]\n"
    monkeypatch.setattr(carrying, "restore", lambda c, filters: evil + c)
    ran = []
    llm = FakeLLM(code("result = df.loc[df['Order Date'].dt.year == 2017, 'Sales'].sum()"), {"answer": "360."},
                  code("result = df.loc[df['Segment'] == 'Consumer', 'Sales'].sum()"), {"answer": "460."})
    a = Agent(llm, MemoryStore(), checkpointer=InMemorySaver(),
              run=lambda path, c, **kw: ran.append(c) or run_code(path, c, **kw))
    a.ask(shop, "Sales in 2017?", session="s")
    out = a.ask(shop, "Only Consumer?", session="s")
    assert not any("__class__" in c for c in ran) and out["carried"] == []
    assert "earlier filter on Order Date is not applied" in out["answer"]      # and the user is told
    assert run_code(shop, evil + "result = 1").status == "blocked"             # the sandbox entry checks again
