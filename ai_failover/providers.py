"""Provider adapters. Every response is normalised to OpenAI chat-completion format."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Any, Dict, List, Optional

# Parameters that are safely forwarded to every provider.
PASS_PARAMS = (
    "temperature", "max_tokens", "top_p", "stop",
    "presence_penalty", "frequency_penalty", "seed",
)
# Optional sampling parameters that some newer models refuse; we drop them and retry.
DROPPABLE = ("temperature", "top_p", "presence_penalty", "frequency_penalty")

QUOTA_HINTS = (
    "quota", "insufficient", "billing", "credit", "balance",
    "resource_exhausted", "resource has been exhausted",
)


class ProviderError(Exception):
    """kind: rate_limit | quota | auth | not_found | server | network | bad_request"""

    def __init__(self, message: str, kind: str = "server",
                 status: Optional[int] = None, retry_after: Optional[float] = None):
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.retry_after = retry_after


def classify(status: int, body: str) -> str:
    low = (body or "").lower()
    if status in (401, 403):
        return "auth"
    if status == 402:
        return "quota"
    if status == 404:
        return "not_found"  # wrong / retired model name or URL
    if status == 429:
        return "quota" if any(h in low for h in QUOTA_HINTS) else "rate_limit"
    if status >= 500 or status in (408, 409):
        return "server"
    return "bad_request"


def _retry_after(value: Optional[str]) -> Optional[float]:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _send(req: urllib.request.Request, timeout: float) -> Any:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise ProviderError(
            f"HTTP {e.code}: {body[:300]}",
            kind=classify(e.code, body),
            status=e.code,
            retry_after=_retry_after(e.headers.get("Retry-After")),
        )
    except OSError as e:  # URLError, timeouts, connection reset ...
        raise ProviderError(f"network error: {e}", kind="network")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise ProviderError(f"invalid JSON from provider: {raw[:200]}", kind="server")


def post_json(url: str, headers: Dict[str, str], payload: Dict[str, Any], timeout: float) -> Any:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "ai-failover/0.2", **headers},
        method="POST",
    )
    return _send(req, timeout)


def get_json(url: str, headers: Dict[str, str], timeout: float) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "ai-failover/0.2", **headers}, method="GET")
    return _send(req, timeout)


def model_ids(data: Any) -> List[str]:
    """Extract model ids from the many shapes of a /models response."""
    items = data.get("data") or data.get("models") or [] if isinstance(data, dict) else data
    ids = []
    for it in items if isinstance(items, list) else []:
        mid = (it.get("id") or it.get("name")) if isinstance(it, dict) else it
        if isinstance(mid, str):
            ids.append(mid[len("models/"):] if mid.startswith("models/") else mid)
    return sorted(set(ids))


def text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content
                       if isinstance(p, dict) and p.get("type") == "text")
    return "" if content is None else str(content)


def make_response(text: str, model: str, finish: str = "stop",
                  usage: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                     "finish_reason": finish}],
        "usage": usage or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


class Provider:
    def __init__(self, name: str, model: str, api_key: str, timeout: float = 60):
        self.name = name
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: List[Dict[str, Any]], **params: Any) -> Dict[str, Any]:
        raise NotImplementedError

    def list_models(self) -> List[str]:
        raise NotImplementedError


class OpenAICompatible(Provider):
    """OpenAI, Groq, Gemini, OpenRouter, Mistral, DeepSeek, Together ... any OpenAI-style API."""

    def __init__(self, name, model, api_key, base_url, timeout=60):
        super().__init__(name, model, api_key, timeout)
        self.base_url = base_url.rstrip("/")

    @staticmethod
    def _adapt(payload: Dict[str, Any], message: str) -> bool:
        """Fix a 400 caused by parameters the model refuses. Returns True if payload changed."""
        low = message.lower()
        if "max_completion_tokens" in low and "max_tokens" in payload:
            payload["max_completion_tokens"] = payload.pop("max_tokens")
            return True
        for key in DROPPABLE:
            if key in payload and key in low:
                del payload[key]
                return True
        return False

    def chat(self, messages, **params):
        payload: Dict[str, Any] = {"model": self.model, "messages": messages}
        payload.update({k: v for k, v in params.items() if k in PASS_PARAMS and v is not None})
        headers = {"Authorization": f"Bearer {self.api_key}"}
        for attempt in range(3):
            try:
                data = post_json(f"{self.base_url}/chat/completions", headers, payload, self.timeout)
                break
            except ProviderError as e:
                if e.kind == "bad_request" and attempt < 2 and self._adapt(payload, str(e)):
                    continue
                raise
        if isinstance(data, dict) and data.get("error") and not data.get("choices"):
            err = data["error"]
            code = err.get("code") if isinstance(err, dict) else None
            status = code if isinstance(code, int) else 500
            raise ProviderError(str(err)[:300], kind=classify(status, str(err)), status=status)
        if not isinstance(data, dict) or not data.get("choices"):
            raise ProviderError(f"unexpected response: {str(data)[:200]}", kind="server")
        return data

    def list_models(self):
        return model_ids(get_json(f"{self.base_url}/models",
                                  {"Authorization": f"Bearer {self.api_key}"}, self.timeout))


class Anthropic(Provider):
    """Native Anthropic Messages API, converted to/from OpenAI format."""

    def __init__(self, name, model, api_key, base_url="https://api.anthropic.com", timeout=60):
        super().__init__(name, model, api_key, timeout)
        self.base_url = base_url.rstrip("/")

    def _headers(self) -> Dict[str, str]:
        return {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}

    def chat(self, messages, **params):
        system = "\n\n".join(text_of(m.get("content")) for m in messages if m.get("role") == "system")
        msgs = [{"role": m["role"], "content": text_of(m.get("content"))}
                for m in messages if m.get("role") in ("user", "assistant")]
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "max_tokens": params.get("max_tokens") or 4096,
        }
        if system:
            payload["system"] = system
        if params.get("temperature") is not None:
            payload["temperature"] = params["temperature"]
        stop = params.get("stop")
        if stop:
            payload["stop_sequences"] = [stop] if isinstance(stop, str) else list(stop)

        data = post_json(f"{self.base_url}/v1/messages", self._headers(), payload, self.timeout)
        if not isinstance(data, dict) or "content" not in data:
            raise ProviderError(f"unexpected response: {str(data)[:200]}", kind="server")
        text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        finish = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length"}.get(
            data.get("stop_reason"), "stop")
        u = data.get("usage") or {}
        pt, ct = u.get("input_tokens", 0), u.get("output_tokens", 0)
        return make_response(text, data.get("model", self.model), finish,
                             {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct})

    def list_models(self):
        return model_ids(get_json(f"{self.base_url}/v1/models?limit=100", self._headers(), self.timeout))
