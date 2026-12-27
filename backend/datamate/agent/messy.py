"""Messy data: names typed in different ways, and rows that are exact copies.

The profile finds them. The model is told, but the combining is done here, by a few visible lines in
front of its program, so that the note under the answer is true. The user's file is never changed.
A file without such problems goes through here untouched: same prompts, same code.
"""

from __future__ import annotations

import ast
import json
from typing import Any

from .filters import read
from .labels import mentioned

PREFIX = "# Spellings that differ only in upper/lower case or spaces are combined. The file is not changed.\n"
COMBINE = PREFIX + """for column in {columns}:
    spelling = df[column].value_counts().index.to_series()        # the most common one first
    spelling = spelling.groupby(spelling.str.split().str.join(' ').str.casefold()).first()
    df[column] = df[column].str.split().str.join(' ').str.casefold().map(spelling.str.split().str.join(' '))
"""
SAID = {
    "one": {"en": '{column} has {n} spellings of "{name}" ({others}); ',
            "hi": '{column} में "{name}" {n} तरह से लिखा है ({others}); ',
            "bn": '{column}-এ "{name}" {n} ভাবে লেখা আছে ({others}); '},
    "many": {"en": '{column} has different spellings of {groups} names, for example {n} of "{name}" ({others}); ',
             "hi": '{column} में {groups} नाम अलग-अलग तरह से लिखे हैं, जैसे "{name}" {n} तरह से ({others}); ',
             "bn": '{column}-এ {groups}টি নাম আলাদা আলাদা ভাবে লেখা আছে, যেমন "{name}" {n} ভাবে ({others}); '},
    True: {"en": "they were combined.", "hi": "इन्हें एक माना गया।", "bn": "এগুলোকে এক ধরা হয়েছে।"},
    False: {"en": "they were kept apart.", "hi": "इन्हें अलग-अलग रखा गया।", "bn": "এগুলোকে আলাদা রাখা হয়েছে।"},
    "copies": {"en": "{n} rows of the file are exact copies of other rows", "hi": "फ़ाइल की {n} पंक्तियाँ दूसरी पंक्तियों की हूबहू नक़ल हैं",
               "bn": "ফাইলের {n}টি সারি অন্য সারির হুবহু নকল"},
    "copy": {"en": "1 row of the file is an exact copy of another row", "hi": "फ़ाइल की 1 पंक्ति दूसरी पंक्ति की हूबहू नक़ल है",
             "bn": "ফাইলের 1টি সারি অন্য সারির হুবহু নকল"},
    "one counted": {"en": "; it was counted too.", "hi": "; इसे भी गिना गया।", "bn": "; এটিও গোনা হয়েছে।"},
    "one removed": {"en": "; it was left out.", "hi": "; इसे छोड़ दिया गया।", "bn": "; এটি বাদ দেওয়া হয়েছে।"},
    "counted": {"en": "; they were counted too.", "hi": "; इन्हें भी गिना गया।", "bn": "; এগুলোও গোনা হয়েছে।"},
    "removed": {"en": "; they were left out.", "hi": "; इन्हें छोड़ दिया गया।", "bn": "; এগুলো বাদ দেওয়া হয়েছে।"},
    "": {"en": ".", "hi": "।", "bn": "।"}}


def spellings(profile: dict) -> dict[str, dict]:
    return {m["column"]: m for m in profile.get("messy", {}).get("spellings", [])}


def used_columns(code: str, profile: dict) -> list[str]:
    """The columns with different spellings that this program uses."""
    known = spellings(profile)
    if not known:
        return []
    try:
        nodes = list(ast.walk(ast.parse(code)))
    except (SyntaxError, ValueError, RecursionError):
        return []
    named = {n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    named |= {n.attr for n in nodes if isinstance(n, ast.Attribute)}
    return [c for c in known if c in named]


def combined(code: str, profile: dict, keep: bool) -> str:
    """The program as it runs. `keep`: the question is about the spellings themselves."""
    columns = [] if keep or PREFIX in code else used_columns(code, profile)
    return COMBINE.replace("{columns}", repr(columns)) + code if columns else code


def notes(code: str, profile: dict, keep: bool, question: str, result: Any, language: str) -> list[str]:
    """What the user should know about the data behind this answer."""
    out = []
    text = f"{question} {json.dumps(result, ensure_ascii=False, default=str)[:20000]}"
    for c in used_columns(code, profile):
        m = spellings(profile)[c]
        name, *others = next((e for e in m["examples"] if mentioned(e[0], text)), m["examples"][0])
        listed = ", ".join(f'"{o}"' for o in others[:4]) + (", …" if len(others) > 4 else "")
        out.append(SAID["one" if m["groups"] == 1 else "many"][language].format(
            column=c, groups=m["groups"], n=len(others) + 1, name=name, others=listed) + SAID[not keep][language])
    if n := profile.get("messy", {}).get("copies", 0):
        types = {c["name"]: c["type"] for c in profile["columns"]}
        what = read(code, types).copies
        out.append(SAID["copy" if n == 1 else "copies"][language].format(n=f"{n:,}")
                   + SAID[f"one {what}" if n == 1 and what else what][language])
    return out
