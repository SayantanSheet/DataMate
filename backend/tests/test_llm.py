"""The Groq client against a fake API: fallback, limits, cache, tokens."""

from types import SimpleNamespace as NS

import pytest

from datamate.llm import LLM, AuthError, LLMError, RateLimitError
from datamate.llm.client import extract_json, parse_duration
from datamate.store import MemoryStore, redact

MSG = [{"role": "user", "content": "hi"}]


class ApiError(Exception):
    def __init__(self, status, headers=None, text="problem"):
        super().__init__(text)
        self.status_code, self.response = status, NS(headers=headers or {})


def reply(text='{"a": 1}', headers=None):
    r = NS(usage=NS(prompt_tokens=100, completion_tokens=20),
           choices=[NS(message=NS(content=text))])
    return NS(headers=headers or {}, parse=lambda: r)


def make(script, **kw):
    """script: model -> list of replies/errors"""
    calls, sleeps = [], []

    def create(model, **params):
        calls.append(model)
        item = script[model].pop(0)
        if isinstance(item, Exception):
            raise item
        return item
    api = NS(chat=NS(completions=NS(with_raw_response=NS(create=create))))
    llm = LLM(api, tuple(script), kw.pop("store", MemoryStore()), sleep=sleeps.append,
              clock=lambda: 0.0, **kw)
    return llm, calls, sleeps


def test_answer_tokens_and_cache():
    llm, calls, _ = make({"m1": [reply()]})
    assert llm.ask(MSG) == ({"a": 1}, "m1", False)
    assert llm.ask(MSG) == ({"a": 1}, "m1", True)          # no second call
    assert calls == ["m1"] and llm.meter.total == 120 and llm.meter.cache_hits == 1


def test_no_cache_option():
    llm, calls, _ = make({"m1": [reply(), reply()]}, use_cache=False)
    llm.ask(MSG)
    llm.ask(MSG)
    assert len(calls) == 2


def test_daily_limit_uses_the_next_model_and_remembers():
    llm, calls, _ = make({"m1": [ApiError(429, {"retry-after": "864"})], "m2": [reply(), reply()]},
                         use_cache=False)
    assert llm.ask(MSG)[1] == "m2" and llm.ask(MSG)[1] == "m2"
    assert calls == ["m1", "m2", "m2"]


def test_short_limit_waits_and_retries():
    llm, calls, sleeps = make({"m1": [ApiError(429, {"retry-after": "3"}), reply()]})
    assert llm.ask(MSG)[1] == "m1" and 3 <= sleeps[0] < 4


def test_waits_for_the_minute_budget():
    h = {"x-ratelimit-remaining-tokens": "10", "x-ratelimit-reset-tokens": "20s"}
    llm, _, sleeps = make({"m1": [reply(headers=h), reply()]}, use_cache=False)
    llm.ask(MSG)
    llm.ask(MSG)
    assert sleeps == [20.5]


def test_bad_json_is_retried_then_falls_back():
    llm, calls, _ = make({"m1": [reply("no json")] * 3, "m2": [reply()]})
    assert llm.ask(MSG)[1] == "m2" and llm.meter.total == 480   # failed answers cost tokens too


def test_all_limited_wrong_key_and_total_failure():
    llm, _, _ = make({"m1": [ApiError(429, {"retry-after": "9999"})]})
    with pytest.raises(RateLimitError):
        llm.ask(MSG)
    llm, calls, _ = make({"m1": [ApiError(401)], "m2": [reply()]})
    with pytest.raises(AuthError):
        llm.ask(MSG)
    assert calls == ["m1"]
    llm, _, _ = make({"m1": [ApiError(500)] * 3})
    with pytest.raises(LLMError):
        llm.ask(MSG)


def test_helpers():
    assert parse_duration("14m24s") == 864 and parse_duration("850ms") == 0.85
    assert parse_duration("7") == 7 and parse_duration(None) is None
    assert extract_json('<think>x</think>```json\n{"code": "a\nb"}\n```') == {"code": "a\nb"}
    assert redact("x mongodb+srv://u:p@h/db y") == "x mongodb://*** y"


def test_cached_replies_know_their_file():
    llm, _, _ = make({"m1": [reply(), reply()]})
    llm.file = "digest"
    llm.ask([{"role": "user", "content": "x"}])
    assert set(llm.store.cache_files.values()) == {"digest"}
    llm.store.cache_delete_file("digest")
    assert llm.store.cache == {}
