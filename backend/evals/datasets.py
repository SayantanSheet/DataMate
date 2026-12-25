"""The three files, read with plain pandas and explicit formats.

On purpose this does not use DataMate's own loader: if the loader misreads a file, the
references stay right and the eval shows the mistake.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data"
FILES = {
    "superstore": ("Sample - Superstore.csv",
                   {"encoding": "cp1252"}, "%m/%d/%Y"),
    "train": ("train.csv", {"encoding": "utf-8"}, "%d/%m/%Y"),
    "penguins": ("penguins.csv", {}, None),
    "brindlewick": ("brindlewick.csv", {}, "%Y-%m-%d"),      # made by make_v2_data.py
}
# The exact files the references were checked on: another download could give other answers.
SHA256 = {
    "superstore": "58fb59c63089e564d835e4aabe19d371757de1137a5bf1888243ae386c4b7a97",
    "train": "dbb0f167b27ccf02d7ff8cb0446a9abc6dbc3522e83cf9daa6939801acfdd196",
    "penguins": "f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93",
    "brindlewick": "41f209f1aff4cd8ba4a5b4969fffdbd8f8b3acaf1f1d9e38dcd619f9876672cd",
}


def path_of(name: str) -> Path:
    return DATA / FILES[name][0]


def sha256_of(name: str) -> str:
    return hashlib.sha256(path_of(name).read_bytes()).hexdigest()


@lru_cache
def frame(name: str) -> pd.DataFrame:
    _, options, dates = FILES[name]
    df = pd.read_csv(path_of(name), dtype={"Postal Code": str}, **options)
    if dates:
        for column in ("Order Date", "Ship Date", "booked_on", "hire_start", "hire_end"):
            if column in df:
                df[column] = pd.to_datetime(df[column], format=dates)
    if "Product Name" in df:
        df["Product Name"] = df["Product Name"].str.replace("\xa0", " ").str.strip()
    return df
