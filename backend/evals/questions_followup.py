"""Follow-up cases for DEV: 6 conversations on the main file. A case passes only if every turn
is right. Written, with the references, before the follow-up prompt existed."""

from __future__ import annotations

from .questions_dev import Q, best, growth, top, year
from .spec import Conversation, Number


def _tech(d):
    return d[d["Category"] == "Technology"]


def _south(d, column="Customer ID"):
    return year(d, 2016)[lambda x: x["Region"] == "South"][column].nunique()


CONVERSATIONS = [
    # a filter is added, then the year is replaced and the filter must stay
    Conversation("F01", "en", (
        Q("F01.1", "en", "filter", "Which category made the most profit in 2017?",
          lambda d: best(year(d, 2017).groupby("Category")["Profit"].sum(), d, "Category")),
        Q("F01.2", "en", "filter", "Now only for the West region.",
          lambda d: best(year(d, 2017)[lambda x: x["Region"] == "West"].groupby("Category")["Profit"].sum(),
                         d, "Category")),
        Q("F01.3", "en", "filter", "And in 2016?",
          lambda d: best(year(d, 2016)[lambda x: x["Region"] == "West"].groupby("Category")["Profit"].sum(),
                         d, "Category")))),
    # the third turn needs both earlier periods
    Conversation("F02", "en", (
        Q("F02.1", "en", "filter", "What were the total sales in 2016?",
          lambda d: [Number(year(d, 2016)["Sales"].sum())]),
        Q("F02.2", "en", "filter", "And in 2017?", lambda d: [Number(year(d, 2017)["Sales"].sum())]),
        Q("F02.3", "en", "date logic", "By how many percent did they change between those two years?",
          lambda d: [Number(growth(year(d, 2016)["Sales"].sum(), year(d, 2017)["Sales"].sum()),
                            percent=True)]))),
    # the measure is replaced, the rest stays
    Conversation("F03", "en", (
        Q("F03.1", "en", "ranking", "What are the top 3 sub-categories by sales, best first?",
          lambda d: top(d.groupby("Sub-Category")["Sales"].sum(), 3, d, "Sub-Category")),
        Q("F03.2", "en", "ranking", "Now by profit instead.",
          lambda d: top(d.groupby("Sub-Category")["Profit"].sum(), 3, d, "Sub-Category")))),
    Conversation("F04", "hi", (
        Q("F04.1", "hi", "filter", "2017 में किस region में सबसे ज़्यादा बिक्री हुई?",
          lambda d: best(year(d, 2017).groupby("Region")["Sales"].sum(), d, "Region")),
        Q("F04.2", "hi", "filter", "और 2016 में?",
          lambda d: best(year(d, 2016).groupby("Region")["Sales"].sum(), d, "Region")),
        Q("F04.3", "hi", "filter", "अब सिर्फ़ Technology category के लिए बताइए।",
          lambda d: best(year(_tech(d), 2016).groupby("Region")["Sales"].sum(), d, "Region")))),
    Conversation("F05", "bn", (
        Q("F05.1", "bn", "filter", "২০১৭ সালে মোট বিক্রি কত?",
          lambda d: [Number(year(d, 2017)["Sales"].sum())]),
        Q("F05.2", "bn", "filter", "শুধু Consumer segment-এর জন্য কত?",
          lambda d: [Number(year(d, 2017).loc[d["Segment"] == "Consumer", "Sales"].sum())]))),
    # a new topic: the old filters must NOT be carried over
    Conversation("F06", "en", (
        Q("F06.1", "en", "distinct count", "How many customers from the South region ordered in 2016?",
          lambda d: [Number(_south(d))]),
        Q("F06.2", "en", "filter", "What are the total sales of the Phones sub-category?",
          lambda d: [Number(d.loc[d["Sub-Category"] == "Phones", "Sales"].sum())]),
        Q("F06.3", "en", "filter", "Only in 2015, please.",
          lambda d: [Number(year(d, 2015).loc[d["Sub-Category"] == "Phones", "Sales"].sum())]))),
]
