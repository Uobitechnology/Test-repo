import json
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ai_failover import AllProvidersFailed, Router
from ai_failover.providers import Anthropic, OpenAICompatible
from ai_failover.server import make_server

OK_OPENAI = {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
             "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello"}, "finish_reason": "stop"}]}
OK_ANTHROPIC = {"model": "c", "stop_reason": "end_turn", "usage": {"input_tokens": 3, "output_tokens": 4},
                "content": [{"type": "text", "text": "hi from claude"}]}


def mock(status, body):
    hits = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            hits.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, hits, f"http://127.0.0.1:{srv.server_address[1]}"


MSG = [{"role": "user", "content": "hi"}]


class Tests(unittest.TestCase):
    def test_failover_and_cooldown(self):
        s1, h1, u1 = mock(429, {"error": {"message": "Rate limit reached"}})
        s2, h2, u2 = mock(200, OK_OPENAI)
        r = Router([OpenAICompatible("a", "m", "k", u1), OpenAICompatible("b", "m", "k", u2)])
        self.assertEqual(r.chat(MSG)["provider"], "b")
        self.assertEqual(r.chat(MSG)["provider"], "b")
        self.assertEqual(len(h1), 1, "exhausted provider must be skipped during cooldown")
        self.assertEqual(len(h2), 2)
        self.assertFalse(r.status()[0]["available"])

    def test_quota_is_long_cooldown(self):
        s1, h1, u1 = mock(429, {"error": {"message": "You exceeded your current quota"}})
        s2, h2, u2 = mock(200, OK_OPENAI)
        r = Router([OpenAICompatible("a", "m", "k", u1), OpenAICompatible("b", "m", "k", u2)])
        r.chat(MSG)
        self.assertGreater(r.status()[0]["cooldown_remaining_s"], 600)

    def test_all_fail(self):
        s1, _, u1 = mock(500, {"error": "boom"})
        s2, _, u2 = mock(401, {"error": "bad key"})
        r = Router([OpenAICompatible("a", "m", "k", u1), OpenAICompatible("b", "m", "k", u2)])
        with self.assertRaises(AllProvidersFailed) as ctx:
            r.chat(MSG)
        self.assertEqual(len(ctx.exception.errors), 2)

    def test_bad_request_no_cooldown(self):
        s1, h1, u1 = mock(400, {"error": "bad"})
        s2, _, u2 = mock(200, OK_OPENAI)
        r = Router([OpenAICompatible("a", "m", "k", u1), OpenAICompatible("b", "m", "k", u2)])
        r.chat(MSG)
        self.assertTrue(r.status()[0]["available"])

    def test_round_robin(self):
        s1, h1, u1 = mock(200, OK_OPENAI)
        s2, h2, u2 = mock(200, OK_OPENAI)
        r = Router([OpenAICompatible("a", "m", "k", u1), OpenAICompatible("b", "m", "k", u2)], "round_robin")
        for _ in range(4):
            r.chat(MSG)
        self.assertEqual((len(h1), len(h2)), (2, 2))

    def test_anthropic_conversion(self):
        s, hits, u = mock(200, OK_ANTHROPIC)
        r = Router([Anthropic("claude", "c", "k", u)])
        out = r.chat([{"role": "system", "content": "be brief"}, {"role": "user", "content": "hi"}])
        self.assertEqual(out["choices"][0]["message"]["content"], "hi from claude")
        self.assertEqual(out["usage"]["total_tokens"], 7)
        self.assertEqual(hits[0]["system"], "be brief")
        self.assertEqual(hits[0]["messages"], [{"role": "user", "content": "hi"}])

    def test_http_server(self):
        s1, _, u1 = mock(429, {"error": {"message": "Rate limit"}})
        s2, _, u2 = mock(200, OK_OPENAI)
        r = Router([OpenAICompatible("a", "m", "k", u1), OpenAICompatible("b", "m", "k", u2)])
        gw = make_server(r, "127.0.0.1", 0, gateway_key="secret")
        threading.Thread(target=gw.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{gw.server_address[1]}"

        def post(payload, key="secret"):
            req = urllib.request.Request(base + "/v1/chat/completions", json.dumps(payload).encode(),
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            return urllib.request.urlopen(req).read().decode()

        self.assertEqual(json.loads(post({"messages": MSG}))["choices"][0]["message"]["content"], "hello")
        stream = post({"messages": MSG, "stream": True})
        self.assertIn("data: [DONE]", stream)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            post({"messages": MSG}, key="wrong")
        self.assertEqual(ctx.exception.code, 401)


if __name__ == "__main__":
    unittest.main()
