import re
import threading
import time

import httpx

from .base import LLMError, LLMProvider, LLMResult


class OpenAICompatProvider(LLMProvider):
    """Any OpenAI-compatible chat completions API: Gemini (compat endpoint), Groq, OpenRouter, Ollama."""

    def __init__(self, name: str, base_url: str, api_key: str, model: str,
                 json_mode: str = "schema", timeout: float = 90.0, min_interval: float = 0.0):
        self.name, self.model = name, model
        # Free tiers allow only a few requests per minute: space calls out instead of hitting 429.
        self._min_interval, self._last, self._lock = min_interval, 0.0, threading.Lock()
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key, self._json_mode, self._timeout = api_key, json_mode, timeout

    def complete(self, messages, json_schema=None, schema_name="output"):
        if not self._key:
            raise LLMError("NOT_CONFIGURED", f"{self.name} 未設定 API Key")
        body: dict = {"model": self.model, "messages": messages, "temperature": 0.3}
        if json_schema is not None:
            if self._json_mode == "schema":
                body["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": schema_name, "schema": json_schema}}
            else:
                body["response_format"] = {"type": "json_object"}
        r = self._post(body)
        if r.status_code == 400 and body.get("response_format", {}).get("type") == "json_schema":
            # Some endpoints reject parts of a JSON schema; fall back to plain JSON mode
            # (the output is still validated by LLMClient).
            body["response_format"] = {"type": "json_object"}
            r = self._post(body)
        if r.status_code == 429:
            if _is_daily(r.text):
                raise LLMError("QUOTA_DAILY", f"{self.name} 今日免費額度已用完")
            raise LLMError("QUOTA", f"{self.name} 請求太頻繁（每分鐘上限）", retry_after(r))
        if r.status_code in (500, 502, 503, 504):
            raise LLMError("OVERLOADED", f"{self.name} 伺服器忙碌（{r.status_code}）", retry_after(r))
        if r.status_code in (401, 403):
            raise LLMError("AUTH", f"{self.name} API Key 無效或沒有權限")
        if r.status_code >= 400:
            raise LLMError("UPSTREAM", f"{self.name} 回傳 {r.status_code}：{r.text[:300]}")
        data = r.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as e:
            raise LLMError("UPSTREAM", f"{self.name} 回應格式異常") from e
        usage = data.get("usage") or {}
        return LLMResult(text, usage.get("prompt_tokens"), usage.get("completion_tokens"))

    def _post(self, body: dict) -> httpx.Response:
        with self._lock:
            wait = self._last + self._min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
        try:
            return httpx.post(self._url, json=body, timeout=self._timeout,
                              headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as e:
            raise LLMError("UPSTREAM", f"{self.name} 連線失敗：{e}") from e


_DELAY_PATTERNS = [
    re.compile(r'"retryDelay"\s*:\s*"([\d.]+)s"'),            # Gemini
    re.compile(r"try again in ([\d.]+)(ms|s)", re.I),           # Groq / OpenAI style
]


def retry_after(r: httpx.Response) -> float | None:
    """Seconds to wait, from the Retry-After header or the error body; None if not stated."""
    header = r.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    for pat in _DELAY_PATTERNS:
        m = pat.search(r.text)
        if m:
            value = float(m.group(1))
            return value / 1000 if len(m.groups()) > 1 and m.group(2) == "ms" else value
    return None


def _is_daily(body: str) -> bool:
    b = body.lower()
    return "perday" in b or "per day" in b or "(rpd)" in b or "(tpd)" in b
