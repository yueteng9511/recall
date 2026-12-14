from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(Exception):
    """code: QUOTA (rate limit, temporary), QUOTA_DAILY (daily allowance used up), OVERLOADED (5xx,
    temporary), AUTH, NOT_CONFIGURED, BAD_OUTPUT, UPSTREAM.
    retry_after: seconds the provider asked us to wait, when it said so."""

    RETRYABLE = ("QUOTA", "OVERLOADED")

    def __init__(self, code: str, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


@dataclass
class LLMResult:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(ABC):
    name: str = "base"
    model: str = ""

    @abstractmethod
    def complete(self, messages: list[dict], json_schema: dict | None = None,
                 schema_name: str = "output") -> LLMResult:
        """messages: OpenAI-style [{"role": ..., "content": ...}].
        With json_schema the provider must ask for JSON output."""
