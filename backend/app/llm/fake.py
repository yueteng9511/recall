import json
from collections.abc import Callable

from .base import LLMError, LLMProvider, LLMResult


class FakeProvider(LLMProvider):
    """Test double. Each call pops the next scripted reply; a reply may be a dict (sent as JSON),
    a str, an LLMError to raise, or a callable(messages) -> one of those."""

    name = "fake"
    model = "fake-model"

    def __init__(self, replies: list | None = None):
        self.replies = list(replies or [])
        self.calls: list[list[dict]] = []

    def push(self, *replies):
        self.replies.extend(replies)

    def complete(self, messages, json_schema=None, schema_name="output"):
        self.calls.append(messages)
        if not self.replies:
            raise LLMError("UPSTREAM", "FakeProvider: no scripted reply left")
        reply = self.replies.pop(0)
        if isinstance(reply, Callable) and not isinstance(reply, LLMError):
            reply = reply(messages)
        if isinstance(reply, LLMError):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
        return LLMResult(text, 10, 10)
