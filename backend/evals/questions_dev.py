"""DEV set: 40 questions on "Sample - Superstore.csv" (28 English, 8 Hindi, 4 Bengali).

Failures here may be studied and prompts may be improved because of them.
Written, with their reference answers, before the first eval run.
"""

from __future__ import annotations

import pandas as pd

from .spec import Items, Number, Pairs, Question, Refuse, Winner

DATASET = "superstore"
MONTHS = [
    ("January", "जनवरी", "জানুয়ারি"), ("February", "फ़रवरी", "फरवरी", "ফেব্রুয়ারি"),
    ("March", "मार्च", "মার্চ"), ("April", "अप्रैल", "এপ্রিল"), ("May", "मई", "মে"),
    ("June", "जून", "জুন"), ("July", "जुलाई", "জুলাই"), ("August", "अगस्त", "আগস্ট"),
    ("September", "सितंबर", "सितम्बर", "সেপ্টেম্বর"), ("October", "अक्टूबर", "अक्तूबर", "অক্টোবর"),
    ("November", "नवंबर", "नवम्बर", "নভেম্বর"), ("December", "दिसंबर", "दिसम्बर", "ডিসেম্বর")]
WEEKDAYS = [("Monday",), ("Tuesday",), ("Wednesday",), ("Thursday",), ("Friday",), ("Saturday",),
            ("Sunday",)]


def year(d: pd.DataFrame, y: int) -> pd.DataFrame:
    return d[d["Order Date"].dt.year == y]


def month_label(year_: int, month: int) -> tuple[str, ...]:
    """November 2017 may be written as a name or as 2017-11."""
    return (*MONTHS[month - 1], f"{year_}-{month:02d}")


def names(d: pd.DataFrame, column: str) -> tuple[str, ...]:
    return tuple(sorted(d[column].dropna().unique()))


def best(s: pd.Series, d: pd.DataFrame, column: str) -> list[Winner]:
    """The row with the highest value."""
    top = s.sort_values(ascending=False)
    return [Winner(top.index[0], top.iloc[0].item(), names(d, column))]


def top(s: pd.Series, n: int, d: pd.DataFrame, column: str, ordered: bool = True) -> list[Items]:
    t = s.sort_values(ascending=False).head(n)
    return [Items(tuple(t.index), names(d, column), ordered=ordered, values=tuple(t.tolist()))]


def growth(old: float, new: float) -> float:
    return (new - old) / old * 100


# --- references that need more than one line ------------------------------------------------

def growth_by_region(d):
    a, b = (year(d, y).groupby("Region")["Sales"].sum() for y in (2016, 2017))
    g = (b - a) / a * 100
    regions = names(d, "Region")
    # all four regions are mentioned, so the winner is not required to come first
    return [Items(regions, regions, values=tuple(g[r] for r in regions), percent=True),
            Winner(g.idxmax(), g.max())]


def best_month_2017(d):
    s = year(d, 2017).groupby(d["Order Date"].dt.month)["Sales"].sum()
    return [Winner(month_label(2017, s.idxmax()), s.max(),
                   tuple(month_label(2017, m) for m in range(1, 13)))]


def worst_quarter_2015(d):
    s = year(d, 2015).groupby(d["Order Date"].dt.quarter)["Sales"].sum()

    def label(q):
        return (f"Q{q}", f"2015Q{q}", f"{q}{('st', 'nd', 'rd', 'th')[q - 1]} quarter", ("first", "second", "third", "fourth")[q - 1] + " quarter",
                f"quarter {q}")
    return [Winner(label(s.idxmin()), s.min(), tuple(label(q) for q in range(1, 5)))]


def last_month_vs_year_before(d):
    s = d.groupby(d["Order Date"].dt.to_period("M"))["Sales"].sum()
    last = s.index.max()
    return [Number(growth(s[last - 12], s[last]), percent=True)]


def halves_2016(d):
    x = year(d, 2016)
    first = x["Order Date"].dt.month <= 6
    return [Number(x.loc[first, "Sales"].sum()), Number(x.loc[~first, "Sales"].sum())]


def lost_customers(d):
    a, b = (set(year(d, y)["Customer ID"]) for y in (2016, 2017))
    return [Number(len(a - b))]


def all_four_years(d):
    n = d.groupby("Customer ID")["Order Date"].agg(lambda s: s.dt.year.nunique())
    return [Number(int((n == 4).sum()))]


def busiest_weekday(d):
    orders = d.drop_duplicates("Order ID")
    s = orders.groupby(orders["Order Date"].dt.dayofweek)["Order ID"].count()
    return [Winner(WEEKDAYS[s.idxmax()], s.max().item(), tuple(WEEKDAYS))]


def shipping_days(d):
    days = (d["Ship Date"] - d["Order Date"]).dt.days
    g = days.groupby(d["Ship Mode"]).mean()
    return [Items(tuple(g.index), tuple(g.index), values=tuple(g.tolist()))]


def best_sub_category_per_region(d):
    g = d.groupby(["Region", "Sub-Category"])["Sales"].sum()
    return [Pairs(tuple((r, g[r].idxmax()) for r in names(d, "Region")), names(d, "Sub-Category"))]


def margins(d):
    g = d.groupby("Category")[["Sales", "Profit"]].sum()
    return [Items(tuple(g.index), tuple(g.index), percent=True,
                  values=tuple((g["Profit"] / g["Sales"] * 100).tolist()))]


def best_margin_big_states(d):
    g = d.groupby("State")[["Sales", "Profit"]].sum()
    g = g[g["Sales"] > 50_000]
    return best(g["Profit"] / g["Sales"] * 100, d, "State")


def last_three_months_units(d):
    start = pd.Timestamp(2017, 10, 1)       # the last order is on 2017-12-30
    return best(d[d["Order Date"] >= start].groupby("Product Name")["Quantity"].sum(), d,
                "Product Name")


def loss_sub_categories(d):
    p = d.groupby("Sub-Category")["Profit"].sum()
    p = p[p < 0]
    return [Items(tuple(p.index), names(d, "Sub-Category"), values=tuple(p.tolist()))]


def worst_state(d):
    p = d.groupby("State")["Profit"].sum()
    return [Winner(p.idxmin(), p.min(), names(d, "State"))]


def segment_profit(d):
    g = d.groupby("Segment")["Profit"].sum()
    return [Items(tuple(g.index), tuple(g.index), values=tuple(g.tolist()))]


def second_state(d):
    s = d.groupby("State")["Sales"].sum().nlargest(2)
    return [Winner(s.index[1], s.iloc[1])]


def Q(id_, lang, skill, text, reference):     # noqa: N802 (short name: used 40 times)
    return Question(id_, lang, skill, text, reference)


QUESTIONS = [
    # --- English (28) ---
    Q("D01", "en", "total", "What are our total sales?", lambda d: [Number(d["Sales"].sum())]),
    Q("D02", "en", "distinct count", "How many different orders do we have?",
      lambda d: [Number(d["Order ID"].nunique())]),
    Q("D03", "en", "distinct count", "How many customers ordered something in 2016?",
      lambda d: [Number(year(d, 2016)["Customer ID"].nunique())]),
    Q("D04", "en", "filter", "Which category made the most profit in 2017?",
      lambda d: best(year(d, 2017).groupby("Category")["Profit"].sum(), d, "Category")),
    Q("D05", "en", "filter",
      "If you add up only the order lines that lost money, how big is the total loss?",
      lambda d: [Number(d.loc[d["Profit"] < 0, "Profit"].sum())]),
    Q("D06", "en", "ranking", "Which 5 states had the highest sales? List them from highest to lowest.",
      lambda d: top(d.groupby("State")["Sales"].sum(), 5, d, "State")),
    Q("D07", "en", "grouping", "Which sub-categories lost money overall?", loss_sub_categories),
    Q("D08", "en", "ratio", "What is the profit margin of each category?", margins),
    Q("D09", "en", "date logic",
      "How much did sales grow in each region from 2016 to 2017, and which region grew fastest?",
      growth_by_region),
    Q("D10", "en", "date logic", "Which month of 2017 had the highest sales?", best_month_2017),
    Q("D11", "en", "date logic", "Which quarter of 2015 had the lowest sales?", worst_quarter_2015),
    Q("D12", "en", "date logic",
      "For each ship mode, what is the average number of days from order to shipping? Average over all order lines.",
      shipping_days),
    Q("D13", "en", "ratio", "What percentage of order lines were sold with a discount?",
      lambda d: [Number((d["Discount"] > 0).mean() * 100, percent=True)]),
    Q("D14", "en", "filter", "What is the total profit on order lines with a discount above 30%?",
      lambda d: [Number(d.loc[d["Discount"] > 0.3, "Profit"].sum())]),
    Q("D15", "en", "ranking", "Which customer spent the most with us in total?",
      lambda d: best(d.groupby("Customer Name")["Sales"].sum(), d, "Customer Name")),
    Q("D16", "en", "distinct count", "How many customers ordered in every year from 2014 to 2017?",
      all_four_years),
    Q("D17", "en", "ratio", "What was the average value of an order in 2017?",
      lambda d: [Number(year(d, 2017)["Sales"].sum() / year(d, 2017)["Order ID"].nunique())]),
    Q("D18", "en", "ranking", "What are the top 3 products by total profit, best first?",
      lambda d: top(d.groupby("Product Name")["Profit"].sum(), 3, d, "Product Name")),
    Q("D19", "en", "grouping", "For each region, which sub-category has the highest sales?",
      best_sub_category_per_region),
    Q("D20", "en", "ratio", "What share of total sales comes from California?",
      lambda d: [Number(d.loc[d["State"] == "California", "Sales"].sum() / d["Sales"].sum() * 100,
                        percent=True)]),
    Q("D21", "en", "ranking", "Which state has the second-highest sales, and how much is it?",
      second_state),
    Q("D22", "en", "filter", "How many Corporate order lines were shipped Same Day?",
      lambda d: [Number(int(((d["Segment"] == "Corporate") & (d["Ship Mode"] == "Same Day")).sum()))]),
    Q("D23", "en", "date logic", "Compare the sales of the first half and the second half of 2016.",
      halves_2016),
    Q("D24", "en", "date logic",
      "By what percentage did sales in the last month of the data change compared with the same month a year earlier?",
      last_month_vs_year_before),
    Q("D25", "en", "distinct count", "How many customers ordered in 2016 but not in 2017?",
      lost_customers),
    Q("D26", "en", "grouping", "How many orders made a loss when you add up all their lines?",
      lambda d: [Number(int((d.groupby("Order ID")["Profit"].sum() < 0).sum()))]),
    Q("D27", "en", "ratio",
      "Among states with more than 50,000 in sales, which one has the best profit margin?",
      best_margin_big_states),
    Q("D28", "en", "missing column", "What is the average age of our customers?",
      lambda d: [Refuse()]),
    # --- Hindi (8, one of them in English letters) ---
    Q("D29", "hi", "date logic", "पिछले तीन महीनों में सबसे ज़्यादा कौन सा product बिका?",
      last_three_months_units),
    Q("D30", "hi", "distinct count", "२०१७ में कितने अलग-अलग ग्राहकों ने ऑर्डर किया?",
      lambda d: [Number(year(d, 2017)["Customer ID"].nunique())]),
    Q("D31", "hi", "ranking", "किस राज्य में सबसे ज़्यादा घाटा हुआ और कितना?", worst_state),
    Q("D32", "hi", "grouping", "हर segment का कुल मुनाफ़ा कितना है?", segment_profit),
    Q("D33", "hi", "date logic", "2015 के मुकाबले 2016 में मुनाफ़ा कितने प्रतिशत बढ़ा?",
      lambda d: [Number(growth(year(d, 2015)["Profit"].sum(), year(d, 2016)["Profit"].sum()),
                        percent=True)]),
    Q("D34", "hi", "ranking",
      "सबसे ज़्यादा बिक्री वाली 3 sub-category कौन सी हैं? सबसे बड़ी से शुरू करके क्रम से बताइए।",
      lambda d: top(d.groupby("Sub-Category")["Sales"].sum(), 3, d, "Sub-Category")),
    Q("D35", "hi", "missing column", "2017 में ग्राहकों ने कितना सामान वापस (return) किया?",
      lambda d: [Refuse()]),
    Q("D36", "hi-latin", "filter", "2016 mein West region ki total sales kitni thi?",
      lambda d: [Number(year(d, 2016).loc[d["Region"] == "West", "Sales"].sum())]),
    # --- Bengali (4) ---
    Q("D37", "bn", "filter", "২০১৭ সালে কোন অঞ্চলে সবচেয়ে বেশি মুনাফা হয়েছে?",
      lambda d: best(year(d, 2017).groupby("Region")["Profit"].sum(), d, "Region")),
    Q("D38", "bn", "distinct count", "কোন পাঁচটি শহর থেকে সবচেয়ে বেশি অর্ডার এসেছে?",
      lambda d: top(d.groupby(["City", "State"])["Order ID"].nunique().droplevel("State"), 5, d,
                    "City", ordered=False)),     # places 3 and 4 are tied
    Q("D39", "bn", "date logic", "২০১৬ সালের তুলনায় ২০১৭ সালে বিক্রি কত শতাংশ বেড়েছে?",
      lambda d: [Number(growth(year(d, 2016)["Sales"].sum(), year(d, 2017)["Sales"].sum()),
                        percent=True)]),
    Q("D40", "bn", "ratio", "Furniture বিভাগে গড় ছাড় (discount) কত শতাংশ?",
      lambda d: [Number(d.loc[d["Category"] == "Furniture", "Discount"].mean() * 100, percent=True)]),
]
