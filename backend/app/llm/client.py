import json
import logging
import re
import threading
import time
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..config import get_settings
from ..db import SessionLocal
from ..models import LLMCall
from .base import LLMError, LLMProvider
from .openai_compat import OpenAICompatProvider

log = logging.getLogger("recall.llm")
T = TypeVar("T", bound=BaseModel)

_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)


def _parse_json(text: str):
    text = _JSON_FENCE.sub("", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Some models wrap JSON in prose; take the outermost object.
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise


class LLMClient:
    """Tries providers in order (fallback on quota / auth / network errors), validates JSON output
    against a Pydantic model with one corrective retry, and logs every call to llm_calls."""

    # Default pause after a temporary failure when the provider did not say how long to wait.
    COOLDOWN = {"QUOTA": 20.0, "OVERLOADED": 8.0, "QUOTA_DAILY": 3600.0}

    def __init__(self, providers: list[LLMProvider], sleep=time.sleep, clock=time.monotonic):
        self.providers = providers
        self._cool_until: dict[str, float] = {}
        self._cool_lock = threading.Lock()
        self._sleep, self._clock = sleep, clock

    @property
    def configured(self) -> bool:
        return bool(self.providers)

    def _log(self, purpose, provider, result=None, error=None):
        try:
            with SessionLocal() as db:
                db.add(LLMCall(purpose=purpose, provider=provider.name, model=provider.model,
                               input_tokens=getattr(result, "input_tokens", None),
                               output_tokens=getattr(result, "output_tokens", None),
                               ok=error is None, error=error))
                db.commit()
        except Exception:  # logging must never break the request
            log.exception("failed to log llm call")

    def _cool(self, provider, e: LLMError):
        wait = e.retry_after if e.retry_after is not None else self.COOLDOWN.get(e.code, 0)
        with self._cool_lock:
            self._cool_until[provider.name] = max(self._cool_until.get(provider.name, 0),
                                                  self._clock() + min(wait, 3600) + 0.5)

    def _complete(self, purpose, messages, schema=None, schema_name="output",
                  max_wait: float = 25.0, on_wait=None) -> str:
        """Try providers in order, skipping any that is cooling down after a 429/5xx. When every
        provider is temporarily unavailable, wait for the first to recover (up to max_wait seconds
        in total) instead of failing at once."""
        if not self.providers:
            raise LLMError("NOT_CONFIGURED", "尚未設定任何 LLM API Key，請在 backend/.env 設定")
        waited = 0.0
        errors: dict[str, LLMError] = {}
        while True:
            for p in self.providers:
                if self._cool_until.get(p.name, 0) > self._clock():
                    continue
                try:
                    res = p.complete(messages, schema, schema_name)
                    self._log(purpose, p, res)
                    return res.text
                except LLMError as e:
                    self._log(purpose, p, error=f"{e.code}: {e}")
                    errors[p.name] = e
                    if e.code in LLMError.RETRYABLE or e.code == "QUOTA_DAILY":
                        self._cool(p, e)
                    elif e.code in ("AUTH", "NOT_CONFIGURED", "UPSTREAM"):
                        continue
                    else:
                        raise
            # nobody answered: wait for the earliest temporary cooldown, if any and if allowed
            now = self._clock()
            pending = [self._cool_until[p.name] - now for p in self.providers
                       if p.name in self._cool_until and self._cool_until[p.name] > now
                       and (p.name not in errors or errors[p.name].code in LLMError.RETRYABLE)]
            if pending and waited + min(pending) <= max_wait:
                delay = max(min(pending), 1.0)
                if on_wait:
                    on_wait(delay)
                self._sleep(delay)
                waited += delay
                continue
            raise self._summarize(errors)

    def _summarize(self, errors: dict[str, "LLMError"]) -> LLMError:
        if not errors:
            return LLMError("QUOTA", "所有 AI 供應商都在冷卻中（請求太頻繁），請稍後再試")
        codes = {e.code for e in errors.values()}
        if codes == {"QUOTA_DAILY"}:
            return LLMError("QUOTA_DAILY", "所有 AI 供應商今日的免費額度都已用完，明天會重置")
        detail = "；".join(str(e) for e in errors.values())
        if codes <= {"QUOTA", "OVERLOADED", "QUOTA_DAILY"}:
            return LLMError("QUOTA" if "QUOTA" in codes else "OVERLOADED", f"AI 服務暫時忙碌：{detail}")
        first = next(e for e in errors.values() if e.code not in ("QUOTA", "OVERLOADED", "QUOTA_DAILY"))
        return LLMError(first.code, detail)

    def text(self, purpose: str, messages: list[dict], **wait) -> str:
        return self._complete(purpose, messages, **wait)

    def json(self, purpose: str, messages: list[dict], model: type[T], retries: int = 1,
             check=None, partial_ok: bool = False, **wait) -> T:
        """check(obj) -> list of problem strings; problems trigger the corrective retry too.
        partial_ok: after the last retry, return the parsed object even if check() still complains
        (the caller then filters out the invalid items itself)."""
        best_obj, best_count = None, None
        schema = model.model_json_schema()
        msgs = list(messages)
        problems: list[str] = []
        for _ in range(retries + 1):
            raw = self._complete(purpose, msgs, schema, model.__name__, **wait)
            try:
                obj = model.model_validate(_parse_json(raw))
                problems = check(obj) if check else []
                if best_count is None or len(problems) < best_count:
                    best_obj, best_count = obj, len(problems)
                if not problems:
                    return obj
            except (json.JSONDecodeError, ValidationError) as e:
                problems = [f"輸出不是合法 JSON 或不符合格式：{str(e)[:500]}"]
            msgs = msgs + [{"role": "assistant", "content": raw},
                           {"role": "user", "content": "你的輸出有問題，請修正後只輸出 JSON：\n- "
                            + "\n- ".join(problems)}]
        if partial_ok and best_obj is not None:
            return best_obj
        raise LLMError("BAD_OUTPUT", "AI 輸出未通過檢查：" + "；".join(problems)[:300])


def build_default() -> LLMClient:
    s = get_settings()
    providers: list[LLMProvider] = []
    for name in [n.strip() for n in s.llm_providers.split(",") if n.strip()]:
        if name == "gemini" and s.gemini_api_key:
            providers.append(OpenAICompatProvider("gemini", s.gemini_base_url, s.gemini_api_key,
                                                  s.gemini_model, s.llm_json_mode, s.llm_timeout_seconds,
                                                  s.gemini_min_interval))
            if s.gemini_fallback_model and s.gemini_fallback_model != s.gemini_model:
                providers.append(OpenAICompatProvider(
                    "gemini-backup", s.gemini_base_url, s.gemini_api_key, s.gemini_fallback_model,
                    s.llm_json_mode, s.llm_timeout_seconds, s.gemini_min_interval))
        elif name == "groq" and s.groq_api_key:
            providers.append(OpenAICompatProvider("groq", s.groq_base_url, s.groq_api_key,
                                                  s.groq_model, s.llm_json_mode, s.llm_timeout_seconds,
                                                  s.groq_min_interval))
    return LLMClient(providers)


_client: LLMClient | None = None


def get_llm() -> LLMClient:
    global _client
    if _client is None:
        _client = build_default()
    return _client


def set_llm(client: LLMClient | None):
    """Tests inject a client built on FakeProvider."""
    global _client
    _client = client
