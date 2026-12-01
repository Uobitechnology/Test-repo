"""Loads .env + config.json and builds the Router."""
from __future__ import annotations

import json
import logging
import os
from typing import List

from .providers import Anthropic, OpenAICompatible, Provider
from .router import Router

log = logging.getLogger("ai_failover")


def load_dotenv(path: str = ".env") -> None:
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def build_providers(cfg: dict) -> List[Provider]:
    timeout = cfg.get("timeout", 60)
    out: List[Provider] = []
    for p in cfg.get("providers", []):
        if p.get("enabled", True) is False:
            continue
        raw = os.environ.get(p.get("api_keys_env", ""), "")
        keys = [k.strip() for k in raw.split(",") if k.strip()]
        if not keys:
            log.info("skipping %s (no key in %s)", p["name"], p.get("api_keys_env"))
            continue
        for i, key in enumerate(keys, 1):
            name = p["name"] if len(keys) == 1 else f"{p['name']}#{i}"
            if p.get("type") == "anthropic":
                out.append(Anthropic(name, p["model"], key,
                                     p.get("base_url", "https://api.anthropic.com"), timeout))
            else:
                out.append(OpenAICompatible(name, p["model"], key, p["base_url"], timeout))
    return out


def build_router(path: str = "config.json") -> Router:
    load_dotenv()
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    providers = build_providers(cfg)
    log.info("loaded %d provider slot(s): %s", len(providers), ", ".join(p.name for p in providers))
    return Router(providers, cfg.get("strategy", "failover"), cfg.get("cooldowns"))
