import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from ai_failover import Router
from ai_failover.config import build_providers
from ai_failover.providers import Anthropic, OpenAICompatible, model_ids

OK = {"id": "x", "object": "chat.completion", "created": 1, "model": "m",
      "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello"}, "finish_reason": "stop"}]}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def dynamic(fn):
    seen = []

    class H(BaseHTTPRequestHandler):
        def _reply(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(payload)
            self._reply(*fn(payload))

        def do_GET(self):
            self._reply(200, {"data": [{"id": "models/chat-a"}, {"id": "chat-b"}, {"id": "text-embed-1"}]})

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return seen, f"http://127.0.0.1:{srv.server_address[1]}"


MSG = [{"role": "user", "content": "hi"}]


class MoreTests(unittest.TestCase):
    def test_max_tokens_is_renamed_for_new_openai_models(self):
        def fn(p):
            if "max_tokens" in p:
                return 400, {"error": {"message": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."}}
            return 200, OK
        seen, url = dynamic(fn)
        out = Router([OpenAICompatible("a", "m", "k", url)]).chat(MSG, max_tokens=50)
        self.assertEqual(out["choices"][0]["message"]["content"], "hello")
        self.assertEqual(seen[-1]["max_completion_tokens"], 50)

    def test_unsupported_temperature_is_dropped(self):
        def fn(p):
            if "temperature" in p:
                return 400, {"error": {"message": "temperature is not supported for this model"}}
            return 200, OK
        seen, url = dynamic(fn)
        Router([OpenAICompatible("a", "m", "k", url)]).chat(MSG, temperature=0.2)
        self.assertNotIn("temperature", seen[-1])

    def test_list_models(self):
        _, url = dynamic(lambda p: (200, OK))
        self.assertEqual(OpenAICompatible("a", "m", "k", url).list_models(), ["chat-a", "chat-b", "text-embed-1"])
        self.assertEqual(Anthropic("c", "m", "k", url).list_models(), ["chat-a", "chat-b", "text-embed-1"])
        self.assertEqual(model_ids([{"id": "z"}, {"name": "y"}, "x"]), ["x", "y", "z"])

    def test_shipped_config_has_20_plus_providers(self):
        with open(os.path.join(ROOT, "config.json")) as f:
            cfg = json.load(f)
        self.assertGreaterEqual(len(cfg["providers"]), 20)
        env = {p["api_keys_env"]: "k1,k2" for p in cfg["providers"]}
        with mock.patch.dict(os.environ, env):
            slots = build_providers(cfg)
        self.assertEqual(len(slots), 2 * len(cfg["providers"]))
        names = [s.name for s in slots]
        self.assertEqual(len(names), len(set(names)), "slot names must be unique")
        router = Router(slots)
        self.assertEqual(len(router.slots), len(slots))

    def test_env_example_matches_config(self):
        with open(os.path.join(ROOT, "config.json")) as f:
            cfg = json.load(f)
        example = open(os.path.join(ROOT, ".env.example")).read()
        for p in cfg["providers"]:
            self.assertIn(p["api_keys_env"] + "=", example)


if __name__ == "__main__":
    unittest.main()
