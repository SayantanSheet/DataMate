"""Makes the v2 dataset: bookings of "Brindlewick Cycle Hire", a company that does not exist.

    python -m evals.make_v2_data        # writes data/brindlewick.csv, always the same bytes

Built-in problems, on purpose: rows exported twice, town names typed in different ways, two
members with the same name, missing ratings, refunds, members and return dates, and a first year
that starts in April. Only Python's `random` is used, with a fixed seed.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import random

from .datasets import path_of

SEED = 20261225
BOOKINGS, COPIES = 2400, 53
START, END = dt.date(2023, 4, 1), dt.date(2025, 6, 30)
TOWNS = {"Oakhaven": 30, "Pellbrook": 24, "Marrowdale": 19, "Tinsford": 15, "Quillport": 12}
BIKES = {"City": (38, 14), "E-bike": (27, 31), "Gravel": (16, 24), "Cargo": (11, 38), "Kids": (8, 9)}
FIRST = ["Ada", "Bram", "Celia", "Dorin", "Elke", "Farah", "Goran", "Hattie", "Ivo", "Jorun", "Kemal",
         "Liesl", "Mirek", "Nadia", "Osric", "Petra", "Quentin", "Rhona", "Soren", "Tilda"]
LAST = ["Ashdown", "Birkett", "Corrigan", "Dunmore", "Eastlake", "Fenwick", "Garrow", "Holloway",
        "Inchbald", "Jessop", "Kirkby", "Larkspur"]
COLUMNS = ["booking_ref", "booked_on", "hire_start", "hire_end", "town", "bike_type", "member_no",
           "rider_name", "status", "fee", "refund", "rating"]


def _pick(rng: random.Random, weights: dict[str, float]) -> str:
    return rng.choices(list(weights), list(weights.values()))[0]


def _typed(rng: random.Random, town: str) -> str:
    """How the desk typed the town."""
    r = rng.random()
    return town.lower() if r < 0.06 else town.upper() if r < 0.10 else town


def rows() -> list[list]:
    rng = random.Random(SEED)
    names = [f"{f} {n}" for f in FIRST for n in LAST]
    rng.shuffle(names)
    members = [(f"M-{1000 + i}", names[i]) for i in range(180)]
    members[120] = (members[120][0], members[7][1])          # two people, one name
    weight = [rng.paretovariate(1.3) for _ in members]
    weight[7], weight[120] = 9.0, 7.0
    days = (END - START).days + 1
    out = []
    for _ in range(BOOKINGS):
        while True:
            booked = START + dt.timedelta(days=rng.randrange(days))
            season = {12: .35, 1: .3, 2: .4, 3: .65, 11: .5, 10: .75}.get(booked.month, 1.0)
            if rng.random() < season * (0.7 + 0.12 * (booked.year - 2023)):
                break
        bike = _pick(rng, {b: w * (1.6 if b == "E-bike" and booked.year > 2023 else 1)
                           for b, (w, _) in BIKES.items()})
        town = _pick(rng, TOWNS)
        start = booked + dt.timedelta(days=rng.randrange(0, 15))
        length = rng.choice([1, 1, 1, 2, 2, 3, 4, 7]) + (2 if bike == "Cargo" and rng.random() < .5 else 0)
        status = _pick(rng, {"Returned": 86, "Cancelled": 13 if bike == "Gravel" else 8, "No-show": 4})
        member, name = (rng.choices(members, weight)[0] if rng.random() < 0.82
                        else ("", rng.choice(names)))
        fee = round(BIKES[bike][1] * length * rng.uniform(0.9, 1.15), 2)
        refund: float | str = ""
        if status == "Cancelled":
            refund = round(fee * rng.choice([0.5, 1, 1]), 2)
        elif rng.random() < 0.04:
            refund = round(fee * 0.25, 2)
        end = start + dt.timedelta(days=length) if status == "Returned" and rng.random() > 0.03 else ""
        base = {"Oakhaven": 3.9, "Pellbrook": 4.2, "Marrowdale": 3.6, "Tinsford": 4.5, "Quillport": 4.0}[town]
        rating = (min(5, max(1, round(rng.gauss(base, 0.9))))
                  if status == "Returned" and rng.random() < 0.55 else "")
        out.append([booked, start, end, _typed(rng, town), bike, member, name, status, fee, refund, rating])
    out.sort(key=lambda r: r[0])
    table = [[f"BK{i:05d}", *r] for i, r in enumerate(out, 1)]
    for r in rng.sample(table, COPIES):                       # exported twice
        table.insert(rng.randrange(len(table)), list(r))
    return table


def as_csv() -> bytes:
    text = io.StringIO()
    w = csv.writer(text, lineterminator="\n")
    w.writerow(COLUMNS)
    w.writerows(rows())
    return text.getvalue().encode("utf-8")


if __name__ == "__main__":
    path_of("brindlewick").parent.mkdir(exist_ok=True)
    path_of("brindlewick").write_bytes(as_csv())
    print(path_of("brindlewick"))
