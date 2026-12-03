"""Provider adapters. Every response is normalised to OpenAI chat-completion format."""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Any, Dict, Iterator, List, Optional, Tuple

USER_AGENT = "ai-failover/0.4"

# Parameters that are safely forwarded to every provider.
PASS_PARAMS = (
    "temperature", "max_tokens", "top_p", "stop",
    "presence_penalty", "frequency_penalty", "seed",
    "tools", "tool_choice", "parallel_tool_calls", "response_format",
)
# Optional sampling parameters that some newer models refuse; we drop them and retry.
DROPPABLE = ("temperature", "top_p", "presence_penalty", "frequency_penalty")

QUOTA_HINTS = (
    "quota", "insufficient", "billing", "credit", "balance",
    "resource_exhausted", "resource has been exhausted",
)

ANTHROPIC_FINISH = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length",
                    "tool_use": "tool_calls"}
ANTHROPIC_ERROR_KINDS = {
    "rate_limit_error": "rate_limit", "authentication_error": "auth", "permission_error": "auth",
    "not_found_error": "not_found", "invalid_request_error": "bad_request",
    "billing_error": "quota", "overloaded_error": "server", "api_error": "server",
}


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


def _http_error(e: urllib.error.HTTPError) -> ProviderError:
    body = e.read().decode("utf-8", "replace")
    return ProviderError(
        f"HTTP {e.code}: {body[:300]}",
        kind=classify(e.code, body),
        status=e.code,
        retry_after=_retry_after(e.headers.get("Retry-After")),
    )


def _send(req: urllib.request.Request, timeout: float) -> Any:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise _http_error(e)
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
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **headers},
        method="POST",
    )
    return _send(req, timeout)


def get_json(url: str, headers: Dict[str, str], timeout: float) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers}, method="GET")
    return _send(req, timeout)


def open_stream(url: str, headers: Dict[str, str], payload: Dict[str, Any], timeout: float):
    """POST and return the open response (caller must close it). HTTP errors become ProviderError."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream",
                 "User-Agent": USER_AGENT, **headers},
        method="POST",
    )
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        raise _http_error(e)
    except OSError as e:
        raise ProviderError(f"network error: {e}", kind="network")


def sse_events(resp) -> Iterator[Tuple[str, str]]:
    """Yield (event_name, data) pairs from a text/event-stream response."""
    event, data = "", []
    try:
        for raw in resp:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not line:
                if data:
                    yield event, "\n".join(data)
                event, data = "", []
                continue
            if line.startswith(":"):  # comment / keep-alive
                continue
            field, _, value = line.partition(":")
            value = value[1:] if value.startswith(" ") else value
            if field == "event":
                event = value
            elif field == "data":
                data.append(value)
        if data:
            yield event, "\n".join(data)
    except (OSError, http.client.HTTPException) as e:  # timeout / connection dropped mid-stream
        raise ProviderError(f"network error: {e}", kind="network")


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
                  usage: Optional[Dict[str, int]] = None,
                  tool_calls: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    message: Dict[str, Any] = {"role": "assistant", "content": text}
    if tool_calls:
        message["tool_calls"] = tool_calls
        if not text:
            message["content"] = None  # OpenAI style: no text, only tool calls
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": usage or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def response_to_chunks(resp: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    """Turn a complete chat-completion into stream chunks (for providers that cannot stream)."""
    choice = resp["choices"][0]
    msg = choice.get("message") or {}
    base = {"id": resp.get("id"), "object": "chat.completion.chunk",
            "created": resp.get("created"), "model": resp.get("model")}
    delta: Dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
    if msg.get("tool_calls"):
        delta["tool_calls"] = [{"index": i, **tc} for i, tc in enumerate(msg["tool_calls"])]
    yield {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
    last = {**base, "choices": [{"index": 0, "delta": {},
                                 "finish_reason": choice.get("finish_reason") or "stop"}]}
    if resp.get("usage"):
        last["usage"] = resp["usage"]
    yield last


def _raise_if_error(data: Any) -> None:
    """Some providers answer HTTP 200 with an {"error": ...} body. Treat it as a failure."""
    if isinstance(data, dict) and data.get("error") and not data.get("choices"):
        err = data["error"]
        code = err.get("code") if isinstance(err, dict) else None
        status = code if isinstance(code, int) else 500
        raise ProviderError(str(err)[:300], kind=classify(status, str(err)), status=status)


# --------------------------------------------------------------------------- Anthropic conversion
def _parse_args(args: Any) -> Dict[str, Any]:
    if isinstance(args, dict):
        return args
    try:
        val = json.loads(args) if args else {}
    except (TypeError, ValueError):
        return {}
    return val if isinstance(val, dict) else {}


def to_anthropic_messages(messages: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """OpenAI messages (incl. tool calls / tool results) -> (system text, Anthropic messages)."""
    system = "\n\n".join(text_of(m.get("content")) for m in messages if m.get("role") == "system")
    out: List[Dict[str, Any]] = []

    def add(role: str, content: Any) -> None:
        if out and out[-1]["role"] == role:  # Anthropic wants alternating roles: merge neighbours
            prev, new = out[-1]["content"], content
            prev = [{"type": "text", "text": prev}] if isinstance(prev, str) else prev
            new = [{"type": "text", "text": new}] if isinstance(new, str) else new
            out[-1]["content"] = prev + new
        else:
            out.append({"role": role, "content": content})

    for m in messages:
        role = m.get("role")
        if role == "user":
            add("user", text_of(m.get("content")))
        elif role == "tool":
            add("user", [{"type": "tool_result", "tool_use_id": m.get("tool_call_id") or "",
                          "content": text_of(m.get("content"))}])
        elif role == "assistant":
            calls = m.get("tool_calls") or []
            text = text_of(m.get("content"))
            if not calls:
                add("assistant", text)
                continue
            blocks: List[Dict[str, Any]] = [{"type": "text", "text": text}] if text else []
            for c in calls:
                fn = c.get("function") or {}
                blocks.append({"type": "tool_use", "id": c.get("id") or f"toolu_{uuid.uuid4().hex[:20]}",
                               "name": fn.get("name", ""), "input": _parse_args(fn.get("arguments"))})
            add("assistant", blocks)
    return system, out


def to_anthropic_tools(tools: Any) -> List[Dict[str, Any]]:
    out = []
    for t in tools or []:
        fn = t.get("function") if isinstance(t, dict) and t.get("type", "function") == "function" else None
        if isinstance(fn, dict) and fn.get("name"):
            out.append({"name": fn["name"], "description": fn.get("description", ""),
                        "input_schema": fn.get("parameters") or {"type": "object", "properties": {}}})
    return out


def to_anthropic_tool_choice(choice: Any, parallel: Optional[bool] = None) -> Optional[Dict[str, Any]]:
    if choice in (None, "auto"):
        out: Dict[str, Any] = {"type": "auto"}
    elif choice == "required":
        out = {"type": "any"}
    elif isinstance(choice, dict) and (choice.get("function") or {}).get("name"):
        out = {"type": "tool", "name": choice["function"]["name"]}
    else:
        return None
    if parallel is False:
        out["disable_parallel_tool_use"] = True
    return out


class Provider:
    def __init__(self, name: str, model: str, api_key: str, timeout: float = 60):
        self.name = name
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: List[Dict[str, Any]], **params: Any) -> Dict[str, Any]:
        raise NotImplementedError

    def chat_stream(self, messages: List[Dict[str, Any]], **params: Any) -> Iterator[Dict[str, Any]]:
        """Yield OpenAI-style chat.completion.chunk dicts. Default: one full answer, split in 2 chunks."""
        yield from response_to_chunks(self.chat(messages, **params))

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

    def _payload(self, messages, params) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"model": self.model, "messages": messages}
        payload.update({k: v for k, v in params.items() if k in PASS_PARAMS and v is not None})
        return payload

    def chat(self, messages, **params):
        payload = self._payload(messages, params)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        for attempt in range(3):
            try:
                data = post_json(f"{self.base_url}/chat/completions", headers, payload, self.timeout)
                break
            except ProviderError as e:
                if e.kind == "bad_request" and attempt < 2 and self._adapt(payload, str(e)):
                    continue
                raise
        _raise_if_error(data)
        if not isinstance(data, dict) or not data.get("choices"):
            raise ProviderError(f"unexpected response: {str(data)[:200]}", kind="server")
        return data

    def chat_stream(self, messages, **params):
        payload = self._payload(messages, params)
        payload["stream"] = True
        headers = {"Authorization": f"Bearer {self.api_key}"}
        for attempt in range(3):
            try:
                resp = open_stream(f"{self.base_url}/chat/completions", headers, payload, self.timeout)
                break
            except ProviderError as e:
                if e.kind == "bad_request" and attempt < 2 and self._adapt(payload, str(e)):
                    continue
                raise
        with resp:
            if "application/json" in (resp.headers.get("Content-Type") or ""):
                # the provider ignored stream=true and sent one complete answer
                raw = resp.read().decode("utf-8", "replace")
                try:
                    data = json.loads(raw)
                except ValueError:
                    raise ProviderError(f"invalid JSON from provider: {raw[:200]}", kind="server")
                _raise_if_error(data)
                if not isinstance(data, dict) or not data.get("choices"):
                    raise ProviderError(f"unexpected response: {str(data)[:200]}", kind="server")
                yield from response_to_chunks(data)
                return
            for _event, raw in sse_events(resp):
                if raw.strip() == "[DONE]":
                    return
                try:
                    obj = json.loads(raw)
                except ValueError:
                    continue
                _raise_if_error(obj)
                if isinstance(obj, dict):
                    yield obj

    def list_models(self):
        return model_ids(get_json(f"{self.base_url}/models",
                                  {"Authorization": f"Bearer {self.api_key}"}, self.timeout))


class Anthropic(Provider):
    """Native Anthropic Messages API, converted to/from OpenAI format (incl. tool calling)."""

    def __init__(self, name, model, api_key, base_url="https://api.anthropic.com", timeout=60):
        super().__init__(name, model, api_key, timeout)
        self.base_url = base_url.rstrip("/")

    def _headers(self) -> Dict[str, str]:
        return {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}

    def _payload(self, messages, params) -> Dict[str, Any]:
        system, msgs = to_anthropic_messages(messages)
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
        if params.get("tool_choice") != "none":
            tools = to_anthropic_tools(params.get("tools"))
            if tools:
                payload["tools"] = tools
                choice = to_anthropic_tool_choice(params.get("tool_choice"), params.get("parallel_tool_calls"))
                if choice:
                    payload["tool_choice"] = choice
        return payload

    def chat(self, messages, **params):
        payload = self._payload(messages, params)
        data = post_json(f"{self.base_url}/v1/messages", self._headers(), payload, self.timeout)
        if not isinstance(data, dict) or "content" not in data:
            raise ProviderError(f"unexpected response: {str(data)[:200]}", kind="server")
        blocks = data["content"]
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        calls = [{"id": b.get("id"), "type": "function",
                  "function": {"name": b.get("name"), "arguments": json.dumps(b.get("input") or {})}}
                 for b in blocks if b.get("type") == "tool_use"]
        finish = ANTHROPIC_FINISH.get(data.get("stop_reason"), "stop")
        u = data.get("usage") or {}
        pt, ct = u.get("input_tokens", 0), u.get("output_tokens", 0)
        return make_response(text, data.get("model", self.model), finish,
                             {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct},
                             calls)

    def chat_stream(self, messages, **params):
        payload = self._payload(messages, params)
        payload["stream"] = True
        resp = open_stream(f"{self.base_url}/v1/messages", self._headers(), payload, self.timeout)
        cid, created, model = f"chatcmpl-{uuid.uuid4().hex[:24]}", int(time.time()), self.model
        tool_index: Dict[Any, int] = {}  # Anthropic content-block index -> OpenAI tool_call index
        prompt_tokens = 0

        def chunk(delta, finish=None, usage=None):
            c = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                 "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            if usage:
                c["usage"] = usage
            return c

        with resp:
            for event, raw in sse_events(resp):
                try:
                    obj = json.loads(raw)
                except ValueError:
                    continue
                kind = obj.get("type") or event
                if kind == "message_start":
                    msg = obj.get("message") or {}
                    model = msg.get("model", model)
                    prompt_tokens = (msg.get("usage") or {}).get("input_tokens", 0)
                    yield chunk({"role": "assistant", "content": ""})
                elif kind == "content_block_start":
                    block = obj.get("content_block") or {}
                    if block.get("type") == "tool_use":
                        n = len(tool_index)
                        tool_index[obj.get("index")] = n
                        yield chunk({"tool_calls": [{"index": n, "id": block.get("id"), "type": "function",
                                                     "function": {"name": block.get("name"), "arguments": ""}}]})
                    elif block.get("type") == "text" and block.get("text"):
                        yield chunk({"content": block["text"]})
                elif kind == "content_block_delta":
                    d = obj.get("delta") or {}
                    if d.get("type") == "text_delta" and d.get("text"):
                        yield chunk({"content": d["text"]})
                    elif d.get("type") == "input_json_delta" and d.get("partial_json"):
                        n = tool_index.get(obj.get("index"))
                        if n is not None:
                            yield chunk({"tool_calls": [{"index": n,
                                                         "function": {"arguments": d["partial_json"]}}]})
                elif kind == "message_delta":
                    stop = (obj.get("delta") or {}).get("stop_reason")
                    ct = (obj.get("usage") or {}).get("output_tokens", 0)
                    yield chunk({}, ANTHROPIC_FINISH.get(stop, "stop"),
                                {"prompt_tokens": prompt_tokens, "completion_tokens": ct,
                                 "total_tokens": prompt_tokens + ct})
                elif kind == "message_stop":
                    return
                elif kind == "error":
                    err = obj.get("error") or {}
                    raise ProviderError(f"{err.get('type', 'error')}: {err.get('message', '')}"[:300],
                                        kind=ANTHROPIC_ERROR_KINDS.get(err.get("type"), "server"))

    def list_models(self):
        return model_ids(get_json(f"{self.base_url}/v1/models?limit=100", self._headers(), self.timeout))
