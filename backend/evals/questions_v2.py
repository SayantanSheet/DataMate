"""HELD-OUT v2: 20 tricky questions and 5 conversations on a synthetic dataset (make_v2_data.py).

RULE: not run before Phase 6, then once. Never change a prompt because of this file.
Where the wording allows two sensible readings, both are accepted (AnyOf).
"""

from __future__ import annotations

import pandas as pd

from .questions_dev import MONTHS, Q, growth
from .questions_dev import top as top_n
from .spec import AnyOf, AskBack, Conversation, Items, Number, Pairs, Refuse, Winner

TOWNS = ("Marrowdale", "Oakhaven", "Pellbrook", "Quillport", "Tinsford")


def clean(d: pd.DataFrame) -> pd.DataFrame:
    """Each booking once, and one spelling per town."""
    d = d.drop_duplicates().copy()
    d["town"] = d["town"].str.title()
    return d


def either(f):
    """The question doesn't mention the double rows: with and without them is accepted."""
    def reference(d):
        raw = d.assign(town=d["town"].str.title())
        return [AnyOf((tuple(f(clean(d))), tuple(f(raw))))]
    return reference


def once(f):
    return lambda d: f(clean(d))


def in_year(d, y):
    return d[d["booked_on"].dt.year == y]


def winner(s: pd.Series, among=None):
    s = s.sort_values(ascending=False)
    return [Winner(s.index[0], s.iloc[0].item(), tuple(among or sorted(s.index)))]


def net(d):
    return d["fee"] - d["refund"].fillna(0)


def cancel_rate(d):
    x = in_year(d, 2024)
    return winner((x["status"] == "Cancelled").groupby(x["bike_type"]).mean() * 100)


def same_name(d):
    who = d.dropna(subset=["member_no"]).groupby("rider_name")["member_no"].nunique()
    name = who[who > 1].index[0]
    s = d[(d["rider_name"] == name) & d["member_no"].notna()].groupby("member_no")["fee"].sum()
    return winner(s)


def fee_change(d):
    def half(y):
        x = in_year(d, y)
        return x.loc[x["booked_on"].dt.month <= 6, "fee"].mean()
    return [Number(growth(half(2024), half(2025)), percent=True)]


def biggest_drop(d):
    n = d.groupby(d["booked_on"].dt.to_period("M"))["booking_ref"].count()
    p = n.diff().idxmin()
    return [Winner((f"{MONTHS[p.month - 1][0]} {p.year}", f"{p.year}-{p.month:02d}"))]


def fastest_type(d):
    x = d[d["booked_on"].dt.month >= 4]
    a, b = (in_year(x, y).groupby("bike_type")["booking_ref"].count() for y in (2023, 2024))
    return winner((b - a) / a * 100)


def favourite_bikes(d):
    n = d.groupby(["town", "bike_type"])["booking_ref"].count()
    return [Pairs(tuple((t, n[t].idxmax()) for t in TOWNS), tuple(sorted(d["bike_type"].unique())))]


def top_ten_share(d):
    d = clean(d)
    members = d.dropna(subset=["member_no"])
    t = members.groupby("member_no")["fee"].sum().nlargest(10).sum()
    return [AnyOf(((Number(t / d["fee"].sum() * 100, percent=True),),
                   (Number(t / members["fee"].sum() * 100, percent=True),)))]


def best_customer(d):
    m = clean(d).dropna(subset=["member_no"])
    options = []
    for s in (m.groupby("member_no")["fee"].sum(), m.groupby("member_no")["booking_ref"].count()):
        number = s.idxmax()
        name = m.loc[m["member_no"] == number, "rider_name"].iloc[0]
        options.append((Winner((name, number)),))
    return [AnyOf((*options, (AskBack(),)))]


def longest_type(d):
    days = (d["hire_end"] - d["hire_start"]).dt.days
    return winner(days.groupby(d["bike_type"]).mean())


def ratings(d):
    g = d.groupby("town")["rating"].mean()
    return [Items(TOWNS, TOWNS, values=tuple(g[t].item() for t in TOWNS))]


QUESTIONS = [
    Q("V01", "en", "distinct count",
      "How many bookings do we really have? Some rows were exported twice.",
      once(lambda d: [Number(len(d))])),
    Q("V02", "en", "total", "What are our total fees if every booking is counted only once?",
      once(lambda d: [Number(d["fee"].sum())])),
    Q("V03", "en", "distinct count", "How many bookings appear more than once in the file?",
      lambda d: [Number(int(d["booking_ref"].value_counts().gt(1).sum()))]),
    Q("V04", "en", "grouping",
      "What is the average rating in each town? The desk did not always type the town names the same way.",
      either(ratings)),
    Q("V05", "en", "ratio", "For what share of bookings did the rider leave no rating? Ignore repeated rows.",
      once(lambda d: [Number(d["rating"].isna().mean() * 100, percent=True)])),
    Q("V06", "en", "grouping",
      "Which bike type brings in the most money after refunds? An empty refund means nothing was refunded.",
      either(lambda d: winner(net(d).groupby(d["bike_type"]).sum()))),
    Q("V07", "en", "ratio", "Of the bookings made in 2024, which bike type had the highest cancellation rate, and how high was it?",
      either(cancel_rate)),
    Q("V08", "en", "distinct count", "How many members booked more than 20 times, not counting repeated rows?",
      once(lambda d: [Number(int((d.groupby("member_no")["booking_ref"].count() > 20).sum()))])),
    Q("V09", "en", "grouping",
      "Two different members share the same name. Which of the two member numbers has paid more in fees?",
      either(same_name)),
    Q("V10", "en", "date logic",
      "By how many percent did the average fee per booking change from the first half of 2024 to the first half of 2025? Use the booking date.",
      either(fee_change)),
    Q("V11", "en", "date logic",
      "By booking date, in which month did the number of bookings fall the most compared with the month before?",
      either(biggest_drop)),
    Q("V12", "en", "date logic",
      "Our records start in April 2023. Comparing bookings made from April to December of both years, which bike type grew fastest from 2023 to 2024?",
      either(fastest_type)),
    Q("V13", "en", "grouping", "What is the favourite bike type in each town, by number of bookings?",
      either(favourite_bikes)),
    Q("V14", "en", "ratio", "How much of our fee income comes from the ten members who pay the most, in percent?",
      top_ten_share),
    Q("V15", "en", "ranking", "Who is our best customer?", best_customer),
    Q("V16", "hi", "date logic", "booking की तारीख़ (booked_on) के हिसाब से डेटा की आख़िरी तिमाही में कुल fee कितनी थी?",
      either(lambda d: [Number(d.loc[d["booked_on"] >= pd.Timestamp(2025, 4, 1), "fee"].sum())])),
    Q("V17", "hi", "filter", "कितनी Returned bookings में वापसी की तारीख़ (hire_end) दर्ज नहीं है? हर booking एक ही बार गिनें।",
      once(lambda d: [Number(int(((d["status"] == "Returned") & d["hire_end"].isna()).sum()))])),
    Q("V18", "hi", "missing column", "किस कर्मचारी ने सबसे ज़्यादा bookings दर्ज कीं?", lambda d: [Refuse()]),
    Q("V19", "bn", "date logic", "কোন ধরনের সাইকেল গড়ে সবচেয়ে বেশি দিনের জন্য ভাড়া নেওয়া হয়?",
      either(longest_type)),
    Q("V20", "bn", "filter", "২০২৪ সালে বুক করা কতগুলো booking বাতিল (Cancelled) হয়েছে? একই booking একবারই গুনবেন।",
      once(lambda d: [Number(int((in_year(d, 2024)["status"] == "Cancelled").sum()))])),
]


# --- conversations: written before the code that carries filters over -------------------------------
# The file has no member type: member_no is filled for members and empty for everybody else.

def booked(d, y, first, last):
    x = in_year(d, y)
    return x[x["booked_on"].dt.month.between(first, last)]


def fees(d):
    return [Number(d["fee"].sum())]


def count(d):
    return [Number(len(d))]


def in_town(d, town):
    return d[d["town"] == town]


def of_members(d):
    return d[d["member_no"].notna()]


def richest_town(d):
    return winner(d.groupby("town")["fee"].sum())


def top_bikes(d, n):
    return top_n(d.groupby("bike_type")["fee"].sum(), n, d, "bike_type")


CONVERSATIONS = [
    # a month range and a town; then the months are clearly removed and the town must stay
    Conversation("W01", "en", (
        Q("W01.1", "en", "filter", "What were the total fees of the bookings made from June to August 2024?",
          either(lambda d: fees(booked(d, 2024, 6, 8)))),
        Q("W01.2", "en", "filter", "Only for Oakhaven.",
          either(lambda d: fees(in_town(booked(d, 2024, 6, 8), "Oakhaven")))),
        Q("W01.3", "en", "filter", "Now for all years, not only those months.",
          either(lambda d: fees(in_town(d, "Oakhaven")))))),
    # members only; then another town replaces the first one and the member filter must stay
    Conversation("W02", "en", (
        Q("W02.1", "en", "filter", "How many bookings were made in Pellbrook?",
          either(lambda d: count(in_town(d, "Pellbrook")))),
        Q("W02.2", "en", "filter", "Just the ones made by members, so with a member number.",
          either(lambda d: count(of_members(in_town(d, "Pellbrook"))))),
        Q("W02.3", "en", "filter", "And in Tinsford?",
          either(lambda d: count(of_members(in_town(d, "Tinsford"))))))),
    # year and bike type; then the year is removed and the bike type must stay
    Conversation("W03", "hi", (
        Q("W03.1", "hi", "grouping", "2024 में की गई bookings में किस town की कुल fee सबसे ज़्यादा थी?",
          either(lambda d: richest_town(in_year(d, 2024)))),
        Q("W03.2", "hi", "filter", "सिर्फ़ E-bike के लिए?",
          either(lambda d: richest_town(in_year(d, 2024)[lambda x: x["bike_type"] == "E-bike"]))),
        Q("W03.3", "hi", "filter", "और सभी सालों को मिलाकर?",
          either(lambda d: richest_town(d[d["bike_type"] == "E-bike"]))))),
    # new months replace the old ones; the year was named only once and must stay, like the town
    Conversation("W04", "bn", (
        Q("W04.1", "bn", "filter", "২০২৫ সালের জানুয়ারি থেকে মার্চ পর্যন্ত কতগুলো booking করা হয়েছে?",
          either(lambda d: count(booked(d, 2025, 1, 3)))),
        Q("W04.2", "bn", "filter", "শুধু Marrowdale শহরে?",
          either(lambda d: count(in_town(booked(d, 2025, 1, 3), "Marrowdale")))),
        Q("W04.3", "bn", "filter", "আর এপ্রিল থেকে জুন পর্যন্ত?",
          either(lambda d: count(in_town(booked(d, 2025, 4, 6), "Marrowdale")))))),
    # a top 3 in one town; a year is added; then the town is removed, and top 3 and year must stay
    Conversation("W05", "en", (
        Q("W05.1", "en", "ranking", "Which 3 bike types had the highest total fees in Quillport, best first?",
          either(lambda d: top_bikes(in_town(d, "Quillport"), 3))),
        Q("W05.2", "en", "ranking", "Only bookings made in 2024, please.",
          either(lambda d: top_bikes(in_town(in_year(d, 2024), "Quillport"), 3))),
        Q("W05.3", "en", "ranking", "And overall, not just in Quillport?",
          either(lambda d: top_bikes(in_year(d, 2024), 3))))),
]
