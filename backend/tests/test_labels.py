"""Label check and the wording of negative changes."""

import pytest

from datamate.agent.labels import asked_count, bad_wording, drop_currency, fix_wording, key_labels, missing_labels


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
    ("East grew 17.9%.", "East grew 17.9%."),
    ("Central grew by a fall of 0.22%.", "Central fell by 0.22%."),
    ("Central had growth of -0.22%.", "Central had a fall of 0.22%."),
    ("There was an increase of -3%.", "There was a fall of 3%."),
    # DEV question D09, word for word
    ("Sales grew in Central by a fall of 0.22%, in East by 17.93%, in South by 31.30%, and in West by 33.42%; "
     "West grew the fastest.",
     "Sales fell in Central by 0.22%, grew in East by 17.93%, in South by 31.30%, and in West by 33.42%; "
     "West grew the fastest."),
    ("Sales grew in East by 5%, in West by -3% and in South by 1%.",
     "Sales grew in East by 5%, fell in West by 3% and grew in South by 1%."),
    ("Sales grew in East by 5% and in West by 3%.", "Sales grew in East by 5% and in West by 3%."),
])
def test_fix_wording(before, after):
    assert fix_wording(before) == after


@pytest.mark.parametrize("answer,bad", [
    ("Central had growth of -0.22%.", True), ("Central की बिक्री -0.22% बढ़ी।", True),
    ("বিক্রি -0.22% বেড়েছে।", True), ("Central fell 0.22%, East grew 17.9%.", False),
    ("Profit was -5 and sales grew 3%.", False), ("Central 0.22% गिरा और East 17.9% बढ़ा।", False),
    ("Sales grew from 2016-2017.", False),
    ("Sales increased everywhere by a drop of 3%.", True),
])
def test_bad_wording(answer, bad):
    assert bool(bad_wording(answer)) == bad


D14 = "What is the total profit on order lines with a discount above 30%?"


@pytest.mark.parametrize("before,question,result,after", [
    # DEV question D14, word for word
    ("The total profit on order lines with a discount above 30% fell to -125,006.78.", D14, -125006.7786,
     "The total profit on order lines with a discount above 30% came to a loss of 125,006.78."),
    ("The total profit on order lines with a discount above 30% is -125,006.78.", D14, -125006.7786,
     "The total profit on order lines with a discount above 30% is a loss of 125,006.78."),
    ("Tables lost money with a total profit of -17,725.48.", "Which lost money?", None,
     "Tables lost money with a total loss of 17,725.48."),
    ("Profit was -$5.", "Profit?", -5, "Profit was a loss of $5."),
    ("The loss was -5.", "Loss?", -5, "The loss was 5."),
    ("Texas में सबसे ज़्यादा घाटा हुआ -25,729.36", "किस राज्य में घाटा?", -25729.36,
     "Texas में सबसे ज़्यादा घाटा हुआ 25,729.36"),
    ("Texas में सबसे ज़्यादा घाटा हुआ, जो -25,729.36 है।", "किस राज्य में घाटा?", -25729.36,
     "Texas में सबसे ज़्यादा घाटा हुआ, जो 25,729.36 है।"),
    ("The balance fell to -5.", "What is the balance?", -5, "The balance came to -5."),
    # a real change over time keeps "fell to"
    ("Profit fell to -5 in 2017.", "How did profit change from 2016 to 2017?", -5,
     "Profit fell to a loss of 5 in 2017."),
    ("Sales fell from 9 to 5.", "Sales?", None, "Sales fell from 9 to 5."),
    ("Sales fell to 5.", "Sales per year?", {"sales_2016": 9, "sales_2017": 5}, "Sales fell to 5."),
])
def test_negative_totals_read_as_a_loss(before, question, result, after):
    assert fix_wording(before, question, result) == after


@pytest.mark.parametrize("text", [
    "The profit margin was -8.56%.", "Profit was -8.56%.", "The correlation between discount and profit is -0.22.",
    "The change in profit was -5.", "The difference in profit is -5.", "The temperature was -5.",
    "Profit was 5.", "The lowest profit margin is -8.56 percent.", "It ran from 2016-2017.", "",
])
def test_other_negative_numbers_stay_as_they_are(text):
    assert fix_wording(text, "What is it?", None) == text


@pytest.mark.parametrize("text", [
    "Profit fell to -1,234.50 and sales grew -0.5%, in A-12 by 3.", "Sales grew in X by -1%, in Y by 2.25%.",
    "मुनाफ़ा ५०% बढ़ा, घाटा -१२.५ हुआ।", "ক্ষতি -১২.৫ হয়েছে, 3 জন।", "loss of -5 or lost -6; profit of -7.10",
])
def test_the_digits_never_change(text):
    fixed = fix_wording(text, "?", None)
    assert [c for c in fixed if c.isdigit()] == [c for c in text if c.isdigit()]


def test_text_is_left_alone_if_a_rule_would_change_a_digit(monkeypatch):
    from datamate.agent import labels
    monkeypatch.setattr(labels, "_fix_total", lambda s, q, r: s.replace("5", "6"))
    assert fix_wording("It grew -5.") == "It grew -5."


@pytest.mark.parametrize("before,known,after", [
    ("California $457,687.63, Texas $ 5.", "Which states? State Sales", "California 457,687.63, Texas 5."),
    ("It lost -$5.", "Sales", "It lost -5."), ("West made 1,200 dollars.", "Sales", "West made 1,200."),
    ("बिक्री ₹22,97,200 रही, यानी 5 रुपये।", "Sales", "बिक्री 22,97,200 रही, यानी 5।"),
    ("West made $5.", "Sales ($)", "West made $5."), ("West made $5.", "How many dollars?", "West made $5."),
    ("West made 5 USD.", "Amount USD", "West made 5 USD."), ("5 European cities", "Sales", "5 European cities"),
])
def test_an_invented_currency_is_removed(before, known, after):
    assert drop_currency(before, known) == after
