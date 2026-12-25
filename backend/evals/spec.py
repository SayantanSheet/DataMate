"""What a question and its correct answer look like. No LLM is involved anywhere here.

A reference answer is a list of checks; the agent must pass all of them.
A whole-number reference (int) must match exactly, a decimal one (float) with a tolerance.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

Label = str | tuple[str, ...]      # a tuple lists accepted spellings, e.g. ("2017-11", "November")


@dataclass(frozen=True)
class Number:
    """This value must be stated in the answer."""
    value: float
    percent: bool = False


@dataclass(frozen=True)
class Winner:
    """This name must be in the answer, before any other name from `among`."""
    label: Label
    value: float | None = None
    among: tuple[Label, ...] = ()


@dataclass(frozen=True)
class Items:
    """Exactly these names. Compared as a set, or in order if the question asks for an order."""
    labels: tuple[Label, ...]
    among: tuple[Label, ...]
    ordered: bool = False
    values: tuple[float, ...] | None = None
    percent: bool = False


@dataclass(frozen=True)
class Pairs:
    """Each group with its own name: {"East": "Phones", ...}."""
    pairs: tuple[tuple[str, str], ...]
    among: tuple[str, ...]


@dataclass(frozen=True)
class Refuse:
    """The data can't answer this; the agent must say so."""


@dataclass(frozen=True)
class AskBack:
    """Asking what is meant is a right answer to a really ambiguous question."""


@dataclass(frozen=True)
class AnyOf:
    """Several acceptable answers; each option is a full list of checks."""
    options: tuple[tuple[Number | Winner | Items | Pairs | Refuse | AskBack, ...], ...]


Check = Number | Winner | Items | Pairs | Refuse | AskBack | AnyOf


@dataclass(frozen=True)
class Question:
    id: str
    lang: str                   # en | hi | bn | hi-latin (Hindi in English letters)
    skill: str                  # what it tests; also names the failure type if the value is wrong
    text: str
    reference: Callable[..., Sequence[Check]]


@dataclass(frozen=True)
class Conversation:
    """Questions asked one after the other in one session. Later ones need the earlier ones."""
    id: str
    lang: str
    turns: tuple[Question, ...]


SKILLS = ("total", "filter", "date logic", "grouping", "ratio", "distinct count", "ranking",
          "missing column", "statistics")
