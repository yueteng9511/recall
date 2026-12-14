import httpx
import pytest

from app.llm import LLMClient, LLMError
from app.llm.fake import FakeProvider
from app.llm.openai_compat import _is_daily, retry_after


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def named(name, replies):
    p = FakeProvider(replies)
    p.name = name
    return p


def test_retry_after_parsing():
    r = httpx.Response(429, headers={"retry-after": "7"}, text="{}")
    assert retry_after(r) == 7
    r = httpx.Response(429, text='{"error":{"details":[{"retryDelay": "31s"}]}}')
    assert retry_after(r) == 31
    r = httpx.Response(429, text="Rate limit reached. Please try again in 750ms.")
    assert retry_after(r) == 0.75
    assert retry_after(httpx.Response(503, text="busy")) is None
    assert _is_daily('{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}')
    assert _is_daily("Limit on tokens per day (TPD)") and not _is_daily("tokens per minute (TPM)")


def test_overloaded_primary_falls_back_then_cools_down(client):
    clock = Clock()
    a = named("a", [LLMError("OVERLOADED", "503")])
    b = named("b", ["one", "two"])
    llm = LLMClient([a, b], sleep=clock.sleep, clock=clock.now)
    assert llm.text("t", []) == "one"
    # a is cooling down: the next call goes straight to b without touching a
    assert llm.text("t", []) == "two" and len(a.calls) == 1


def test_waits_when_every_provider_is_busy(client):
    clock = Clock()
    a = named("a", [LLMError("QUOTA", "429", retry_after=12), "ok"])
    b = named("b", [LLMError("OVERLOADED", "503", retry_after=30)])
    waits = []
    llm = LLMClient([a, b], sleep=clock.sleep, clock=clock.now)
    assert llm.text("t", [], on_wait=waits.append) == "ok"
    assert clock.slept == [12.5] and waits == [12.5]


def test_gives_up_after_max_wait(client):
    clock = Clock()
    a = named("a", [LLMError("QUOTA", "429", retry_after=60)])
    llm = LLMClient([a], sleep=clock.sleep, clock=clock.now)
    with pytest.raises(LLMError) as e:
        llm.text("t", [], max_wait=25)
    assert e.value.code == "QUOTA" and clock.slept == []


def test_daily_quota_is_not_waited_for(client):
    clock = Clock()
    a = named("a", [LLMError("QUOTA_DAILY", "daily")])
    b = named("b", [LLMError("QUOTA_DAILY", "daily")])
    llm = LLMClient([a, b], sleep=clock.sleep, clock=clock.now)
    with pytest.raises(LLMError) as e:
        llm.text("t", [], max_wait=600)
    assert e.value.code == "QUOTA_DAILY" and "明天" in str(e.value) and clock.slept == []


def test_analysis_waits_out_rate_limits(client, fake_llm, monkeypatch):
    from app.llm import set_llm
    from tests.test_extraction import kp, setup_material
    clock = Clock()
    _, mid = setup_material(client)
    fake = named("fake", [LLMError("QUOTA", "429", retry_after=20), {"knowledge_points": [kp()]}])
    set_llm(LLMClient([fake], sleep=clock.sleep, clock=clock.now))
    client.post(f"/api/materials/{mid}/analyze")
    m = client.get(f"/api/materials/{mid}").json()
    assert m["status"] == "ready" and m["knowledge_point_count"] == 1 and m["error_message"] is None
    assert clock.slept == [20.5]
