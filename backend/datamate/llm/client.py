"""Ask Groq for a JSON answer.

Free plan (checked 2026-12-23): 8,000 tokens a minute and 100 requests a day per model.
Before a call we wait if the minute's budget is too small; when a model's daily limit is
reached, or it keeps failing, the next model in the chain is used.
"""

from __future__ import annotations

import json
import logging
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..store import Store, cache_key

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """No usable answer; the message is safe to show."""


class RateLimitError(LLMError):
    """The daily limit is used up (or the wait would be too long)."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after       # seconds until a model can be used again


class AuthError(LLMError):
    """The API key was rejected: trying other models won't help."""


@dataclass
class TokenMeter:
    """Tokens for one question. Cache hits cost nothing and are counted apart."""

    models: dict[str, dict[str, int]] = field(default_factory=dict)
    cache_hits: int = 0

    def add(self, model: str, prompt: int, completion: int) -> None:
        m = self.models.setdefault(model, {"calls": 0, "prompt": 0, "completion": 0, "total": 0})
        m["calls"] += 1
        m["prompt"] += prompt
        m["completion"] += completion
        m["total"] += prompt + completion

    @property
    def total(self) -> int:
        return sum(m["total"] for m in self.models.values())

    @property
    def calls(self) -> int:
        return sum(m["calls"] for m in self.models.values())

    def to_dict(self) -> dict[str, Any]:
        return {"models": self.models, "calls": self.calls, "total": self.total,
                "cache_hits": self.cache_hits}


def parse_duration(value: str | None) -> float | None:
    """Groq reset headers: '2.355s', '14m24s', '1h2m3.5s', '850ms', or plain seconds."""
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        parts = re.findall(r"([\d.]+)\s*(ms|h|m|s)", value)
        scale = {"ms": 0.001, "h": 3600, "m": 60, "s": 1}
        return sum(float(n) * scale[u] for n, u in parts) if parts else None


def extract_json(text: str) -> dict:
    """The answer as a dict (tolerates ```json fences and <think> blocks)."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t).strip()
    try:
        data = json.loads(t, strict=False)   # strict=False: raw newlines inside code strings
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise
        data = json.loads(m.group(0), strict=False)
    if not isinstance(data, dict):
        raise json.JSONDecodeError("not a JSON object", t, 0)
    return data


def model_options(model: str, effort: str) -> dict[str, Any]:
    if "gpt-oss" in model:
        return {"reasoning_effort": effort}
    if "qwen3" in model:
        return {"reasoning_effort": "none"}
    return {}


class LLM:
    """`ask()` returns (answer dict, model used, came from the cache)."""

    def __init__(self, client: Any, models: tuple[str, ...], store: Store, *,
                 use_cache: bool = True, max_wait: float = 65.0, max_tries: int = 3,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.client, self.models, self.store = client, models, store
        self.use_cache, self.max_wait, self.max_tries = use_cache, max_wait, max_tries
        self.sleep, self.clock = sleep, clock
        self.meter = TokenMeter()
        self.file = ""       # hash of the file the questions are about; cached replies carry it
        self._tokens: dict[str, tuple[int, float]] = {}   # model -> (left, resets at)
        self._blocked_until: dict[str, float] = {}        # model -> daily limit resets at

    @classmethod
    def from_key(cls, api_key: str, models: tuple[str, ...], store: Store, **kw: Any) -> LLM:
        from groq import Groq

        if not api_key:
            raise AuthError("GROQ_API_KEY is not set in .env")
        return cls(Groq(api_key=api_key, max_retries=0, timeout=60), models, store, **kw)

    def ask(self, messages: list[dict], *, max_tokens: int = 3000, temperature: float = 0.0,
            effort: str = "medium") -> tuple[dict, str, bool]:
        def key(model: str) -> str:
            return cache_key("llm", {"model": model, "messages": messages, "effort": effort,
                                     "max_tokens": max_tokens, "temperature": temperature})

        if self.use_cache:
            for model in self.models:
                hit = self.store.cache_get(key(model))
                if hit is not None:
                    self.meter.cache_hits += 1
                    return hit, model, True
        errors: list[LLMError] = []
        for model in self.models:
            try:
                data = self._ask_model(model, messages, max_tokens, temperature, effort)
            except AuthError:
                raise
            except LLMError as e:
                log.warning("%s: %s; trying the next model", model, e)
                errors.append(e)
                continue
            if self.use_cache:
                self.store.cache_set(key(model), data, self.file)
            return data, model, False
        if errors and all(isinstance(e, RateLimitError) for e in errors):
            waits = [self._blocked_until[m] - self.clock() for m in self.models if m in self._blocked_until]
            raise RateLimitError("all Groq models have reached their limits; try again later",
                                 max(0.0, min(waits)) if waits else None)
        raise LLMError("all Groq models failed: " + "; ".join(str(e)[:150] for e in errors))

    def _ask_model(self, model: str, messages: list[dict], max_tokens: int, temperature: float,
                   effort: str) -> dict:
        if self._blocked_until.get(model, 0) > self.clock():
            raise RateLimitError("daily limit reached")
        # Hindi/Bengali use more tokens per character than English: assume 1 per 2.5
        need = int(sum(len(m["content"]) for m in messages) / 2.5) + max_tokens // 2
        last = "no answer"
        for attempt in range(self.max_tries):
            self._wait_for_budget(model, need)
            try:
                raw = self.client.chat.completions.with_raw_response.create(
                    model=model, messages=messages, temperature=temperature,
                    max_completion_tokens=max_tokens, response_format={"type": "json_object"},
                    **model_options(model, effort))
            except Exception as e:  # groq raises many types; decide by the status code
                last = self._handle_error(e, model, attempt)
                continue
            self._read_headers(model, raw.headers)
            resp = raw.parse()
            if resp.usage:
                self.meter.add(model, resp.usage.prompt_tokens, resp.usage.completion_tokens)
            try:
                return extract_json(resp.choices[0].message.content)
            except (json.JSONDecodeError, RecursionError):
                last = "the answer was not valid JSON"
        raise LLMError(last)

    def _handle_error(self, e: Exception, model: str, attempt: int) -> str:
        """Sleep and return a message if a retry makes sense; raise if not."""
        status = getattr(e, "status_code", None)
        text = f"{status or type(e).__name__}: {str(e).splitlines()[0][:150] if str(e) else ''}"
        if status in (401, 403):
            raise AuthError("Groq rejected the API key; check GROQ_API_KEY in .env") from None
        if status == 429:
            headers = getattr(getattr(e, "response", None), "headers", None) or {}
            wait = parse_duration(headers.get("retry-after"))
            wait = 2.0 * 2**attempt if wait is None else wait
            if wait > self.max_wait:
                self._blocked_until[model] = self.clock() + wait
                raise RateLimitError(f"limit reached, resets in {wait / 60:.0f} min") from None
        elif status == 400 and "json" in str(e).lower():   # json_validate_failed
            wait = 0.5
        elif status is None or status >= 500 or status == 408:
            wait = 1.5 * 2**attempt
        else:
            raise LLMError(text) from None
        if attempt + 1 < self.max_tries:
            self.sleep(wait + random.uniform(0.1, 0.5))
        return text

    def _read_headers(self, model: str, headers: Any) -> None:
        left = headers.get("x-ratelimit-remaining-tokens")
        if left is not None:
            reset = parse_duration(headers.get("x-ratelimit-reset-tokens")) or 60.0
            self._tokens[model] = (int(float(left)), self.clock() + reset)

    def _wait_for_budget(self, model: str, need: int) -> None:
        left, reset_at = self._tokens.get(model, (need, 0.0))
        wait = reset_at - self.clock()
        if need > left and wait > 0:
            log.info("%s: waiting %.0f s for the per-minute token budget", model, wait)
            self.sleep(min(wait + 0.5, 61.0))
            self._tokens.pop(model, None)
