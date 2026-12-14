import pytest
from pydantic import BaseModel

from app.llm import LLMClient, LLMError
from app.llm.fake import FakeProvider


class Out(BaseModel):
    answer: str
    n: int


def test_json_valid(client):
    llm = LLMClient([FakeProvider([{"answer": "a", "n": 1}])])
    assert llm.json("t", [{"role": "user", "content": "x"}], Out).n == 1


def test_json_fenced_and_retry(client):
    fake = FakeProvider(["not json", "```json\n{\"answer\": \"b\", \"n\": 2}\n```"])
    out = LLMClient([fake]).json("t", [{"role": "user", "content": "x"}], Out)
    assert out.answer == "b" and len(fake.calls) == 2
    assert "請修正" in fake.calls[1][-1]["content"]


def test_json_check_failure_raises(client):
    fake = FakeProvider([{"answer": "a", "n": 1}, {"answer": "a", "n": 1}])
    with pytest.raises(LLMError) as e:
        LLMClient([fake]).json("t", [], Out, check=lambda o: ["n 必須大於 1"])
    assert e.value.code == "BAD_OUTPUT"


def test_fallback_on_quota(client, db):
    from app.models import LLMCall
    first = FakeProvider([LLMError("QUOTA", "429")])
    first.name = "primary"
    second = FakeProvider(["hello"])
    assert LLMClient([first, second]).text("t", []) == "hello"
    calls = db.query(LLMCall).order_by(LLMCall.id).all()
    assert [c.ok for c in calls] == [False, True] and calls[0].provider == "primary"


def test_not_configured(client):
    with pytest.raises(LLMError) as e:
        LLMClient([]).text("t", [])
    assert e.value.code == "NOT_CONFIGURED"
