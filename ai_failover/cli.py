"""Command line interface:  serve | chat | check | models"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from typing import List, Optional

from . import __version__
from .config import build_router
from .providers import ProviderError
from .router import AllProvidersFailed, Router
from .server import make_server

BANNER = (
    "==================================================\n"
    f"  AI Failover Gateway  v{__version__}\n"
    "  Use many AI APIs as one - automatic failover\n"
    "  UOBI TECHNOLOGY | Dev by Ubaid ur Rehman\n"
    "=================================================="
)
JUNK = ("embed", "whisper", "tts", "guard", "moderation", "rerank", "image", "audio",
        "dall", "sora", "veo", "imagen", "transcribe", "speech")


def _suggest(provider, n: int = 6) -> List[str]:
    try:
        ids = provider.list_models()
    except ProviderError:
        return []
    return [i for i in ids if not any(j in i.lower() for j in JUNK)][:n]


def run_check(router: Router) -> int:
    print(f"Testing {len(router.slots)} provider slot(s)...\n")
    ok = 0
    for slot in router.slots:
        t0 = time.time()
        try:
            r = slot.provider.chat([{"role": "user", "content": "Reply with the single word: OK"}])
            ms = int((time.time() - t0) * 1000)
            text = (r["choices"][0]["message"]["content"] or "").strip().replace("\n", " ")[:30]
            print(f'  [OK]   {slot.name:<14} {slot.provider.model:<38} {ms:>5} ms  "{text or "(empty)"}"')
            ok += 1
        except ProviderError as e:
            print(f"  [FAIL] {slot.name:<14} {slot.provider.model:<38} {e.kind}: {str(e)[:90]}")
            if e.kind == "not_found":
                tips = _suggest(slot.provider)
                if tips:
                    print(f"         model not found. Some available models: {', '.join(tips)}")
                print(f"         full list: python -m ai_failover models {slot.name.split('#')[0]}")
    print(f"\n{ok}/{len(router.slots)} working.")
    return 0 if ok else 1


def run_models(router: Router, target: Optional[str], flt: Optional[str]) -> int:
    if not target:
        print("Usage: python -m ai_failover models <provider> [filter]")
        print("Loaded providers: " + ", ".join(sorted({s.name.split('#')[0] for s in router.slots})))
        return 1
    slots = [s for s in router.slots if s.name.split("#")[0] == target]
    if not slots:
        print(f"Provider '{target}' is not loaded (no key in .env?). Loaded: "
              + ", ".join(sorted({s.name.split('#')[0] for s in router.slots})))
        return 1
    try:
        ids = slots[0].provider.list_models()
    except ProviderError as e:
        print(f"Could not list models: {e}")
        return 1
    if flt:
        ids = [i for i in ids if flt.lower() in i.lower()]
    print(f"{len(ids)} model(s) for {target}" + (f" matching '{flt}'" if flt else "") + ":")
    for i in ids:
        print("  " + i)
    print(f"\nTo use one, set it as \"model\" for '{target}' in config.json")
    return 0


def run_chat(router: Router) -> int:
    print(BANNER)
    print("Providers loaded: " + ", ".join(s.name for s in router.slots))
    print("Type a message and press Enter.   Commands: /new  /status  /exit\n")
    history: List[dict] = []
    while True:
        try:
            q = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        low = q.lower()
        if low in ("/exit", "exit", "quit", "/quit"):
            break
        if low in ("/new", "new"):
            history.clear()
            print("-- new conversation --\n")
            continue
        if low in ("/status", "status"):
            for s in router.status():
                state = "ready" if s["available"] else f"cooling down {s['cooldown_remaining_s']}s"
                print(f"  {s['name']:<14} {state:<22} ok={s['successes']} failed={s['failures']}")
            print()
            continue
        history.append({"role": "user", "content": q})
        parts: List[str] = []
        who = ""
        try:
            for chunk in router.chat_stream(history):
                if not who:
                    who = f"\nAI [{chunk['provider']} | {chunk.get('model', '?')}]:\n"
                choices = chunk.get("choices") or []
                text = ((choices[0].get("delta") or {}).get("content") or "") if choices else ""
                if text:
                    if not parts:
                        print(who, end="")
                    parts.append(text)
                    print(text, end="", flush=True)
            if not parts:
                print(who + "(empty answer)", end="")
            print("\n")
        except AllProvidersFailed as e:
            history.pop()
            print("All providers failed:")
            for err in e.errors:
                print("  -", err[:140])
            print()
            continue
        except ProviderError as e:  # the provider died while answering
            history.pop()
            print(f"\n  [stream interrupted: {str(e)[:140]}] - please ask again\n")
            continue
        history.append({"role": "assistant", "content": "".join(parts)})
    return 0


def run_serve(router: Router, host: str, port: int) -> int:
    print(BANNER)
    key = os.environ.get("GATEWAY_API_KEY") or None
    srv = make_server(router, host, port, key)
    print(f"Providers loaded: {', '.join(s.name for s in router.slots)}")
    print(f"Server running at http://{host}:{port}/v1  ({'API key required' if key else 'no auth'})")
    print("Status page: /status      Stop with Ctrl+C\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(
        prog="ai-failover", description="AI Failover Gateway - many AI APIs as one.")
    ap.add_argument("command", nargs="?", default="serve", choices=["serve", "chat", "check", "models"],
                    help="serve (default) | chat | check | models <provider> [filter]")
    ap.add_argument("target", nargs="?")
    ap.add_argument("filter", nargs="?")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)

    if args.command == "serve":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    else:  # show only failover warnings
        logging.basicConfig(level=logging.WARNING, format="  [failover] %(message)s")

    try:
        router = build_router(args.config)
    except FileNotFoundError:
        sys.exit(f"Cannot find {args.config}. Run this command from the project folder.")
    except ValueError as e:
        sys.exit(str(e))

    if args.command == "chat":
        code = run_chat(router)
    elif args.command == "check":
        print(BANNER)
        code = run_check(router)
    elif args.command == "models":
        code = run_models(router, args.target, args.filter)
    else:
        code = run_serve(router, args.host, args.port)
    sys.exit(code)


if __name__ == "__main__":
    main()
