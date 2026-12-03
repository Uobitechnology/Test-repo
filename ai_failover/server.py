"""OpenAI-compatible HTTP server. Point any app's base_url to http://localhost:8000/v1"""
from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

from .providers import PASS_PARAMS, ProviderError
from .router import AllProvidersFailed, Router

log = logging.getLogger("ai_failover")

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Failover Gateway - Dashboard</title>
<style>
:root{--bg:#0b0a22;--card:#16143a;--ink:#f4f1ff;--dim:#9a96c8;--ok:#7dffb0;--bad:#ff5d73;--amb:#ffb347}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:system-ui,sans-serif;padding:18px}
h1{font-size:22px;margin:0 0 4px}.sub{color:var(--dim);font-size:14px;margin-bottom:16px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.card{background:var(--card);border-radius:14px;padding:14px;border:1px solid #ffffff1f}
.card.bad{border-color:#ff5d7355}.card.ok{border-color:#7dffb044}
.name{font-weight:700;font-size:17px;display:flex;justify-content:space-between;align-items:center}
.dot{width:12px;height:12px;border-radius:50%;background:var(--ok)}.bad .dot{background:var(--bad)}
.model{color:var(--dim);font-size:12px;margin:2px 0 10px;word-break:break-all}
.row{display:flex;justify-content:space-between;font-size:14px;margin-top:4px}
.err{color:var(--dim);font-size:12px;margin-top:8px;word-break:break-word}
.state{font-weight:700}.ok .state{color:var(--ok)}.bad .state{color:var(--bad)}
.tot{display:flex;gap:18px;margin-bottom:16px;flex-wrap:wrap}.tot div{background:var(--card);padding:10px 16px;border-radius:12px}
.tot b{display:block;font-size:22px;color:var(--amb)}
#key{display:none;margin-bottom:12px}input{padding:9px;border-radius:8px;border:1px solid #ffffff33;background:var(--card);color:var(--ink)}
button{padding:9px 14px;border-radius:8px;border:0;background:var(--amb);font-weight:700}
</style></head><body>
<h1>AI Failover Gateway</h1><div class="sub">UOBI TECHNOLOGY - live provider status (refreshes every 3 s)</div>
<div id="key"><input id="k" type="password" placeholder="Gateway key"> <button onclick="go()">Open</button></div>
<div class="tot" id="tot"></div><div class="grid" id="g"></div>
<script>
var KEY="";
function go(){KEY=document.getElementById("k").value;load()}
function esc(t){var d=document.createElement("div");d.textContent=String(t==null?"":t);return d.innerHTML}
function load(){
  var h=KEY?{"Authorization":"Bearer "+KEY}:{};
  fetch("/status",{headers:h}).then(function(r){
    if(r.status==401){document.getElementById("key").style.display="block";return null}
    document.getElementById("key").style.display="none";return r.json()
  }).then(function(d){
    if(!d)return;var ok=0,bad=0,s=0,f=0,html="";
    d.forEach(function(p){
      if(p.available)ok++;else bad++;s+=p.successes;f+=p.failures;
      html+='<div class="card '+(p.available?"ok":"bad")+'"><div class="name">'+esc(p.name)+'<span class="dot"></span></div>'
       +'<div class="model">'+esc(p.model)+'</div>'
       +'<div class="row"><span>State</span><span class="state">'+(p.available?"ready":"cooling down "+Math.ceil(p.cooldown_remaining_s)+"s")+'</span></div>'
       +'<div class="row"><span>Successful</span><span>'+p.successes+'</span></div>'
       +'<div class="row"><span>Failed</span><span>'+p.failures+'</span></div>'
       +(p.last_error?'<div class="err">'+esc(p.last_error)+'</div>':"")+'</div>'
    });
    document.getElementById("tot").innerHTML='<div><b>'+ok+'</b>ready</div><div><b>'+bad+'</b>cooling down</div><div><b>'+s+'</b>answers</div><div><b>'+f+'</b>failovers</div>';
    document.getElementById("g").innerHTML=html
  }).catch(function(){})
}
load();setInterval(load,3000);
</script></body></html>"""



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
                                        "endpoints": ["/dashboard", "/status", "/health", "/v1/models",
                                                      "POST /v1/chat/completions"]})
            if self.path == "/health":
                return self._json(200, {"ok": True})
            if self.path == "/dashboard":
                data = DASHBOARD_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                return self.wfile.write(data)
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
            if body.get("stream"):
                return self._stream(messages, params)
            try:
                resp = router.chat(messages, **params)
            except AllProvidersFailed as e:
                return self._all_failed(e)
            self._json(200, resp)

        def _all_failed(self, e: AllProvidersFailed) -> None:
            self._json(503, {"error": {"message": "all providers failed",
                                       "type": "all_providers_failed", "details": e.errors}})

        def _sse(self, obj) -> None:
            payload = obj if isinstance(obj, str) else json.dumps(obj)
            self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
            self.wfile.flush()

        def _stream(self, messages, params) -> None:
            """Real streaming. Failover happens before the first token; after that the stream is committed."""
            gen = router.chat_stream(messages, **params)
            try:
                first = next(gen)  # blocks until a provider really starts answering (or all fail)
            except AllProvidersFailed as e:
                return self._all_failed(e)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            try:
                self._sse(first)
                for chunk in gen:
                    self._sse(chunk)
            except OSError:  # the client disconnected: stop reading from the provider
                gen.close()
                return
            except ProviderError as e:  # provider died after the first token: tell the client
                try:
                    self._sse({"error": {"message": str(e), "type": "stream_interrupted"}})
                except OSError:
                    return
            try:
                self._sse("[DONE]")
            except OSError:
                pass

    return ThreadingHTTPServer((host, port), Handler)
