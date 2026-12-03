import contextlib
import io
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from ai_failover import AllProvidersFailed, ProviderError, Router
from ai_failover.cli import run_chat
from ai_failover.providers import Anthropic, OpenAICompatible, to_anthropic_messages
from ai_failover.server import make_server

MSG = [{"role": "user", "content": "hi"}]
TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "Weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]


def serve(fn):
    """Tiny provider mock. fn(handler, payload) writes the reply. Returns (requests_seen, base_url)."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(payload)
            fn(self, payload)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return seen, f"http://127.0.0.1:{srv.server_address[1]}"


def reply_json(h, status, body):
    data = json.dumps(body).encode()
    h.send_response(status)
    h.send_header("Content-Type", "application/json")
    h.send_header("Content-Length", str(len(data)))
    h.end_headers()
    h.wfile.write(data)


def reply_sse(h, events, gate=None):
    """events: strings (data only), (event_name, data) tuples, or "WAIT" to pause until gate is set."""
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream")
    h.end_headers()
    for ev in events:
        if ev == "WAIT":
            gate.wait(3)
            continue
        name, data = ev if isinstance(ev, tuple) else (None, ev)
        h.wfile.write(((f"event: {name}\n" if name else "") + f"data: {data}\n\n").encode())
        h.wfile.flush()


def oc(content=None, finish=None, role=False, **extra):
    """One OpenAI stream chunk, as a JSON string."""
    delta = {}
    if role:
        delta["role"] = "assistant"
    if content is not None:
        delta["content"] = content
    delta.update(extra)
    return json.dumps({"id": "c1", "object": "chat.completion.chunk", "created": 1, "model": "m",
                       "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]})


HELLO_STREAM = [oc("", role=True), oc("Hel"), oc("lo"), oc(finish="stop"), "[DONE]"]
OK_JSON = {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
           "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello"}, "finish_reason": "stop"}]}


def text_of_stream(chunks):
    return "".join((c["choices"][0]["delta"].get("content") or "") for c in chunks if c.get("choices"))


class StreamingTests(unittest.TestCase):
    def test_openai_stream_passthrough(self):
        seen, url = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        chunks = list(Router([OpenAICompatible("a", "m", "k", url)]).chat_stream(MSG))
        self.assertEqual(text_of_stream(chunks), "Hello")
        self.assertTrue(all(c["provider"] == "a" for c in chunks))
        self.assertIs(seen[0]["stream"], True)

    def test_failover_before_first_token_on_http_error(self):
        sa, ua = serve(lambda h, p: reply_json(h, 429, {"error": {"message": "Rate limit"}}))
        sb, ub = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        r = Router([OpenAICompatible("a", "m", "k", ua), OpenAICompatible("b", "m", "k", ub)])
        chunks = list(r.chat_stream(MSG))
        self.assertEqual(text_of_stream(chunks), "Hello")
        self.assertEqual(chunks[0]["provider"], "b")
        self.assertFalse(r.status()[0]["available"])  # a is cooling down
        list(r.chat_stream(MSG))
        self.assertEqual(len(sa), 1, "cooling-down provider must be skipped")

    def test_failover_when_200_body_is_an_error(self):
        sa, ua = serve(lambda h, p: reply_sse(h, [json.dumps({"error": {"message": "overloaded", "code": 503}})]))
        sb, ub = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        r = Router([OpenAICompatible("a", "m", "k", ua), OpenAICompatible("b", "m", "k", ub)])
        self.assertEqual(text_of_stream(r.chat_stream(MSG)), "Hello")

    def test_failover_when_stream_is_empty(self):
        sa, ua = serve(lambda h, p: reply_sse(h, [oc("", role=True), "[DONE]"]))
        sb, ub = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        r = Router([OpenAICompatible("a", "m", "k", ua), OpenAICompatible("b", "m", "k", ub)])
        self.assertEqual(text_of_stream(r.chat_stream(MSG)), "Hello")
        self.assertEqual(len(sb), 1)

    def test_failure_after_first_token_is_reported_not_retried(self):
        err = json.dumps({"error": {"message": "boom", "code": 500}})
        sa, ua = serve(lambda h, p: reply_sse(h, [oc("", role=True), oc("Hel"), err]))
        sb, ub = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        r = Router([OpenAICompatible("a", "m", "k", ua), OpenAICompatible("b", "m", "k", ub)])
        got = []
        with self.assertRaises(ProviderError):
            for c in r.chat_stream(MSG):
                got.append(c)
        self.assertEqual(text_of_stream(got), "Hel")
        self.assertEqual(len(sb), 0, "an answer that already started must not be restarted elsewhere")
        self.assertFalse(r.status()[0]["available"])

    def test_all_streams_fail(self):
        sa, ua = serve(lambda h, p: reply_json(h, 500, {"error": "x"}))
        sb, ub = serve(lambda h, p: reply_json(h, 401, {"error": "y"}))
        r = Router([OpenAICompatible("a", "m", "k", ua), OpenAICompatible("b", "m", "k", ub)])
        with self.assertRaises(AllProvidersFailed) as ctx:
            list(r.chat_stream(MSG))
        self.assertEqual(len(ctx.exception.errors), 2)

    def test_provider_that_ignores_stream_still_works(self):
        seen, url = serve(lambda h, p: reply_json(h, 200, OK_JSON))
        chunks = list(Router([OpenAICompatible("a", "m", "k", url)]).chat_stream(MSG))
        self.assertEqual(text_of_stream(chunks), "hello")
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "stop")

    def test_max_tokens_adaptation_also_works_when_streaming(self):
        def fn(h, p):
            if "max_tokens" in p:
                return reply_json(h, 400, {"error": {"message": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens'."}})
            reply_sse(h, HELLO_STREAM)
        seen, url = serve(fn)
        out = text_of_stream(Router([OpenAICompatible("a", "m", "k", url)]).chat_stream(MSG, max_tokens=20))
        self.assertEqual(out, "Hello")
        self.assertEqual(seen[-1]["max_completion_tokens"], 20)


ANTHROPIC_TEXT_STREAM = [
    ("message_start", json.dumps({"type": "message_start", "message": {"model": "claude-x", "usage": {"input_tokens": 5}}})),
    ("content_block_start", json.dumps({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})),
    ("ping", json.dumps({"type": "ping"})),
    ("content_block_delta", json.dumps({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hi "}})),
    ("content_block_delta", json.dumps({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "there"}})),
    ("content_block_stop", json.dumps({"type": "content_block_stop", "index": 0})),
    ("message_delta", json.dumps({"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 7}})),
    ("message_stop", json.dumps({"type": "message_stop"})),
]
ANTHROPIC_TOOL_STREAM = [
    ("message_start", json.dumps({"type": "message_start", "message": {"model": "claude-x", "usage": {"input_tokens": 5}}})),
    ("content_block_start", json.dumps({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})),
    ("content_block_delta", json.dumps({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Checking."}})),
    ("content_block_stop", json.dumps({"type": "content_block_stop", "index": 0})),
    ("content_block_start", json.dumps({"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "toolu_1", "name": "get_weather", "input": {}}})),
    ("content_block_delta", json.dumps({"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"city\": "}})),
    ("content_block_delta", json.dumps({"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "\"Paris\"}"}})),
    ("content_block_stop", json.dumps({"type": "content_block_stop", "index": 1})),
    ("message_delta", json.dumps({"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 20}})),
    ("message_stop", json.dumps({"type": "message_stop"})),
]


class AnthropicStreamTests(unittest.TestCase):
    def test_text_stream_is_converted_to_openai_chunks(self):
        seen, url = serve(lambda h, p: reply_sse(h, ANTHROPIC_TEXT_STREAM))
        chunks = list(Router([Anthropic("claude", "c", "k", url)]).chat_stream(
            [{"role": "system", "content": "be brief"}] + MSG))
        self.assertEqual(text_of_stream(chunks), "Hi there")
        self.assertEqual(chunks[0]["model"], "claude-x")
        last = chunks[-1]
        self.assertEqual(last["choices"][0]["finish_reason"], "stop")
        self.assertEqual(last["usage"]["total_tokens"], 12)
        self.assertIs(seen[0]["stream"], True)
        self.assertEqual(seen[0]["system"], "be brief")

    def test_tool_call_stream(self):
        seen, url = serve(lambda h, p: reply_sse(h, ANTHROPIC_TOOL_STREAM))
        chunks = list(Router([Anthropic("claude", "c", "k", url)]).chat_stream(MSG, tools=TOOLS))
        self.assertEqual(text_of_stream(chunks), "Checking.")
        calls = {}
        for c in chunks:
            for tc in c["choices"][0]["delta"].get("tool_calls", []):
                slot = calls.setdefault(tc["index"], {"id": None, "name": None, "args": ""})
                slot["id"] = tc.get("id") or slot["id"]
                fn = tc.get("function") or {}
                slot["name"] = fn.get("name") or slot["name"]
                slot["args"] += fn.get("arguments") or ""
        self.assertEqual(calls[0]["id"], "toolu_1")
        self.assertEqual(calls[0]["name"], "get_weather")
        self.assertEqual(json.loads(calls[0]["args"]), {"city": "Paris"})
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(seen[0]["tools"][0]["input_schema"]["required"], ["city"])

    def test_error_event_before_any_output_fails_over(self):
        err = [("message_start", json.dumps({"type": "message_start", "message": {"model": "c", "usage": {}}})),
               ("error", json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}))]
        sa, ua = serve(lambda h, p: reply_sse(h, err))
        sb, ub = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        r = Router([Anthropic("claude", "c", "k", ua), OpenAICompatible("b", "m", "k", ub)])
        chunks = list(r.chat_stream(MSG))
        self.assertEqual(text_of_stream(chunks), "Hello")
        self.assertEqual(r.status()[0]["cooldown_remaining_s"] > 0, True)


class ToolCallingTests(unittest.TestCase):
    TOOL_REPLY = {"id": "x", "object": "chat.completion", "created": 1, "model": "m", "choices": [{
        "index": 0, "finish_reason": "tool_calls",
        "message": {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\": \"Paris\"}"}}]}}]}

    def test_openai_tools_are_forwarded_and_tool_calls_returned(self):
        seen, url = serve(lambda h, p: reply_json(h, 200, self.TOOL_REPLY))
        out = Router([OpenAICompatible("a", "m", "k", url)]).chat(
            MSG, tools=TOOLS, tool_choice="auto", parallel_tool_calls=False)
        self.assertEqual(seen[0]["tools"], TOOLS)
        self.assertEqual(seen[0]["tool_choice"], "auto")
        self.assertIs(seen[0]["parallel_tool_calls"], False)
        self.assertEqual(out["choices"][0]["message"]["tool_calls"][0]["function"]["name"], "get_weather")

    def test_anthropic_request_conversion(self):
        reply = {"model": "c", "stop_reason": "tool_use", "usage": {"input_tokens": 1, "output_tokens": 2},
                 "content": [{"type": "tool_use", "id": "toolu_9", "name": "get_weather", "input": {"city": "Rome"}}]}
        seen, url = serve(lambda h, p: reply_json(h, 200, reply))
        out = Router([Anthropic("claude", "c", "k", url)]).chat(
            MSG, tools=TOOLS, tool_choice={"type": "function", "function": {"name": "get_weather"}},
            parallel_tool_calls=False)
        sent = seen[0]
        self.assertEqual(sent["tools"], [{"name": "get_weather", "description": "Weather for a city",
                                          "input_schema": TOOLS[0]["function"]["parameters"]}])
        self.assertEqual(sent["tool_choice"], {"type": "tool", "name": "get_weather", "disable_parallel_tool_use": True})
        msg = out["choices"][0]["message"]
        self.assertIsNone(msg["content"])
        self.assertEqual(msg["tool_calls"][0]["id"], "toolu_9")
        self.assertEqual(json.loads(msg["tool_calls"][0]["function"]["arguments"]), {"city": "Rome"})
        self.assertEqual(out["choices"][0]["finish_reason"], "tool_calls")

    def test_tool_choice_none_and_required(self):
        reply = {"model": "c", "stop_reason": "end_turn", "content": [{"type": "text", "text": "ok"}]}
        seen, url = serve(lambda h, p: reply_json(h, 200, reply))
        r = Router([Anthropic("claude", "c", "k", url)])
        r.chat(MSG, tools=TOOLS, tool_choice="none")
        r.chat(MSG, tools=TOOLS, tool_choice="required")
        self.assertNotIn("tools", seen[0])
        self.assertEqual(seen[1]["tool_choice"], {"type": "any"})

    def test_tool_results_are_converted_and_merged(self):
        history = [
            {"role": "user", "content": "Weather in Paris and Rome?"},
            {"role": "assistant", "content": "Let me check.", "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\": \"Paris\"}"}},
                {"id": "c2", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\": \"Rome\"}"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": "sunny"},
            {"role": "tool", "tool_call_id": "c2", "content": "rainy"},
        ]
        system, msgs = to_anthropic_messages(history)
        self.assertEqual(system, "")
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual([b["type"] for b in msgs[1]["content"]], ["text", "tool_use", "tool_use"])
        self.assertEqual(msgs[1]["content"][2]["input"], {"city": "Rome"})
        self.assertEqual(msgs[2]["content"], [
            {"type": "tool_result", "tool_use_id": "c1", "content": "sunny"},
            {"type": "tool_result", "tool_use_id": "c2", "content": "rainy"}])


class ServerStreamingTests(unittest.TestCase):
    def start(self, router, key=None):
        gw = make_server(router, "127.0.0.1", 0, gateway_key=key)
        threading.Thread(target=gw.serve_forever, daemon=True).start()
        self.addCleanup(gw.shutdown)
        return f"http://127.0.0.1:{gw.server_address[1]}"

    @staticmethod
    def post(base, payload, timeout=10):
        req = urllib.request.Request(base + "/v1/chat/completions", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
        return urllib.request.urlopen(req, timeout=timeout)

    def read(self, base, payload):
        with self.post(base, payload) as resp:
            return resp.read().decode()

    def test_stream_arrives_incrementally(self):
        gate = threading.Event()
        seen, url = serve(lambda h, p: reply_sse(h, [oc("", role=True), oc("one "), "WAIT", oc("two"), oc(finish="stop"), "[DONE]"], gate))
        base = self.start(Router([OpenAICompatible("a", "m", "k", url)]))
        t0 = time.time()
        resp = self.post(base, {"messages": MSG, "stream": True})
        self.addCleanup(resp.close)
        self.assertIn("text/event-stream", resp.headers["Content-Type"])
        first = None
        for raw in resp:
            line = raw.decode().strip()
            if line.startswith("data:") and '"one' in line:
                first = line
                break
        self.assertIsNotNone(first)
        self.assertLess(time.time() - t0, 2.0, "first token must arrive before the provider has finished")
        gate.set()
        rest = resp.read().decode()
        self.assertIn('"two"', rest)
        self.assertTrue(rest.strip().endswith("data: [DONE]"))

    def test_stream_failover_is_invisible_to_client(self):
        sa, ua = serve(lambda h, p: reply_json(h, 429, {"error": {"message": "Rate limit"}}))
        sb, ub = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        base = self.start(Router([OpenAICompatible("a", "m", "k", ua), OpenAICompatible("b", "m", "k", ub)]))
        body = self.read(base, {"messages": MSG, "stream": True})
        events = [json.loads(l[6:]) for l in body.splitlines() if l.startswith("data: ") and l != "data: [DONE]"]
        self.assertEqual(text_of_stream(events), "Hello")
        self.assertIn("data: [DONE]", body)

    def test_stream_returns_503_json_when_everything_fails(self):
        s, u = serve(lambda h, p: reply_json(h, 500, {"error": "down"}))
        base = self.start(Router([OpenAICompatible("a", "m", "k", u)]))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post(base, {"messages": MSG, "stream": True})
        self.addCleanup(ctx.exception.close)
        self.assertEqual(ctx.exception.code, 503)
        self.assertEqual(json.loads(ctx.exception.read())["error"]["type"], "all_providers_failed")

    def test_midstream_failure_sends_error_event(self):
        err = json.dumps({"error": {"message": "boom", "code": 500}})
        s, u = serve(lambda h, p: reply_sse(h, [oc("", role=True), oc("Hel"), err]))
        base = self.start(Router([OpenAICompatible("a", "m", "k", u)]))
        body = self.read(base, {"messages": MSG, "stream": True})
        self.assertIn('"Hel"', body)
        self.assertIn("stream_interrupted", body)
        self.assertTrue(body.strip().endswith("data: [DONE]"))

    def test_tools_pass_through_the_server(self):
        seen, url = serve(lambda h, p: reply_json(h, 200, ToolCallingTests.TOOL_REPLY))
        base = self.start(Router([OpenAICompatible("a", "m", "k", url)]))
        out = json.loads(self.read(base, {"messages": MSG, "tools": TOOLS, "tool_choice": "auto"}))
        self.assertEqual(seen[0]["tools"], TOOLS)
        self.assertEqual(out["choices"][0]["message"]["tool_calls"][0]["id"], "call_1")


class CliStreamTests(unittest.TestCase):
    def test_chat_prints_streamed_answer_and_keeps_history(self):
        seen, url = serve(lambda h, p: reply_sse(h, HELLO_STREAM))
        router = Router([OpenAICompatible("a", "m", "k", url)])
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=["hi", "again", "/exit"]), contextlib.redirect_stdout(out):
            run_chat(router)
        text = out.getvalue()
        self.assertIn("AI [a | m]:\nHello", text)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[1]["messages"][1], {"role": "assistant", "content": "Hello"})


if __name__ == "__main__":
    unittest.main()
