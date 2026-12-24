"""Label check and the wording of negative changes."""

import pytest

from datamate.agent.labels import asked_count, bad_wording, fix_wording, key_labels, missing_labels


def table(columns, *rows):
    return {"type": "table", "columns": columns, "rows": [list(r) for r in rows], "total_rows": len(rows)}


CATS = table(["Category", "Profit"], ("Technology", 500.0), ("Furniture", 300.0), ("Office Supplies", 100.0))
UNSORTED = table(["Region", "growth"], ("Central", -0.2), ("East", 17.9), ("North", 9.0), ("West", 33.4))


@pytest.mark.parametrize("answer,result,question,missing", [
    ("Technology made the most.", CATS, "Which category made the most?", []),
    ("The first category made the most, 500.", CATS, "Which category made the most?", ["Technology"]),
    ("Furniture made the most, 500.", CATS, "Which category made the most?", ["Technology"]),
    ("टेक्नोलॉजी में सबसे ज़्यादा लाभ हुआ।", CATS, "किस category में?", ["Technology"]),
    ("Technology में सबसे ज़्यादा लाभ हुआ।", CATS, "किस category में?", []),
    ("Technology and Furniture.", CATS, "Top 2 categories?", []),
    ("Technology leads.", CATS, "Top 2 categories?", ["Furniture"]),
    ("Technology leads.", CATS, "शीर्ष दो category?", ["Furniture"]),
    ("Technology leads.", CATS, "Best category in the last 3 months?", []),     # a period, not a count
    ("Technology leads.", CATS, "पिछले तीन महीनों में कौन सी category?", []),
    ("West grew fastest.", UNSORTED, "Which grew fastest?", []),
    ("Central fell.", UNSORTED, "Which fell?", []),
    ("East grew fastest.", UNSORTED, "Which grew fastest?", ["Central"]),       # neither end
    ("It sold 5.", {"best": "Staple-Gun, 5\" XL", "units": 5}, "Best?", ["Staple-Gun, 5\" XL"]),
    ("The staple gun 5 XL sold 5.", {"best": "Staple-Gun, 5\" XL", "units": 5}, "Best?", []),
    ("Paper and Pens.", ["Paper", "Pens", "Ink"], "Which ones?", ["Ink"]),
    ("Paper.", "Paper", "Which one?", []),
    ("It was 12.", 12, "How many?", []),
    ("Technologyতে সবচেয়ে বেশি।", CATS, "কোন category?", []),          # an ending glued to the name
    ("Biotechnology is best.", CATS, "Which category?", ["Technology"]),   # whole words only
    ("कोलकाता में सबसे ज़्यादा।", {"city": "कोलकाता"}, "Which city?", []),
    ("কলকাতায় সবচেয়ে বেশি।", {"city": "কলকাতা"}, "কোন শহর?", []),
    ("কালকা।", {"city": "কলকাতা"}, "কোন শহর?", ["কলকাতা"]),
])
def test_missing_labels(answer, result, question, missing):
    assert missing_labels(answer, result, question) == missing


def test_what_is_not_a_required_name():
    # IDs, dates, notes, constants, hidden contacts and names already in the question
    t = table(["Customer ID", "Customer Name", "Country", "mail"],
              ("X-1", "Ann Lee", "India", "[email hidden]"), ("X-2", "Bo Ray", "India", "[email hidden]"))
    assert key_labels(t, "Who?") == [["Ann Lee", "Bo Ray"]]
    assert key_labels({"best_month": "2017-11", "measure_used": "net sales"}, "When?") == []
    assert key_labels({"month": "November", "day": "Friday", "q": "Q3"}, "When?") == []
    assert key_labels({"state": "Texas", "sales": 5}, "Sales in Texas?") == []
    # calendar order is not a ranking
    days = table(["n", "Shop", "Sales"], (1, "Zed", 5.0), (2, "Ann", 9.0), (3, "Moe", 1.0))
    assert missing_labels("Ann sold the most.", days, "Best?") == []


@pytest.mark.parametrize("question,n", [
    ("Top 5 states?", 5), ("the three best", 3), ("last 3 months", 1), ("in 2017", 1), ("over 50,000", 1),
    ("above 30%", 1), ("सबसे बड़ी 3 sub-category", 3), ("পাঁচটি শহর", 5), ("Which one?", 1),
])
def test_asked_count(question, n):
    assert asked_count(question) == n


@pytest.mark.parametrize("before,after", [
    ("Central grew -0.22%.", "Central fell 0.22%."), ("Sales increased by -3%.", "Sales decreased by 3%."),
    ("Profit rose by about \u22125.", "Profit fell by about 5."), ("It fell by -3%.", "It fell by 3%."),
    ("East grew 17.9%.", "East grew 17.9%."), ("Profit was -5.", "Profit was -5."),
])
def test_fix_wording(before, after):
    assert fix_wording(before) == after


@pytest.mark.parametrize("answer,bad", [
    ("Central had growth of -0.22%.", True), ("Central की बिक्री -0.22% बढ़ी।", True),
    ("বিক্রি -0.22% বেড়েছে।", True), ("Central fell 0.22%, East grew 17.9%.", False),
    ("Profit was -5 and sales grew 3%.", False), ("Central 0.22% गिरा और East 17.9% बढ़ा।", False),
    ("Sales grew from 2016-2017.", False),
])
def test_bad_wording(answer, bad):
    assert bool(bad_wording(answer)) == bad
