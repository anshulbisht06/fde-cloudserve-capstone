"""The pipeline's model client (FR-13, NFR-07): pacing under the free tier, the response cache, clear failure
reasons, and a pause after repeated failures. A fake provider and a fake clock stand in for the network."""
from types import SimpleNamespace

import httpx
import openai
import pytest

from src import config
from src.llm import FAILURES_BEFORE_PAUSE, ModelClient, ModelUnavailable

REQUEST = httpx.Request("POST", "https://api.example/v1/chat/completions")


class FakeProvider:
    def __init__(self, behaviours=None):
        self.behaviours = list(behaviours or [])
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, messages, **options):
        self.calls.append(options)
        behaviour = self.behaviours.pop(0) if self.behaviours else "ok"
        if isinstance(behaviour, Exception):
            raise behaviour
        usage = SimpleNamespace(model_dump=lambda: {"prompt_tokens": 900, "completion_tokens": 300, "total_tokens": 1200})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"can_answer": false}'),
                                                        finish_reason="stop")], model="openai/gpt-oss-20b", usage=usage)


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(config, "provider", lambda name=None: config.ProviderSettings(
        "groq", "test-key", "https://api.example/v1", "openai/gpt-oss-20b"))


def client(provider, tmp_path, clock=None, cache=False):
    clock = clock or FakeClock()
    return ModelClient(client=provider, use_cache=cache, cache_path=tmp_path / "cache.db", clock=clock, sleep=clock.sleep)


MESSAGES = [{"role": "user", "content": "hello"}]


def test_a_reply_comes_back_with_usage_and_json_mode(tmp_path):
    provider = FakeProvider()
    result = client(provider, tmp_path).complete(MESSAGES, max_tokens=500, json_output=True)
    assert result["text"] == '{"can_answer": false}' and not result["cached"]
    assert provider.calls[0]["response_format"] == {"type": "json_object"}
    assert provider.calls[0]["max_completion_tokens"] == 500


def test_the_same_prompt_is_answered_from_the_cache(tmp_path):
    provider = FakeProvider()
    first = client(provider, tmp_path, cache=True)
    first.complete(MESSAGES, max_tokens=500)
    second = client(provider, tmp_path, cache=True)
    assert second.complete(MESSAGES, max_tokens=500)["cached"] and len(provider.calls) == 1
    assert second.stats["cache_hits"] == 1


def test_requests_are_paced_under_the_token_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LLM_TOKENS_PER_MINUTE", 2500)
    clock = FakeClock()
    model = client(FakeProvider(), tmp_path, clock=clock)
    for i in range(3):  # each request uses 1,200 tokens: the third must wait for the first to leave the minute
        model.complete([{"role": "user", "content": f"q{i}"}], max_tokens=200)
    assert clock.slept and model.stats["waited_seconds"] > 0


@pytest.mark.parametrize("error,kind", [
    (openai.APIConnectionError(request=REQUEST), "unreachable"),
    (openai.APITimeoutError(request=REQUEST), "timeout"),
    (openai.RateLimitError("slow down", response=httpx.Response(429, request=REQUEST), body=None), "rate_limited"),
    (openai.AuthenticationError("bad key", response=httpx.Response(401, request=REQUEST), body=None), "auth"),
    (openai.InternalServerError("oops", response=httpx.Response(500, request=REQUEST), body=None), "provider_error"),
    (ValueError("strange"), "other"),
])
def test_every_failure_becomes_a_reason(tmp_path, error, kind):
    with pytest.raises(ModelUnavailable) as caught:  # the same error on every attempt
        client(FakeProvider([error] * 5), tmp_path).complete(MESSAGES, max_tokens=100)
    assert caught.value.kind == kind


def test_a_rate_limit_is_waited_out_and_counted(tmp_path):
    limited = openai.RateLimitError("slow down", response=httpx.Response(429, request=REQUEST,
                                                                         headers={"retry-after": "3"}), body=None)
    clock = FakeClock()
    model = client(FakeProvider([limited]), tmp_path, clock=clock)
    assert model.complete(MESSAGES, max_tokens=100)["text"]
    assert model.stats["rate_limit_retries"] == 1 and 3 in clock.slept and model.stats["waited_seconds"] >= 3


def test_groq_style_reset_hints_are_understood():
    from src.llm import _retry_after

    def limited(headers):
        return openai.RateLimitError("x", response=httpx.Response(429, request=REQUEST, headers=headers), body=None)
    assert _retry_after(limited({"x-ratelimit-reset-tokens": "7.66s"})) == pytest.approx(7.66)
    assert _retry_after(limited({"x-ratelimit-reset-tokens": "0m45.5s"})) == pytest.approx(45.5)
    assert _retry_after(limited({"x-ratelimit-reset-tokens": "1m3.5s"})) == 60.0  # capped at a minute
    assert _retry_after(limited({"x-ratelimit-reset-requests": "450ms"})) == pytest.approx(0.45)
    assert _retry_after(limited({})) is None


def test_a_dropped_connection_is_retried_once(tmp_path):
    provider = FakeProvider([openai.APIConnectionError(request=REQUEST)])
    model = client(provider, tmp_path)
    assert model.complete(MESSAGES, max_tokens=100)["text"] and len(provider.calls) == 2
    assert model.stats["connection_retries"] == 1


def test_repeated_failures_pause_calls_then_retry(tmp_path):
    clock = FakeClock()
    down = openai.APIConnectionError(request=REQUEST)
    provider = FakeProvider([down] * (2 * FAILURES_BEFORE_PAUSE))  # each call tries twice
    model = client(provider, tmp_path, clock=clock)
    for _ in range(FAILURES_BEFORE_PAUSE):
        with pytest.raises(ModelUnavailable):
            model.complete(MESSAGES, max_tokens=100)
    with pytest.raises(ModelUnavailable) as caught:
        model.complete(MESSAGES, max_tokens=100)
    assert caught.value.kind == "paused" and len(provider.calls) == 2 * FAILURES_BEFORE_PAUSE
    clock.now += 61  # after the pause, the provider is tried again (and is back)
    assert model.complete(MESSAGES, max_tokens=100)["text"]


def test_json_mode_is_dropped_if_the_provider_rejects_it(tmp_path):
    rejected = openai.BadRequestError("response_format is not supported",
                                      response=httpx.Response(400, request=REQUEST), body=None)
    provider = FakeProvider([rejected])
    model = client(provider, tmp_path)
    assert model.complete(MESSAGES, max_tokens=100, json_output=True)["text"]
    assert "response_format" in provider.calls[0] and "response_format" not in provider.calls[1]
    assert model.json_mode is False
