"""The eval questions and their references: counts, languages, no ties, exact data files."""

import collections
import hashlib

import pytest

from datamate.agent.graph import detect_language
from evals import questions_dev, questions_followup, questions_heldout, questions_v2
from evals.datasets import SHA256, frame, path_of, sha256_of
from evals.spec import SKILLS, AnyOf, Items, Refuse, Winner

SETS = {"superstore": questions_dev.QUESTIONS, **questions_heldout.SETS}


def test_counts_and_languages():
    count = {n: collections.Counter(q.lang.split("-")[0] for q in qs) for n, qs in SETS.items()}
    assert count["superstore"] == {"en": 28, "hi": 8, "bn": 4}
    assert sum(count["train"].values()) == 10 and sum(count["penguins"].values()) == 8
    every = [q for qs in SETS.values() for q in qs]
    assert len({q.id for q in every}) == len({q.text for q in every}) == 58
    for q in every:
        assert q.skill in SKILLS
        assert detect_language(q.text) == {"hi-latin": "en"}.get(q.lang, q.lang), q.id


@pytest.mark.parametrize("name", SETS)
def test_references(name):
    if not path_of(name).exists():
        pytest.skip(f"{path_of(name).name} is not downloaded")
    assert sha256_of(name) == SHA256[name], "this is not the file the references were checked on"
    for q in SETS[name]:
        checks = q.reference(frame(name))
        assert checks, q.id
        assert any(isinstance(c, Refuse) for c in checks) == (q.skill == "missing column"), q.id
        for c in checks:
            if isinstance(c, Items):
                assert set(c.labels) <= set(c.among), q.id
                if c.ordered:     # an order is only fair without ties
                    assert len(set(c.values)) == len(c.values), q.id
            if isinstance(c, Winner) and c.among:
                assert c.label in c.among, q.id


def test_followup_cases():
    cases = questions_followup.CONVERSATIONS
    assert len(cases) == 6 and {c.lang for c in cases} == {"en", "hi", "bn"}
    if not path_of("superstore").exists():
        pytest.skip("the main file is not downloaded")
    for c in cases:
        assert 2 <= len(c.turns) <= 3
        assert [t.id for t in c.turns] == [f"{c.id}.{i + 1}" for i in range(len(c.turns))]
        assert all(t.reference(frame("superstore")) and t.lang == c.lang for t in c.turns)


def test_v2_data_is_always_the_same_file(monkeypatch, tmp_path):
    from evals import datasets, make_v2_data
    data = make_v2_data.as_csv()
    assert hashlib.sha256(data).hexdigest() == SHA256["brindlewick"]
    (tmp_path / "brindlewick.csv").write_bytes(data)
    monkeypatch.setattr(datasets, "DATA", tmp_path)
    datasets.frame.cache_clear()
    try:
        d = datasets.frame("brindlewick")
        assert len(d) == 2453 and len(questions_v2.QUESTIONS) == 20
        langs = collections.Counter(q.lang for q in questions_v2.QUESTIONS)
        assert langs == {"en": 15, "hi": 3, "bn": 2}
        cases = questions_v2.CONVERSATIONS
        assert collections.Counter(c.lang for c in cases) == {"en": 3, "hi": 1, "bn": 1}
        assert all([t.id for t in c.turns] == [f"{c.id}.{i}" for i in (1, 2, 3)] for c in cases)
        for q in [*questions_v2.QUESTIONS, *(t for c in cases for t in c.turns)]:
            assert detect_language(q.text) == q.lang and q.skill in SKILLS, q.id
            checks = q.reference(d)
            flat = [c for x in checks for c in (sum(x.options, ()) if isinstance(x, AnyOf) else (x,))]
            assert flat, q.id
            assert any(isinstance(c, Refuse) for c in flat) == (q.skill == "missing column"), q.id
    finally:
        datasets.frame.cache_clear()
