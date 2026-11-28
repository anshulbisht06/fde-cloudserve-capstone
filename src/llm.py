"""The one place that calls the language model.

Groq and OpenRouter both offer an OpenAI-compatible API, so a single client works for either. The scripts use
chat(); the pipeline uses ModelClient, which adds what an unattended run needs (FR-13, NFR-07):

- pacing: requests and tokens per minute stay under the free tier, so the run is not stopped by rate limits;
- a response cache: the same prompt is answered once, so repeated tickets and reruns cost nothing;
- clear failures: every error becomes ModelUnavailable with a reason, so the caller escalates the ticket;
- a circuit breaker: after three failures in a row, calls pause for a minute and tickets go straight to a
  person, so a provider outage cannot stall the run for the timeout on every remaining ticket.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from collections import Counter, deque
from pathlib import Path

import openai
from openai import OpenAI

from src import config

FAILURES_BEFORE_PAUSE = 3
PAUSE_SECONDS = 60.0


def client_for(settings: config.ProviderSettings, timeout: float = 30.0, max_retries: int = 3) -> OpenAI:
    """OpenAI-compatible client. The SDK retries rate limits (429), timeouts and 5xx errors with backoff."""
    return OpenAI(api_key=settings.api_key, base_url=settings.base_url,
                  timeout=timeout, max_retries=max_retries)


def is_reasoning_model(model: str) -> bool:
    return model.startswith("openai/gpt-oss")


def request_options(settings: config.ProviderSettings, *, max_tokens: int,
                    temperature: float | None = None, reasoning_effort: str | None = None) -> dict:
    """Provider-specific request arguments, kept separate so they can be tested without a network call."""
    options: dict = {"model": settings.model}
    if settings.name == "groq":
        options["max_completion_tokens"] = max_tokens
        if is_reasoning_model(settings.model):
            options["reasoning_effort"] = reasoning_effort or config.REASONING_EFFORT
            # Groq-specific: leave the model's reasoning out of the reply, so content holds only the answer
            options["extra_body"] = {"include_reasoning": False}
    else:
        options["max_tokens"] = max_tokens
    if temperature is not None:
        options["temperature"] = temperature
    return options


def chat(messages: list[dict], *, provider_name: str | None = None, max_tokens: int = 1024,
         temperature: float | None = None, timeout: float = 30.0) -> dict:
    """Send one chat request and return the reply text with the details needed for logging."""
    settings = config.provider(provider_name)
    client = client_for(settings, timeout=timeout)
    if temperature is None:
        temperature = config.TEMPERATURE
    started = time.perf_counter()
    response = client.chat.completions.create(
        messages=messages, **request_options(settings, max_tokens=max_tokens, temperature=temperature),
    )
    choice = response.choices[0]
    return {
        "text": choice.message.content or "",
        "finish_reason": choice.finish_reason,
        "provider": settings.name,
        "model": response.model or settings.model,
        "latency_s": round(time.perf_counter() - started, 3),
        "usage": response.usage.model_dump() if response.usage else None,
    }


def available_models(provider_name: str | None = None) -> list[str]:
    """Model IDs that the configured key can use, as the provider reports them."""
    settings = config.provider(provider_name)
    return sorted(model.id for model in client_for(settings).models.list())


def _retry_after(error) -> float | None:
    """Seconds the provider asked us to wait: Retry-After ('7' or '7.5'), or Groq's reset hints ('7.66s',
    '1m3.5s', '450ms'). None if the response says nothing usable. Capped at a minute."""
    headers = getattr(getattr(error, "response", None), "headers", None) or {}
    for name in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
        value = str(headers.get(name) or "").strip()
        if not value:
            continue
        try:
            return min(60.0, float(value))
        except ValueError:
            pass
        total, found = 0.0, False
        for amount, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|m|s|h)", value):
            found = True
            total += float(amount) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
        if found:
            return min(60.0, total)
    return None


class ModelUnavailable(RuntimeError):
    """The model could not answer. kind is one of: rate_limited, timeout, unreachable, auth, bad_request,
    provider_error, paused, other."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


class _Cache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._db.execute("CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, response TEXT, created TEXT)")

    def get(self, key: str) -> dict | None:
        row = self._db.execute("SELECT response FROM responses WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, response: dict) -> None:
        self._db.execute("INSERT OR REPLACE INTO responses VALUES (?, ?, datetime('now'))", (key, json.dumps(response)))
        self._db.commit()


class ModelClient:
    def __init__(self, provider_name: str | None = None, *, use_cache: bool = True, cache_path: Path | None = None,
                 client: OpenAI | None = None, clock=time.monotonic, sleep=time.sleep):
        self.settings = config.provider(provider_name)  # raises ConfigError when the key or model is missing
        # retries are done here rather than inside the library, so every wait is counted (NFR-01) and visible
        self._client = client or client_for(self.settings, timeout=config.LLM_TIMEOUT_SECONDS, max_retries=0)
        self._cache = _Cache(cache_path or config.LLM_CACHE_PATH) if use_cache else None
        self._clock, self._sleep = clock, sleep
        self._window: deque[tuple[float, int]] = deque()  # (time, tokens) of requests in the last minute
        self._failures_in_a_row = 0
        self._paused_until = 0.0
        self.json_mode = True  # turned off for good if the provider rejects response_format
        self.stats: Counter = Counter()

    @property
    def model(self) -> str:
        return self.settings.model

    def _pace(self, estimated_tokens: int) -> None:
        """Wait until another request fits inside the per-minute request and token limits."""
        while True:
            now = self._clock()
            while self._window and now - self._window[0][0] >= 60.0:
                self._window.popleft()
            used = sum(tokens for _, tokens in self._window)
            if len(self._window) < config.LLM_REQUESTS_PER_MINUTE and \
                    (used + estimated_tokens <= config.LLM_TOKENS_PER_MINUTE or not self._window):
                return
            wait = max(0.5, 60.0 - (now - self._window[0][0]))
            self.stats["waited_seconds"] += round(wait, 1)
            self._sleep(wait)

    def _wait_before_retry(self, seconds: float, counter: str) -> None:
        self.stats[counter] += 1
        self.stats["waited_seconds"] += round(seconds, 1)
        self._sleep(seconds)

    def _fail(self, kind: str, message: str) -> ModelUnavailable:
        self.stats["failures"] += 1
        self._failures_in_a_row += 1
        if self._failures_in_a_row >= FAILURES_BEFORE_PAUSE:
            self._paused_until = self._clock() + PAUSE_SECONDS
        return ModelUnavailable(kind, message)

    def complete(self, messages: list[dict], *, max_tokens: int, json_output: bool = False) -> dict:
        """The model's reply to messages, as {text, model, usage, latency_s, cached}. Raises ModelUnavailable."""
        options = request_options(self.settings, max_tokens=max_tokens, temperature=config.TEMPERATURE)
        key = hashlib.sha256(json.dumps([options, messages, json_output], sort_keys=True,
                                        default=str).encode("utf-8")).hexdigest()
        if self._cache and (hit := self._cache.get(key)) is not None:
            self.stats["cache_hits"] += 1
            return {**hit, "cached": True}
        if self._clock() < self._paused_until:
            self.stats["skipped_while_paused"] += 1
            raise ModelUnavailable("paused", "the model provider failed repeatedly; calls are paused for a minute")

        # the provider counts a request's full token allowance, so pace on prompt plus max_tokens
        estimated = len(json.dumps(messages)) // 4 + max_tokens
        if json_output and self.json_mode:
            options["response_format"] = {"type": "json_object"}
        attempts = 1 + max(0, config.LLM_MAX_RETRIES)
        started = time.perf_counter()
        for attempt in range(attempts):
            self._pace(estimated)
            last = attempt + 1 == attempts
            try:
                response = self._client.chat.completions.create(messages=messages, **options)
                break
            except openai.BadRequestError as error:
                if "response_format" in options and "response_format" in str(error).lower():
                    self.json_mode = False  # this provider or model does not take response_format: ask in words
                    return self.complete(messages, max_tokens=max_tokens, json_output=json_output)
                raise self._fail("bad_request", f"the provider rejected the request: {error}") from error
            except openai.RateLimitError as error:
                if last:
                    raise self._fail("rate_limited", "the provider's rate limit was reached and retries ran out") \
                        from error
                self._wait_before_retry(_retry_after(error) or min(30.0, 2.0 * 2 ** attempt), "rate_limit_retries")
            except openai.APITimeoutError as error:
                if last or attempt >= 1:  # one retry for a timeout or a dropped connection
                    raise self._fail("timeout", f"no reply within {config.LLM_TIMEOUT_SECONDS:.0f} seconds") \
                        from error
                self._wait_before_retry(1.0, "connection_retries")
            except openai.APIConnectionError as error:
                if last or attempt >= 1:
                    raise self._fail("unreachable", "the model provider could not be reached") from error
                self._wait_before_retry(1.0, "connection_retries")
            except (openai.AuthenticationError, openai.PermissionDeniedError) as error:
                raise self._fail("auth", "the API key was refused; check it in .env") from error
            except openai.APIStatusError as error:
                if last or error.status_code < 500:
                    raise self._fail("provider_error", f"the provider returned an error ({error.status_code})") \
                        from error
                self._wait_before_retry(min(10.0, 2.0 * 2 ** attempt), "server_error_retries")
            except Exception as error:  # anything else must still not stop the run
                raise self._fail("other", f"unexpected error calling the model: {error}") from error

        self._failures_in_a_row = 0
        usage = response.usage.model_dump() if response.usage else {}
        tokens = int(usage.get("total_tokens") or estimated)
        self._window.append((self._clock(), tokens))
        self.stats["requests"] += 1
        self.stats["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        self.stats["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        choice = response.choices[0]
        result = {"text": choice.message.content or "", "finish_reason": choice.finish_reason,
                  "model": response.model or self.settings.model, "usage": usage,
                  "latency_s": round(time.perf_counter() - started, 3)}
        if self._cache and result["text"].strip():
            self._cache.put(key, result)
        return {**result, "cached": False}
