"""OpenAI-compatible HTTP server. Point any app's base_url to http://localhost:8000/v1"""
from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from .providers import PASS_PARAMS
from .router import AllProvidersFailed, Router

log = logging.getLogger("ai_failover")


def make_server(router: Router, host: str = "127.0.0.1", port: int = 8000,
                gateway_key: Optional[str] = None) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.info("%s - %s", self.address_string(), fmt % args)

        def _json(self, code: int, obj) -> None:
            data = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            if not gateway_key:
                return True
            if self.headers.get("Authorization", "") == f"Bearer {gateway_key}":
                return True
            self._json(401, {"error": {"message": "invalid gateway key", "type": "auth"}})
            return False

        def do_GET(self):
            if self.path in ("/", "/v1"):
                return self._json(200, {"name": "ai-failover-gateway", "status": "running",
                                        "endpoints": ["/status", "/health", "/v1/models",
                                                      "POST /v1/chat/completions"]})
            if self.path == "/health":
                return self._json(200, {"ok": True})
            if not self._authorized():
                return
            if self.path in ("/v1/models", "/models"):
                return self._json(200, {"object": "list", "data": [
                    {"id": "auto", "object": "model", "owned_by": "ai-failover"}]})
            if self.path == "/status":
                return self._json(200, router.status())
            self._json(404, {"error": {"message": "not found"}})

        def do_POST(self):
            if self.path not in ("/v1/chat/completions", "/chat/completions"):
                return self._json(404, {"error": {"message": "not found"}})
            if not self._authorized():
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                messages = body["messages"]
            except (ValueError, KeyError):
                return self._json(400, {"error": {"message": "body must be JSON with a 'messages' list"}})
            params = {k: body.get(k) for k in PASS_PARAMS}
            try:
                resp = router.chat(messages, **params)
            except AllProvidersFailed as e:
                return self._json(503, {"error": {"message": "all providers failed",
                                                  "type": "all_providers_failed", "details": e.errors}})
            if body.get("stream"):
                return self._fake_stream(resp)
            self._json(200, resp)

        def _fake_stream(self, resp) -> None:
            """Full answer is sent as a single SSE chunk (keeps streaming clients working)."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            base = {"id": resp["id"], "object": "chat.completion.chunk",
                    "created": resp["created"], "model": resp["model"]}
            choice = resp["choices"][0]
            chunks = [
                {**base, "choices": [{"index": 0, "finish_reason": None,
                                      "delta": {"role": "assistant", "content": choice["message"]["content"] or ""}}]},
                {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": choice.get("finish_reason", "stop")}]},
            ]
            for c in chunks:
                self.wfile.write(f"data: {json.dumps(c)}\n\n".encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()

    return ThreadingHTTPServer((host, port), Handler)
