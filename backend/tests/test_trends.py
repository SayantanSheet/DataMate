"""Rose, fell, highest, lowest: the words come from facts computed from the table."""

import pytest

from datamate.agent.indian import add_lakh
from datamate.agent.numbers import unsupported_numbers
from datamate.agent.trends import fix_trend, read_series

MONEY = [78193.55, 77601.74, 88088.12, 99181.25, 94071.72, 86714.12, 97917.2, 91188.71, 98991.49, 107347.27,
         102369.82, 105845.02]
YEAR = {"type": "table", "columns": ["Month", "Revenue_INR"], "total_rows": 12,
        "rows": [[f"2025-{m:02}", v] for m, v in enumerate(MONEY, 1)]}
ASKED = "How did revenue develop month by month in 2025?"
# the real answer: every number is right, but May (99,181.25 -> 94,071.72) is missing
MODEL = ("Revenue in 2025 rose from 78,193.55\u202fINR in January to 107,347.27\u202fINR in October, ending the year at "
         "105,845.02\u202fINR. It generally increased month by month with some dips in February, June, August and November.")


def table(columns, *rows, total=None):
    return {"type": "table", "columns": columns, "rows": [list(r) for r in rows], "total_rows": total or len(rows)}


def test_the_missing_dip_in_may():
    assert unsupported_numbers(MODEL, YEAR, ASKED) == []          # the number lock can't see it
    got = fix_trend(MODEL, ASKED, YEAR, None, "en")
    assert "It fell in February, May, June, August and November, each compared with the month before." in got
    assert "rose from 78,193.55 in January 2025 to 105,845.02 in December 2025" in got
    assert "highest value was 107,347.27 in October 2025, the lowest 77,601.74 in February 2025" in got
    assert "dips" not in got and unsupported_numbers(got, YEAR, ASKED) == []


@pytest.mark.parametrize("language,answer,falls", [
    ("hi", "फ़रवरी, जून, अगस्त और नवंबर में गिरावट आई।", "फ़रवरी, मई, जून, अगस्त और नवंबर"),
    ("bn", "ফেব্রুয়ারি, জুন, আগস্ট ও নভেম্বরে আয় কমেছে।", "ফেব্রুয়ারি, মে, জুন, আগস্ট ও নভেম্বর"),
])
def test_other_languages(language, answer, falls):
    got = fix_trend(answer, "?", YEAR, None, language)
    assert falls in got and answer not in got
    assert unsupported_numbers(add_lakh(got, YEAR, language), YEAR, "2025") == []


@pytest.mark.parametrize("answer", [
    "October 2025 had the highest revenue, 107,347.27.", "Revenue was lowest in February.", "It peaked in October.",
    "The highest was in October and the lowest in February.", "The table shows the revenue of each month.",
])
def test_true_claims_stay(answer):
    assert fix_trend(answer, "?", YEAR, None, "en") == answer


@pytest.mark.parametrize("answer", [
    "May 2025 had the highest revenue.", "The highest was in February and the lowest in October.",
    "Revenue rose every month.", "The trend is steady.", "It fell in May.",
])
def test_unproven_claims_go(answer):
    got = fix_trend(answer, "Which month was best?", YEAR, None, "en")
    assert answer not in got and got.startswith("The highest value was 107,347.27 in October 2025")


def test_only_the_wrong_sentence_goes():
    got = fix_trend("Here are the 12 months. The best was May.", "?", YEAR, None, "en")
    assert got.startswith("Here are the 12 months.\nRevenue INR rose")


def test_order_of_the_rows_and_kinds_of_periods():
    years = table(["Year", "Sales"], (2016, 5), (2014, 9), (2015, 4))
    assert "Sales fell from 9 in 2014 to 5 in 2016" in fix_trend("Sales rose.", "?", years, None, "en")
    quarters = table(["Quarter", "Sales"], ("2015Q3", 1), ("2015Q4", 3), ("2016Q1", 2))
    assert "It fell in Q1 2016, each" in fix_trend("Sales rose.", "?", quarters, None, "en")
    days = table(["Date", "Sales"], ("2015-03-07", 1.0), ("2015-03-08", 3.0), ("2015-03-09", 2.0))
    assert "It fell on 9 March" in fix_trend("Sales rose.", "?", days, None, "en")
    split = table(["Year", "Month", "Sales"], (2015, 12, 5), (2016, 1, 4), (2016, 2, 6))
    assert "It fell in January 2016" in fix_trend("Sales rose.", "?", split, None, "en")


def test_two_periods_have_one_direction():
    two = table(["Year", "Sales"], (2016, 10), (2017, 15))
    assert fix_trend("Sales rose to 15.", "?", two, None, "en") == "Sales rose to 15."
    assert fix_trend("Sales fell to 15.", "?", two, None, "en") == "Sales rose from 10 in 2016 to 15 in 2017."


def test_one_series_per_group():
    two = table(["Year", "City", "Sales"], (2016, "A", 1), (2016, "B", 5), (2017, "A", 2), (2017, "B", 4))
    got = fix_trend("Both cities grew.", "?", two, None, "en")
    assert got == "A rose from 1 in 2016 to 2 in 2017.\nB fell from 5 in 2016 to 4 in 2017."


def test_a_gap_or_a_ranking_is_not_a_course():
    gap = table(["Month", "Sales"], ("2015-01", 3), ("2015-02", 5), ("2015-06", 4))
    got = fix_trend("Sales rose.", "?", gap, None, "en")
    assert "highest value was 5 in February 2015" in got and "month before" not in got
    top = table(["Month", "Sales"], ("2015-11", 9), ("2015-12", 8), ("2015-03", 7))
    fine = "The highest sales were in November 2015."
    assert fix_trend(fine, "?", top, None, "en") == fine
    assert fix_trend("Sales fell.", "?", top, None, "en") == \
        "The highest value was 9 in November 2015, the lowest 7 in March 2015."


def test_a_claim_is_about_its_own_column():
    growth = table(["Year", "Sales", "Growth_percent"], (2015, 100, None), (2016, 130, 30.0), (2017, 140, 7.69),
                   (2018, 154, 10.0))
    fine = "2016 had the highest growth, 30%."
    assert fix_trend(fine, "?", growth, None, "en") == fine
    got = fix_trend("2017 had the highest growth, 7.69%.", "which year grew most?", growth, None, "en")
    assert got.startswith("The highest value was 30.00 in 2016")


@pytest.mark.parametrize("result", [
    42, {"a": 1}, table(["City", "Sales"], ("A", 1), ("B", 2)), table(["Month", "Sales"], ("2015-11", 9)),
    table(["Customer", "Last order", "Sales"], ("A", "2015-01-01", 9), ("B", "2015-02-01", 7)),
    table(["Month", "Best city", "Sales"], ("2015-01", "A", 9), ("2015-02", "B", 7)),
])
def test_other_results_are_left_alone(result):
    assert read_series(result, None, "en") is None
    assert fix_trend("A is highest and it rose.", "?", result, None, "en") == "A is highest and it rose."


def test_a_cut_table_proves_nothing():
    cut = table(["Date", "Sales"], ("2015-01-01", 1), ("2015-01-02", 2), total=900)
    assert fix_trend("There are 900 days. Sales rose.", "?", cut, None, "en") == "There are 900 days."


def test_a_long_list_of_falls_is_counted():
    days = table(["Date", "Sales"], *((f"2015-01-{d:02}", 100 - d) for d in range(1, 21)))
    assert "It fell 19 of 19 times compared with the day before." in fix_trend("It rose.", "?", days, None, "en")


def test_ties_name_no_single_period():
    tie = table(["Year", "Sales"], (2015, 5), (2016, 1), (2017, 5))
    got = fix_trend("2015 had the highest sales.", "?", tie, None, "en")
    assert "highest" not in got and "was the same at both ends" in got
