"""Failover router: tries providers in order, skips exhausted ones for a while."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional

from .providers import Provider, ProviderError

log = logging.getLogger("ai_failover")

DEFAULT_COOLDOWNS = {
    "rate_limit": 60,     # per-minute limits: try again soon
    "quota": 900,         # quota / credits finished: wait 15 min
    "auth": 3600,         # bad key: wait 1 hour
    "not_found": 3600,    # wrong / retired model name: fix config.json
    "server": 30,         # provider down / 5xx
    "network": 30,
    "bad_request": 0,     # our request is wrong: no cooldown, just try the next one
}
MAX_COOLDOWN = 6 * 3600


class AllProvidersFailed(Exception):
    def __init__(self, errors: List[str]):
        super().__init__("All providers failed: " + " | ".join(errors))
        self.errors = errors


@dataclass
class Slot:
    provider: Provider
    cooldown_until: float = 0.0
    successes: int = 0
    failures: int = 0
    last_error: str = ""

    @property
    def name(self) -> str:
        return self.provider.name


def _has_payload(chunk: Dict[str, Any]) -> bool:
    """True once a stream chunk carries real output (text, tool call, reasoning or a finish reason)."""
    for ch in chunk.get("choices") or []:
        if ch.get("finish_reason"):
            return True
        for key, value in (ch.get("delta") or {}).items():
            if key != "role" and value:
                return True
    return False


class Router:
    def __init__(self, providers: List[Provider], strategy: str = "failover",
                 cooldowns: Optional[Dict[str, float]] = None):
        if not providers:
            raise ValueError("No providers loaded. Add at least one API key to your .env file (see .env.example).")
        if strategy not in ("failover", "round_robin"):
            raise ValueError("strategy must be 'failover' or 'round_robin'")
        self.slots = [Slot(p) for p in providers]
        self.strategy = strategy
        self.cooldowns = {**DEFAULT_COOLDOWNS, **(cooldowns or {})}
        self._lock = threading.Lock()
        self._rr = 0

    @classmethod
    def from_config(cls, path: str = "config.json") -> "Router":
        from .config import build_router
        return build_router(path)

    # ---- internals -------------------------------------------------------
    def _order(self) -> List[Slot]:
        now = time.time()
        with self._lock:
            avail = [s for s in self.slots if s.cooldown_until <= now]
            if not avail:  # everything cooling down: still try the one that recovers first
                return [min(self.slots, key=lambda s: s.cooldown_until)]
            if self.strategy == "round_robin":
                k = self._rr % len(avail)
                self._rr += 1
                avail = avail[k:] + avail[:k]
            return avail

    def _fail(self, slot: Slot, err: ProviderError) -> None:
        secs = err.retry_after if err.retry_after else self.cooldowns.get(err.kind, 30)
        secs = min(secs, MAX_COOLDOWN)
        with self._lock:
            slot.failures += 1
            slot.last_error = str(err)[:200]
            slot.cooldown_until = time.time() + secs if secs > 0 else 0.0
        log.warning("%s failed (%s) -> %s", slot.name, err.kind,
                    f"cooldown {int(secs)}s" if secs > 0 else "trying next")

    def _ok(self, slot: Slot) -> None:
        with self._lock:
            slot.successes += 1
            slot.cooldown_until = 0.0
            slot.last_error = ""

    # ---- public API ------------------------------------------------------
    def chat(self, messages: List[Dict[str, Any]], **params: Any) -> Dict[str, Any]:
        errors: List[str] = []
        for slot in self._order():
            try:
                resp = slot.provider.chat(messages, **params)
            except ProviderError as e:
                self._fail(slot, e)
                errors.append(f"{slot.name}: {e}")
                continue
            except Exception as e:  # unexpected adapter bug: never crash the failover loop
                self._fail(slot, ProviderError(f"{type(e).__name__}: {e}", kind="server"))
                errors.append(f"{slot.name}: {type(e).__name__}: {e}")
                continue
            self._ok(slot)
            resp["provider"] = slot.name
            return resp
        raise AllProvidersFailed(errors)

    def chat_stream(self, messages: List[Dict[str, Any]], **params: Any) -> Iterator[Dict[str, Any]]:
        """Stream the answer as OpenAI-style chunks.

        Failover works until the first real output arrives: a provider that fails, rate-limits or
        sends nothing before that is skipped and the next one is tried. Once output has started it
        cannot be moved to another provider, so a later failure is re-raised as ProviderError
        (the provider is still put on cooldown for the next request).
        """
        errors: List[str] = []
        for slot in self._order():
            gen = slot.provider.chat_stream(messages, **params)
            held: List[Dict[str, Any]] = []
            committed = False
            try:
                for chunk in gen:
                    chunk["provider"] = slot.name
                    if committed:
                        yield chunk
                        continue
                    held.append(chunk)
                    if _has_payload(chunk):
                        committed = True
                        yield from held
                        held = []
                if not committed:
                    raise ProviderError("provider sent an empty stream", kind="server")
            except Exception as e:  # ProviderError, or an unexpected adapter bug
                err = e if isinstance(e, ProviderError) else ProviderError(
                    f"{type(e).__name__}: {e}", kind="server")
                self._fail(slot, err)
                if committed:
                    raise err
                errors.append(f"{slot.name}: {err}")
                continue
            finally:
                gen.close()
            self._ok(slot)
            return
        raise AllProvidersFailed(errors)

    def ask(self, prompt: str, system: Optional[str] = None, **params: Any) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
        return self.chat(msgs, **params)["choices"][0]["message"]["content"]

    def status(self) -> List[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            return [{
                "name": s.name,
                "model": s.provider.model,
                "available": s.cooldown_until <= now,
                "cooldown_remaining_s": max(0, int(s.cooldown_until - now)),
                "successes": s.successes,
                "failures": s.failures,
                "last_error": s.last_error,
            } for s in self.slots]
