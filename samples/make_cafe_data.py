"""Makes the sample data: sales of "Tamarind Lane Cafés", a chain that does not exist.

    python samples/make_cafe_data.py       # writes samples/cafe_sales.csv, always the same bytes

Everything is invented: branches, prices, orders. Only Python's `random` is used, with a fixed seed.
Built in on purpose, so that questions have something to find: cold drinks sell in summer, one city
opened later, delivery grows, weekends are busier, bakery costs too much in one city, some ratings
are missing.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import random
from pathlib import Path

SEED, ROWS = 4182, 4000
START, END = dt.date(2024, 1, 1), dt.date(2025, 12, 31)
CITIES = {"Kolkata": 26, "Bengaluru": 24, "Mumbai": 21, "Delhi": 17, "Jaipur": 12}
JAIPUR_OPENS = dt.date(2024, 7, 1)
# category -> items with price in rupees, and the share of the price that is cost
MENU = {
    "Coffee": ({"Filter Coffee": 120, "Cappuccino": 190, "Café Mocha": 240}, 0.34),
    "Tea": ({"Masala Chai": 80, "Darjeeling Tea": 150, "Lemon Tea": 110}, 0.28),
    "Cold Drinks": ({"Cold Brew": 220, "Mango Shake": 210, "Lime Soda": 130}, 0.36),
    "Bakery": ({"Butter Croissant": 160, "Banana Bread": 140, "Chocolate Brownie": 170}, 0.52),
    "Meals": ({"Paneer Sandwich": 260, "Pasta Bowl": 340, "Veg Thali": 380}, 0.47),
}
WEIGHT = {"Coffee": 30, "Tea": 22, "Cold Drinks": 14, "Bakery": 18, "Meals": 16}
COLUMNS = ["Order ID", "Order Date", "City", "Category", "Item", "Channel", "Units", "Revenue (INR)",
           "Cost (INR)", "Rating"]


def pick(rng: random.Random, weights: dict[str, float]) -> str:
    return rng.choices(list(weights), list(weights.values()))[0]


def order(rng: random.Random) -> list:
    days = (END - START).days + 1
    while True:
        day = START + dt.timedelta(days=rng.randrange(days))
        growth = 0.62 + 0.38 * (day - START).days / days
        if rng.random() < growth * (1.0 if day.weekday() >= 5 else 0.72):
            break
    city = pick(rng, {c: w for c, w in CITIES.items() if c != "Jaipur" or day >= JAIPUR_OPENS})
    summer = day.month in (4, 5, 6)
    category = pick(rng, WEIGHT | {"Cold Drinks": 34 if summer else 9 if day.month in (12, 1) else 14})
    items, cost_share = MENU[category]
    item = rng.choice(list(items))
    online = 0.18 + 0.24 * (day - START).days / days
    channel = pick(rng, {"Dine-in": 0.62 - online / 2, "Takeaway": 0.38 - online / 2, "Delivery": online})
    units = rng.choices([1, 2, 3, 4, 6, 10], [34, 30, 16, 11, 6, 3])[0]
    price = items[item] * (1.06 if day.year == 2025 else 1.0) * (1.1 if city == "Mumbai" else 1.0)
    revenue = round(units * price * rng.choice([1, 1, 1, 0.9]), 2)
    share = cost_share + (0.55 if category == "Bakery" and city == "Delhi" else 0) + rng.uniform(-0.04, 0.05)
    mood = 4.3 - (0.5 if channel == "Delivery" else 0) + (0.2 if city == "Jaipur" else 0)
    rating = min(5, max(1, round(rng.gauss(mood, 0.8)))) if rng.random() < 0.7 else ""
    return [day, city, category, item, channel, units, f"{revenue:.2f}", f"{revenue * share:.2f}", rating]


def as_csv() -> bytes:
    rng = random.Random(SEED)
    orders = sorted((order(rng) for _ in range(ROWS)), key=lambda o: o[0])
    text = io.StringIO()
    out = csv.writer(text, lineterminator="\n")
    out.writerow(COLUMNS)
    out.writerows([f"TL-{i:05d}", *o] for i, o in enumerate(orders, 1))
    return text.getvalue().encode("utf-8")


if __name__ == "__main__":
    path = Path(__file__).with_name("cafe_sales.csv")
    path.write_bytes(as_csv())
    print(path)
