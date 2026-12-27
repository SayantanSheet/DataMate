"""Chart proposals are checked by code, and only the result table is drawn."""

import json
import shutil

import pytest

from datamate.agent.calendar_order import in_calendar_order
from datamate.agent.charts import build_figure, check_chart, compact, save_png


def table(columns, *rows, total=None):
    return {"type": "table", "columns": columns, "rows": [list(r) for r in rows], "total_rows": total or len(rows)}


def spec(kind="bar", x="Region", y="Sales", color=None):
    return {"type": kind, "x": x, "y": y, "color": color}


REGIONS = table(["Region", "Sales"], ("West", 300.5), ("East", 200.0), ("South", -20.0))
MONTHS = table(["month", "Sales"], ("2017-03", 3.0), ("2017-01", 1.0), ("2017-02", 2.0))
LONG = table(["month", "Region", "Sales"], *[(m, r, 1.0 + m) for m in range(1, 5) for r in ("East", "West")])


@pytest.mark.parametrize("proposal,result", [
    (spec(), REGIONS), (spec("line", "month"), MONTHS), (spec("line", "month", color="Region"), LONG),
    (spec("bar", "month", color="Region"), LONG),
    (spec(), {"best": "West", "all": REGIONS}),                                   # a table inside a dict
    (spec("scatter", "a", "b"), table(["a", "b"], *[(i / 2, i * 1.5) for i in range(6)])),
])
def test_good_proposals(proposal, result):
    clean, why = check_chart(proposal, result)
    assert clean == proposal, why


@pytest.mark.parametrize("proposal,result,why", [
    (None, REGIONS, ""), ("null", REGIONS, ""), ([1], REGIONS, "not an object"),
    (spec("pie"), REGIONS, "unknown chart type"), (spec(x="Country"), REGIONS, "no result table"),
    (spec(y="Region", x="Sales"), REGIONS, "not a number"), (spec(x="Sales"), REGIONS, "different column"),
    (spec(x=["Region"]), REGIONS, "different column"),
    (spec(), 5.0, "no result table"), (spec(), {"Region": "West", "Sales": 5}, "no result table"),
    (spec(), table(["Region", "Sales"], ("West", 1.0)), "one row"),
    (spec(), table(["Region", "Sales"], ("W", 1.0), ("E", 2.0), total=500), "too long"),
    (spec(), table(["Region", "Sales"], *[(f"r{i}", 1.0) for i in range(26)]), "26 bars"),
    (spec(), table(["Region", "Sales"], ("W", 1.0), ("W", 2.0)), "repeated"),
    (spec(), table(["Region", "Sales"], (None, 1.0), ("W", 2.0)), "empty"),
    (spec(), table(["Region", "Sales"], ("E", None), ("W", 2.0)), "not a number"),
    (spec("line"), REGIONS, "ordered"), (spec("scatter"), REGIONS, "not a number"),
    (spec(y="Customer ID"), table(["Region", "Customer ID"], ("W", 1), ("E", 2)), "identifier"),
    (spec("line", "m", color="g"), table(["m", "g", "Sales"], *[(m, f"g{g}", 1.0) for m in range(3) for g in range(9)]),
     "too many"),
])
def test_bad_proposals_are_dropped(proposal, result, why):
    clean, reason = check_chart(proposal, result)
    assert clean is None and why in reason


def drawn(figure):
    return [v for t in figure["data"] for axis in ("x", "y") for v in t[axis]]


def test_every_drawn_value_comes_from_the_table():
    fig = build_figure(spec(), REGIONS, "Sales?")
    assert fig["data"][0]["y"] == [300.5, 200.0, -20.0]
    assert fig["layout"]["xaxis"]["ticktext"] == ["West", "East", "South"]
    line = build_figure(spec("line", "month"), MONTHS)
    assert line["data"][0]["x"] == ["2017-01", "2017-02", "2017-03"] and line["data"][0]["y"] == [1.0, 2.0, 3.0]
    two = build_figure(spec("line", "month", color="Region"), LONG)
    assert [t["name"] for t in two["data"]] == ["East", "West"] and two["layout"]["showlegend"]
    assert not fig["layout"]["showlegend"]
    json.dumps(fig, allow_nan=False)


def test_a_colour_belongs_to_a_name_and_not_to_its_rank():
    turned = {**LONG, "rows": LONG["rows"][::-1]}
    paint = [{t["name"]: t["line"]["color"] for t in build_figure(spec("line", "month", color="Region"), r)["data"]}
             for r in (LONG, turned)]
    assert paint[0] == paint[1]


def test_cell_text_cannot_add_markup():
    evil = '<a href="javascript:alert(1)">x</a>'
    fig = build_figure(spec(), table(["Region", "Sales"], (evil, 2.0), ("W", 1.0)), evil)
    assert "<a" not in json.dumps(fig) and "&lt;a" in fig["layout"]["yaxis"]["ticktext"][0]


def test_long_names_get_horizontal_bars():
    fig = build_figure(spec(), table(["Region", "Sales"], ("A very long product name", 1.0), ("B", 2.0)))
    assert fig["data"][0]["orientation"] == "h" and fig["layout"]["yaxis"]["autorange"] == "reversed"


@pytest.mark.parametrize("value,percent,text", [
    (457687.63, False, "457.7k"), (2297200.8, False, "2.3M"), (-17725.4, False, "-17.7k"), (5009, False, "5,009"),
    (0.044, False, "0.04"), (17.934, True, "17.9%")])
def test_compact(value, percent, text):
    assert compact(value, percent) == text


@pytest.mark.skipif(not shutil.which("google-chrome") and not shutil.which("chromium"), reason="needs Chrome")
def test_png(tmp_path):
    f = tmp_path / "charts" / "a.png"
    assert save_png(build_figure(spec(), REGIONS, "बिक्री বিক্রি"), f) == ""
    assert f.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_missing_chrome_does_not_break_the_answer(tmp_path, monkeypatch):
    import kaleido

    def no(*a, **k):
        raise RuntimeError("Browser not found")
    monkeypatch.setattr(kaleido, "write_fig_sync", no)
    assert "Browser not found" in save_png(build_figure(spec(), REGIONS), tmp_path / "a.png")


def test_months_are_drawn_and_listed_in_calendar_order():
    by_name = table(["month_name", "Sales"], ("April", 4.0), ("February", 2.0), ("January", 1.0), ("March", 3.0))
    fig = build_figure(spec("line", "month_name"), by_name)
    assert fig["data"][0]["x"] == ["January", "February", "March", "April"] and fig["data"][0]["y"] == [1, 2, 3, 4]
    assert fig["layout"]["xaxis"]["categoryarray"] == ["January", "February", "March", "April"]
    assert [r[1] for r in in_calendar_order({"t": by_name})["t"]["rows"]] == [1, 2, 3, 4]


@pytest.mark.parametrize("names,expected", [
    (["Friday", "Monday", "Sunday"], ["Monday", "Friday", "Sunday"]),
    (["Apr 2017", "Dec 2016", "Jan 2017"], ["Dec 2016", "Jan 2017", "Apr 2017"]),
    (["Q1 2018", "Q2 2017", "Q3 2017"], ["Q2 2017", "Q3 2017", "Q1 2018"]),
    (["November", "April", "June"], ["November", "April", "June"]),       # sorted by value: untouched
    (["April", "Marchand", "Zoe"], ["April", "Marchand", "Zoe"]),          # not only months
    (["April", "Friday", "March"], ["April", "Friday", "March"]),          # mixed kinds
])
def test_calendar_order(names, expected):
    rows = table(["n", "v"], *[(n, 1.0) for n in names])
    assert [r[0] for r in in_calendar_order(rows)["rows"]] == expected


# --- lakh and crore ---------------------------------------------------------------------------------

@pytest.mark.parametrize("language,values,label,tick", [
    ("hi", (725457.8, 391721.9), "7.25 लाख", "8 लाख"), ("bn", (725457.8, 391721.9), "7.25 লাখ", "8 লাখ"),
    ("hi", (45000000.0, 9000000.0), "4.50 करोड़", "5 करोड़"), ("en", (725457.8, 391721.9), "725.5k", None)])
def test_hindi_and_bengali_charts_use_lakh(language, values, label, tick):
    import unicodedata
    fig = build_figure(spec(), table(["Region", "Sales"], ("West", values[0]), ("East", values[1])), "", language)
    axis = fig["layout"]["yaxis"]
    assert unicodedata.normalize("NFC", label) in [unicodedata.normalize("NFC", t) for t in fig["data"][0]["text"]]
    assert fig["data"][0]["y"] == list(values)                      # the values themselves are untouched
    if tick:
        assert unicodedata.normalize("NFC", axis["ticktext"][-1]) == unicodedata.normalize("NFC", tick)
        assert axis["tickvals"][0] == 0 and axis["tickvals"][-1] >= values[0]
        assert not any("k" in t for t in axis["ticktext"])
    else:
        assert "ticktext" not in axis


def test_small_numbers_and_percent_stay_as_they_are():
    small = build_figure(spec(), table(["Region", "Sales"], ("West", 72497.44), ("East", 500.0)), "", "hi")
    assert small["data"][0]["text"] == ["72,497", "500"] and "ticktext" not in small["layout"]["yaxis"]
    loss = build_figure(spec(), table(["Region", "Sales"], ("West", -250000.0), ("East", 500000.0)), "", "hi")
    assert loss["layout"]["yaxis"]["tickvals"][0] <= -250000 and "0" in loss["layout"]["yaxis"]["ticktext"]


def test_hover_text_is_the_exact_value_and_has_no_markup():
    fig = build_figure(spec(), table(["Region", "Sales"], ("<b>West</b>", 725457.8), ("East", 1.0)), "", "hi")
    assert fig["data"][0]["hovertext"][0] == "&lt;b&gt;West&lt;/b&gt;<br>7,25,457.80 (7.25 लाख)"


def test_bars_of_categories_are_sorted_and_periods_are_not():
    fig = build_figure(spec(), table(["Region", "Sales"], ("A", 1.0), ("B", 9.0), ("C", -4.0), ("D", 5.0)), "")
    assert fig["layout"]["xaxis"]["ticktext"] == ["B", "D", "A", "C"] and fig["data"][0]["y"] == [1.0, 9.0, -4.0, 5.0]
    assert fig["data"][0]["x"] == [2, 0, 3, 1]
    for names in (("2017-01", "2017-02", "2017-03"), ("Jan", "Feb", "Mar"), ("First Half 2016", "Second Half 2016", "First Half 2017"),
                  ("18-25", "26-40", "65+"), (2015, 2016, 2017), ("Mon", "Tue", "Wed")):
        fig = build_figure(spec(), table(["Region", "Sales"], *zip(names, (1.0, 9.0, 5.0), strict=True)), "")
        bar = fig["data"][0]
        assert bar["y" if bar["orientation"] == "h" else "x"] == [0, 1, 2], names


def test_bars_leave_room_for_their_labels():
    fig = build_figure(spec(), table(["Region", "Sales"], ("A", 470000.0), ("B", 90000.0)), "", "hi")
    low, high = fig["layout"]["yaxis"]["range"]
    assert low == 0 and high > 470000 * 1.1
    fig = build_figure(spec(), table(["Region", "Sales"], ("A", 0.0), ("B", 0.0)), "")
    assert "range" not in fig["layout"]["yaxis"]
