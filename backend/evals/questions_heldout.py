"""HELD-OUT set: 10 questions on train.csv and 8 on Palmer Penguins.

RULE: run once, at the end. Never change a prompt because of a failure in this file.
Written, with their reference answers, before the first eval run.
"""

from __future__ import annotations

import pandas as pd

from .questions_dev import Q, best, growth, month_label, names, top, year
from .spec import Items, Number, Refuse, Winner


# --- train.csv: the same shop one year later, day-first dates, no profit/quantity/discount ---

def best_month_2018(d):
    s = year(d, 2018).groupby(d["Order Date"].dt.month)["Sales"].sum()
    return [Winner(month_label(2018, s.idxmax()), s.max(),
                   tuple(month_label(2018, m) for m in range(1, 13)))]


def category_growth(d):
    a, b = (year(d, y).groupby("Category")["Sales"].sum() for y in (2017, 2018))
    return [Items(tuple(a.index), tuple(a.index), percent=True,
                  values=tuple(growth(a[c], b[c]) for c in a.index))]


def slow_orders(d):
    o = d.drop_duplicates("Order ID")
    return [Number(int(((o["Ship Date"] - o["Order Date"]).dt.days > 5).sum()))]


def last_quarter_sub_category(d):
    x = d[d["Order Date"] >= pd.Timestamp(2018, 10, 1)]     # the last order is on 2018-12-30
    return best(x.groupby("Sub-Category")["Sales"].sum(), d, "Sub-Category")


def last_six_months_city(d):
    x = d[d["Order Date"] >= pd.Timestamp(2018, 7, 1)]
    return best(x.groupby(["City", "State"])["Sales"].sum().droplevel("State"), d, "City")


TRAIN = [
    Q("T01", "en", "filter", "What were the total sales in 2018?",
      lambda d: [Number(year(d, 2018)["Sales"].sum())]),
    Q("T02", "en", "date logic", "Which month of 2018 had the highest sales?", best_month_2018),
    Q("T03", "en", "missing column", "Which category made the most profit in 2018?",
      lambda d: [Refuse()]),
    Q("T04", "en", "ranking", "Who are the top 5 customers by total sales? Start with the biggest.",
      lambda d: top(d.groupby("Customer Name")["Sales"].sum(), 5, d, "Customer Name")),
    Q("T05", "en", "date logic", "How much did the sales of each category grow from 2017 to 2018, in percent?",
      category_growth),
    Q("T06", "en", "distinct count", "How many orders were shipped more than 5 days after the order date?",
      slow_orders),
    Q("T07", "en", "date logic", "Which sub-category had the highest sales in the last quarter of the data?",
      last_quarter_sub_category),
    Q("T08", "hi", "date logic", "पिछले छह महीनों में किस शहर में सबसे ज़्यादा बिक्री हुई?",
      last_six_months_city),
    Q("T09", "hi", "missing column", "2018 में कुल कितनी यूनिट (quantity) बिकीं?",
      lambda d: [Refuse()]),
    Q("T10", "bn", "distinct count", "২০১৮ সালে কতজন আলাদা গ্রাহক অর্ডার করেছেন?",
      lambda d: [Number(year(d, 2018)["Customer ID"].nunique())]),
]


# --- Palmer Penguins (CC0): biology, with missing values -------------------------------------

def island_counts(d):
    n = d["island"].value_counts().sort_index()
    return [Items(tuple(n.index), tuple(n.index), values=tuple(n.tolist()))]


def gentoo_difference(d):
    m = d[d["species"] == "Gentoo"].groupby("sex")["body_mass_g"].mean()
    return [Number(m["male"] - m["female"])]


PENGUINS = [
    Q("P01", "en", "grouping", "Which species is the heaviest on average, and what is its average weight?",
      lambda d: best(d.groupby("species")["body_mass_g"].mean(), d, "species")),
    Q("P02", "en", "total", "How many penguins were recorded on each island?", island_counts),
    Q("P03", "en", "statistics", "What is the correlation between flipper length and body mass?",
      lambda d: [Number(d["flipper_length_mm"].corr(d["body_mass_g"]))]),
    Q("P04", "en", "filter", "For how many penguins is the sex not recorded?",
      lambda d: [Number(int(d["sex"].isna().sum()))]),
    Q("P05", "en", "grouping", "On average, how many grams heavier are male Gentoo penguins than female ones?",
      gentoo_difference),
    Q("P06", "en", "filter", "What was the average bill length of Adelie penguins in 2009?",
      lambda d: [Number(d.loc[(d["species"] == "Adelie") & (d["year"] == 2009),
                              "bill_length_mm"].mean())]),
    Q("P07", "hi", "grouping", "किस species के flipper औसतन सबसे लंबे हैं, और कितने?",
      lambda d: best(d.groupby("species")["flipper_length_mm"].mean(), d, "species")),
    Q("P08", "bn", "missing column", "সবচেয়ে বেশি বয়সী পেঙ্গুইনের বয়স কত?",
      lambda d: [Refuse()]),
]

SETS = {"train": TRAIN, "penguins": PENGUINS}
