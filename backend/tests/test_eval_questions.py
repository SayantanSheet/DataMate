"""The eval questions and their references: counts, languages, no ties, exact data files."""

import collections

import pytest

from datamate.agent.graph import detect_language
from evals import questions_dev, questions_heldout
from evals.datasets import SHA256, frame, path_of, sha256_of
from evals.spec import SKILLS, Items, Refuse, Winner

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
