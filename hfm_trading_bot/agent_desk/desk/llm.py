"""Google AI Studio (Gemini) & 9Router (OpenAI-compatible gateway) clients over plain REST,
with a persisted call budget.

- GeminiClient: Uses Interactions API (POST /v1beta/interactions) with automatic fallback to
  Google AI Studio generateContent (POST /v1beta/models/{model}:generateContent).
- NineRouterClient: Uses 9Router's OpenAI-compatible endpoint (POST {base_url}/chat/completions,
  default http://localhost:20128/v1/chat/completions).
Every HTTP attempt is counted against per-run and per-day caps.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from typing import Callable

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEN_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_9ROUTER_URL = "http://localhost:20128/v1"
RETRY_STATUS = {429, 500, 502, 503, 504}
NINEROUTER_RETRY_STATUS = {400, 404, 408, 409, 410, 422, 429, 500, 502, 503, 504}

# LLM callable contract used by the agents: (system, prompt, json_schema, tier) -> dict
LLM = Callable[[str, str, dict, str], dict]


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    pass


def _unwrap_schema_dict(obj: dict, schema: dict | None = None) -> dict:
    req = set((schema or {}).get("required") or [])
    if isinstance(obj.get("properties"), dict) and (not req or not req.issubset(obj.keys())):
        inner = obj["properties"]
        if all(not isinstance(v, dict) or "type" not in v for v in inner.values()):
            return inner
    return obj


def _json_from_text(text: str, schema: dict | None = None) -> dict:
    t = re.sub(r"<think>[\s\S]*?</think>", "", text).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        obj = json.loads(t)
        if isinstance(obj, dict):
            return _unwrap_schema_dict(obj, schema)
        raise LLMError("model JSON is not an object")
    except json.JSONDecodeError as first_err:
        decoder = json.JSONDecoder()
        objs: list[dict] = []
        idx = 0
        while True:
            pos = t.find("{", idx)
            if pos == -1:
                break
            try:
                cand, end = decoder.raw_decode(t, pos)
                if isinstance(cand, dict):
                    objs.append(_unwrap_schema_dict(cand, schema))
                idx = end
            except json.JSONDecodeError:
                idx = pos + 1
        if not objs:
            raise LLMError(f"model returned invalid JSON: {first_err}") from None
        req = set((schema or {}).get("required") or [])
        for cand in reversed(objs):
            if req and req.issubset(cand.keys()):
                return cand
        return objs[-1]


def _chat_completions_url(base_url: str) -> str:
    u = (base_url or DEFAULT_9ROUTER_URL).strip().rstrip("/")
    if u.endswith("/chat/completions"):
        return u
    if u.endswith("/v1"):
        return f"{u}/chat/completions"
    return f"{u}/v1/chat/completions"


class GeminiClient:
    def __init__(self, api_key: str, llm_cfg: dict, store, post=requests.post, sleep=time.sleep,
                 clock: Callable[[], datetime] | None = None):
        if not api_key:
            raise LLMError("GEMINI_API_KEY is missing (put it in agent_desk/.env)")
        self._key = api_key
        self.cfg = llm_cfg
        self.store = store
        self._post = post
        self._sleep = sleep
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.calls = 0  # this run
        self.tokens = 0
        self.tokens_unknown = False

    def __repr__(self) -> str:  # never leak the key through logs/tracebacks
        return "GeminiClient(key=***)"

    def _reserve(self) -> None:
        cap_run = int(self.cfg.get("max_calls_per_run") or 0)
        if cap_run > 0 and self.calls >= cap_run:
            raise BudgetExceeded(f"per-run LLM call cap reached ({cap_run})")
        cap_day = int(self.cfg.get("max_calls_per_day") or 0)
        if cap_day > 0:
            day = self._clock().date().isoformat()
            if not self.store.reserve_llm_call(day, cap_day):
                raise BudgetExceeded(f"daily LLM call cap reached ({cap_day})")
        self.calls += 1

    def __call__(self, system: str, prompt: str, schema: dict, tier: str = "quick") -> dict:
        model = self.cfg["deep_model" if tier == "deep" else "quick_model"]
        gen = {"max_output_tokens": self.cfg["max_output_tokens"]}
        if self.cfg["thinking_level"]:
            gen["thinking_level"] = self.cfg["thinking_level"]
        body = {
            "model": model, "input": prompt, "system_instruction": system, "store": False,
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
            "generation_config": gen,
        }
        headers = {"x-goog-api-key": self._key, "Content-Type": "application/json",
                   "Api-Revision": self.cfg["api_revision"]}
        last = "no attempt"
        for attempt in range(self.cfg["retries"] + 1):
            self._reserve()  # raises BudgetExceeded: callers must not retry past the cap
            try:
                r = self._post(URL, headers=headers, json=body, timeout=self.cfg["timeout_s"])
                if r.status_code == 404:
                    gbody = {
                        "systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json",
                                             "responseSchema": schema,
                                             "maxOutputTokens": self.cfg["max_output_tokens"]},
                    }
                    r = self._post(GEN_URL.format(model=model),
                                   headers={"x-goog-api-key": self._key, "Content-Type": "application/json"},
                                   json=gbody, timeout=self.cfg["timeout_s"])
            except requests.RequestException as e:
                last = f"network error: {type(e).__name__}"
            else:
                if r.status_code == 200:
                    return self._parse(r.json(), schema)
                last = f"HTTP {r.status_code}: {self._err_text(r)}"
                if r.status_code not in RETRY_STATUS:
                    raise LLMError(last)
            if attempt < self.cfg["retries"]:
                self._sleep(2 ** attempt)
        raise LLMError(f"Gemini request failed after retries ({last})")

    @staticmethod
    def _err_text(r) -> str:
        try:
            err = r.json().get("error")
            if isinstance(err, dict):
                return str(err.get("message", ""))[:300]
            return str(err or r.text)[:300]
        except Exception:
            return r.text[:200]

    def _parse(self, data: dict, schema: dict | None = None) -> dict:
        if "candidates" in data:
            um = data.get("usageMetadata") or {}
            if isinstance(um.get("totalTokenCount"), int):
                self.tokens += um["totalTokenCount"]
            else:
                self.tokens_unknown = True
            parts = (data["candidates"][0].get("content") or {}).get("parts") or [] if data["candidates"] else []
            texts = [p.get("text", "") for p in parts if p.get("text")]
            if not texts:
                raise LLMError("no candidate text in response")
            return _json_from_text(texts[-1], schema)
        if data.get("status") != "completed":
            raise LLMError(f"interaction status={data.get('status')!r} (not completed)")
        usage = data.get("usage") or {}
        if isinstance(usage.get("total_tokens"), int):
            self.tokens += usage["total_tokens"]
        else:
            self.tokens_unknown = True
        texts = [c.get("text", "") for s in data.get("steps", []) if s.get("type") == "model_output"
                 for c in s.get("content", []) if c.get("type") == "text"]
        if not texts:
            raise LLMError("no model_output text in response")
        return _json_from_text(texts[-1], schema)


class NineRouterClient(GeminiClient):
    """OpenAI-compatible client for 9Router (default http://localhost:20128/v1)."""
    PROVIDER_LABEL = "9Router"

    def __init__(self, api_key: str, llm_cfg: dict, store, post=requests.post, sleep=time.sleep,
                 clock: Callable[[], datetime] | None = None):
        if not api_key:
            raise LLMError("NINEROUTER_API_KEY is missing (put it in agent_desk/.env or HTML Settings)")
        super().__init__(api_key, llm_cfg, store, post=post, sleep=sleep, clock=clock)
        self.endpoint = _chat_completions_url(llm_cfg.get("ninerouter_base_url", DEFAULT_9ROUTER_URL))

    def __repr__(self) -> str:
        return f"NineRouterClient(endpoint={self.endpoint!r}, key=***)"

    def __call__(self, system: str, prompt: str, schema: dict, tier: str = "quick") -> dict:
        model = self.cfg["deep_model" if tier == "deep" else "quick_model"]
        req_keys = schema.get("required") or []
        sys_with_schema = (
            f"{system}\n\n"
            f"IMPORTANT: Respond ONLY with a single raw valid JSON object (no extra text before or after) "
            f"containing keys {req_keys} matching this schema:\n{json.dumps(schema)}"
        )
        body = {
            "model": model,
            "stream": False,
            "messages": [
                {"role": "system", "content": sys_with_schema},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": self.cfg["max_output_tokens"],
            "temperature": 0.2,
        }
        if getattr(self, "USE_JSON_FORMAT", False):
            body["response_format"] = {"type": "json_object"}
            body["reasoning_effort"] = "none"  # Ollama only: a thinking model takes ~50 s per call, a meeting makes 12
        headers = {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}
        last = "no attempt"
        for attempt in range(self.cfg["retries"] + 1):
            self._reserve()
            try:
                r = self._post(self.endpoint, headers=headers, json=body, timeout=self.cfg["timeout_s"])
            except requests.RequestException as e:
                last = f"network error: {type(e).__name__}"
            else:
                if r.status_code == 200:
                    try:
                        return self._parse_openai_response(r, schema)
                    except LLMError as e:
                        last = str(e)
                        if attempt >= self.cfg["retries"]:
                            raise
                else:
                    last = f"HTTP {r.status_code}: {self._err_text(r)}"
                    if r.status_code not in NINEROUTER_RETRY_STATUS:
                        raise LLMError(last)
            if attempt < self.cfg["retries"]:
                self._sleep(1)
        raise LLMError(f"{self.PROVIDER_LABEL} ({self.endpoint}) request failed after retries ({last})")

    def _parse_openai_response(self, r, schema: dict | None = None) -> dict:
        raw_text = getattr(r, "text", None)
        if isinstance(raw_text, str) and raw_text.lstrip().startswith("data:"):
            chunks = []
            for line in raw_text.splitlines():
                line = line.strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                try:
                    ev = json.loads(line[5:].strip())
                    delta = ((ev.get("choices") or [{}])[0].get("delta") or {}).get("content")
                    if isinstance(delta, str):
                        chunks.append(delta)
                except Exception:
                    pass
            return _json_from_text("".join(chunks), schema)
        try:
            data = r.json()
        except Exception as e:
            raise LLMError(f"invalid JSON response from {self.PROVIDER_LABEL}: {e}") from None
        return self._parse_openai(data, schema)

    def _parse_openai(self, data: dict, schema: dict | None = None) -> dict:
        usage = data.get("usage") or {}
        if isinstance(usage.get("total_tokens"), int):
            self.tokens += usage["total_tokens"]
        else:
            self.tokens_unknown = True
        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"no choices in {self.PROVIDER_LABEL} response")
        msg = choices[0].get("message") or {}
        content = msg.get("content")
        if isinstance(content, dict):
            return _unwrap_schema_dict(content, schema)
        if isinstance(content, list):
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        if not isinstance(content, str) or not content.strip():
            raise LLMError(f"empty message content from {self.PROVIDER_LABEL}")
        return _json_from_text(content, schema)


class OllamaClient(NineRouterClient):
    """Local Ollama OpenAI-compatible client (default http://localhost:11434/v1, no API key needed)."""
    PROVIDER_LABEL = "Ollama"
    USE_JSON_FORMAT = True

    def __init__(self, llm_cfg: dict, store, post=requests.post, sleep=time.sleep,
                 clock: Callable[[], datetime] | None = None):
        model = str(llm_cfg.get("ollama_model") or "qwen35-latih:4b").strip()
        cfg_copy = {**llm_cfg, "quick_model": model, "deep_model": model}
        super().__init__("ollama", cfg_copy, store, post=post, sleep=sleep, clock=clock)
        # Windows tries "localhost" over IPv6 first, where Ollama does not listen: 2 seconds lost on every call.
        base = llm_cfg.get("ollama_base_url", "http://localhost:11434/v1").replace("//localhost", "//127.0.0.1")
        self.endpoint = _chat_completions_url(base)

    def _reserve(self) -> None:
        self.calls += 1

    def __repr__(self) -> str:
        return f"OllamaClient(endpoint={self.endpoint!r}, model={self.cfg['quick_model']!r})"
