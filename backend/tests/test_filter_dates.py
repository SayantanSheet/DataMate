"""The "Filters used" line for dates. The programs are shortened copies of what the real model wrote."""

import pytest

from datamate.agent.carry import filters_of
from datamate.agent.dates import value_of

PROFILE = {"columns": [
    {"name": "Order Date", "type": "date", "min": "2014-01-03", "max": "2017-12-30"},
    {"name": "Ship Date", "type": "date", "min": "2014-01-07", "max": "2018-01-05"},
    {"name": "town", "type": "text", "values": {"Oakhaven": 5, "Marrowdale": 3, "OAKHAVEN": 1}},
    {"name": "Region", "type": "text", "values": {"West": 5, "East": 3}},
    {"name": "member_no", "type": "text"}, {"name": "Sales", "type": "number"}]}
D = "df['Order Date']"
T = "pd.Timestamp"


def labels(code, question=""):
    return [f.label for f in filters_of(code, question, PROFILE)]


def picked(mask):
    return f"result = df.loc[{mask}, 'Sales'].sum()"


@pytest.mark.parametrize("code,expected", [
    # README picture, "month by month in 2025": said "2025, M"
    (f"m = (df.assign(Month={D}.dt.to_period('M')).loc[lambda d: d['Month'].dt.year == 2016]\n"
     "     .groupby('Month', as_index=False)['Sales'].sum())\nm['Month'] = m['Month'].astype(str)\nresult = m",
     ["Order Date: 2016"]),
    # W04: the condition was only counted, so nothing or only the year was named
    (f"mask = ({D} >= {T}('2016-01-01')) & ({D} <= {T}('2016-03-31'))\nresult = mask.sum()",
     ["Order Date: 2016", "Order Date: January–March"]),
    (f"mask = ({D} >= {T}('2016-04-01')) & ({D} <= {T}('2016-06-30')) & (df['town'].str.lower() == 'marrowdale')\n"
     "result = {'n': mask.sum()}", ["Order Date: 2016", "Order Date: April–June", "town: Marrowdale"]),
    # D23: said "a condition"
    (f"y = {D}.dt.year == 2016\na = df.loc[y & ({D}.dt.month <= 6), 'Sales'].sum()\n"
     f"b = df.loc[y & ({D}.dt.month >= 7), 'Sales'].sum()\nresult = b - a",
     ["Order Date: 2016", "Order Date: January–June, July–December"]),
    # D29 and T08: "the last three months of the data" showed cut raw code
    (f"last = {D}.max()\nstart = (last - pd.DateOffset(months=2)).replace(day=1)\n"
     + picked(f"({D} >= start) & ({D} <= last + pd.offsets.MonthEnd(0))"),
     ["Order Date: 2017", "Order Date: October–December"]),
    # D24: the same month one year earlier
    (f"a = {D}.max().replace(day=1)\nb = a + pd.offsets.MonthEnd(0)\np, q = 0, 0\n"
     f"x = df.loc[({D} >= a) & ({D} <= b), 'Sales'].sum()\nc = a - pd.DateOffset(years=1)\nd = b - pd.DateOffset(years=1)\n"
     f"y = df.loc[({D} >= c) & ({D} <= d), 'Sales'].sum()\nresult = x - y",
     ["Order Date: 2016, 2017", "Order Date: December"]),
    # ranges that are no whole months
    (picked(f"{D}.between('2016-01-15', '2016-03-20')"), ["Order Date: 2016-01-15 to 2016-03-20"]),
    (picked(f"({D} >= '2016-11-01') & ({D} < '2017-02-01')"), ["Order Date: 2016-11-01 to 2017-01-31"]),
    (picked(f"{D} >= '2016-05-10'"), ["Order Date: from 2016-05-10"]),
    (picked(f"{T}('2016-05-10') > {D}"), ["Order Date: up to 2016-05-09"]),
    (picked(f"{D}.dt.to_period('M') <= '2015-03'"), ["Order Date: up to 2015-03-31"]),
    (picked(f"{D}.dt.strftime('%Y-%m') == '2016-03'"), ["Order Date: 2016", "Order Date: March"]),
    ("result = df.set_index('Order Date').loc['2016-01':'2016-03', 'Sales'].sum()",
     ["Order Date: 2016", "Order Date: January–March"]),
    (picked(f"{D}.dt.quarter == 2"), ["Order Date: April–June"]),
    (picked(f"({D}.dt.year >= 2014) & ({D}.dt.year <= 2016)"), ["Order Date: 2014–2016"]),
    # never a guess: what can't be worked out points to the code
    ("result = df[df['member_no'] == df.groupby('member_no')['Sales'].sum().idxmax()]",
     ["member_no: chosen by a calculation, see the code"]),
    (picked("df['member_no'].notna()"), ["member_no: not empty"]),
    (picked("(df['Ship Date'] - df['Order Date']).dt.days > 5"), ["Ship Date: (Ship Date - Order Date).dt.days > 5"]),
])
def test_real_programs(code, expected):
    assert labels(code) == expected


def test_different_months_of_different_years_are_not_mixed():
    a = f"a = df.loc[({D} >= '2015-10-01') & ({D} <= '2015-12-31'), 'Sales'].sum()\n"
    b = f"b = df.loc[({D} >= '2016-01-01') & ({D} <= '2016-03-31'), 'Sales'].sum()\nresult = b - a"
    assert labels(a + b) == ["Order Date: October–December 2015; January–March 2016"]


def test_the_last_date_of_a_part_of_the_file_is_not_the_last_date_of_the_file():
    west = "d = df[df['Region'] == 'West']\n"
    text = " ".join(labels(west + "result = d.loc[d['Order Date'] >= d['Order Date'].max() - pd.DateOffset(days=30), 'Sales'].sum()"))
    assert "Region: West" in text and "2017" not in text and "Order Date" in text


def test_a_share_names_only_what_limits_both_sides():
    code = (f"y = {D}.dt.year == 2016\n"
            "result = (y & (df['Region'] == 'West')).sum() / y.sum() * 100")
    assert labels(code) == ["Order Date: 2016"]


def test_only_known_dates_are_worked_out():
    import ast

    def value(text):
        return value_of(ast.parse(text, mode="eval").body, {"Day": ("2020-01-01", "2020-05-09")})
    assert str(value("(df['Day'].max() - pd.DateOffset(months=1)).replace(day=1).date()")) == "2020-04-01 00:00:00"
    for text in ("df['Other'].max()", "x['Day'].max()", "df['Day'].mean()", "pd.Timestamp.now()", "pd.Timestamp(2020, 13, 1)",
                 "df['Day'].max() - unknown", "pd.Timestamp('today')", "10 ** 10 ** 10"):
        assert value(text) is None, text
