"""The number lock."""

import pytest

from datamate.agent.numbers import find_numbers, unsupported_numbers

TABLE = {"type": "table", "columns": ["Item", "Profit", "margin_percent"], "total_rows": 3,
         "rows": [["Canon 2200 Copier", 50684.2566, 12.467], ["Tables", -17725.4811, -8.56],
                  ["Paper", 1234567.0, 0.4]]}


@pytest.mark.parametrize("answer", [
    "Canon 2200 Copier made 50,684.26.", "It made 50,684.", "It made 50684.3.", "About 50.7K.",
    "Tables lost 17,725.48.", "Tables: -17,725.48", "Tables: \u221217,725", "A margin of 12.5%.",
    "Paper made 1.23 million.", "Paper made 12.35 lakh.", "Paper made 12,34,567.",
    "लाभ 50,684.26 रहा।", "लाभ ५०,६८४.२६ रहा।", "Paper का लाभ 12.35 लाख रहा।",
    "লাভ ৫০,৬৮৪.২৬।", "Tables में 17,725.48 का नुकसान हुआ।", "All 3 items are shown.",
    "1. Canon\n2. Tables\n3. Paper", "In 2017 it was 50,684.26.", "No numbers here.",
])
def test_supported(answer):
    assert unsupported_numbers(answer, TABLE, "Which made the most profit in 2017?") == []


@pytest.mark.parametrize("answer,bad", [
    ("It made 50,685.26.", "50,685.26"), ("It made 50,684.27.", "50,684.27"),
    ("About 50,000.", "50,000"), ("It made 68,409.74 in total.", "68,409.74"),
    ("In 2016 it was good.", "2016"), ("A margin of 13%.", "13%"),
    ("लाभ ५०,६८५ रहा।", "50,685"), ("Paper made 1.3 million.", "1.3 million"),
    ("Tables made 17,725.48.", "17,725.48"),          # wrong sign: it is a loss
    ("Canon made -50,684.26.", "-50,684.26"),
    ("7. Paper", "7"),
])
def test_unsupported(answer, bad):
    assert unsupported_numbers(answer, TABLE, "Which made the most profit in 2017?") == [bad]


def test_dates_dicts_scalars_and_question_words():
    r = {"period_start": "2017-10-01", "period_end": "2017-12-30", "units": 34}
    assert unsupported_numbers("From 1 October to 30 December 2017: 34 units in 3 months.", r,
                               "पिछले तीन महीनों में?") == []
    assert unsupported_numbers("34 units in 4 months.", r, "last three months?") == ["4"]
    assert unsupported_numbers("The total is 12.5%.", 0.125, "?") == []
    assert unsupported_numbers("The total is 5.", 6, "?") == ["5"]
    assert unsupported_numbers("There are 5.", None, "?") == ["5"]


def test_find_numbers():
    got = [(f.value, f.negative, f.percent) for f in find_numbers("2014-2017, -5%, 1,200.50")]
    assert got == [(2014, False, False), (2017, False, False), (5, True, True), (1200.5, False, False)]
