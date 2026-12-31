"""
What each model costs today, and whether its maker still offers it: read once a day from the makers' own public lists.

WHY (Michele, 2026-12-31: "I want to be sure every model in the list is really available and the costs are always up to
date"): agents/pricing.py's table is written by hand, and in the two months before that day a dozen of OpenRouter's prices
had moved under it, some by five times. The table stays, as what a computer with no network falls back on.

WHAT IS READ, ALL FREE, NO MODEL IS EVER CALLED:
  - OpenRouter's public list (no key, nothing about the person in the request): the prices of its own models and, for the
    same models sold by Anthropic, OpenAI and xAI themselves, their makers' list prices, which it carries unchanged (all of
    ours compared, 2026-12-31). Not DeepSeek's own API: there OpenRouter lists other hosts' prices.
  - each provider's own list of models, asked with the key the person saved for it, to it alone: is the model there?

What is found is kept in a file beside the usage journal, for the next start, and given to agents/pricing.py (LIVE).
A list that doesn't answer, or an answer that looks wrong, changes nothing. MODEL_LISTS_ENV "off": never asks (the tests).
"""
import json
import os
import re
import threading
import time
import urllib.request
from typing import Callable, Optional

from agents import model_registry, pipeline_usage_log, pricing

PUBLIC_LIST = "https://openrouter.ai/api/v1/models"
MODEL_LISTS_ENV = "STACKER_MODEL_LISTS"
CHECK_EVERY = 24 * 3600
RETRY_AFTER_FAILURE = 3600
_TIMEOUT = 20
OPENROUTER_KEY = "OPENROUTER_API_KEY"
ANTHROPIC_KEY = "ANTHROPIC_API_KEY"

_lock = threading.Lock()
_state: dict = {"checked": 0.0, "next": 0.0, "offered": {}, "busy": False, "loaded": ""}


def _file() -> str:
    return os.path.join(os.path.dirname(pipeline_usage_log.JOURNAL_PATH), "model_prices.json")


def key_of(model: str) -> str:
    """The .env name of the key this model needs ("ANTHROPIC_API_KEY" for the Claude models)."""
    return model_registry.spec(model).api_key_env or ANTHROPIC_KEY


def _wire(model: str) -> str:
    return model_registry.spec(model).wire_model_id or model


def public_name(model: str) -> Optional[str]:
    """What the public list calls this model, None when its price isn't there (a model of one's own, DeepSeek's own API)."""
    key = key_of(model)
    if key == OPENROUTER_KEY:
        return _wire(model)
    if key == ANTHROPIC_KEY:   # claude-opus-5-6 -> anthropic/claude-opus-5.6
        return "anthropic/" + re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", model)
    return {"OPENAI_API_KEY": "openai/", "XAI_API_KEY": "x-ai/"}[key] + model if key in ("OPENAI_API_KEY", "XAI_API_KEY") else None


def _million(value) -> Optional[float]:
    try:
        return round(float(value) * 1_000_000, 6)
    except (TypeError, ValueError):
        return None


def read_price(entry: dict) -> Optional[dict]:
    """One model of the public list -> {"price": [read, written], "cached": or None, "long": [threshold, [read, written]] or None}."""
    listed = (entry or {}).get("pricing") or {}
    price = [_million(listed.get("prompt")), _million(listed.get("completion"))]
    if None in price or not all(0 < p < 1000 for p in price):   # free, "it depends" (-1), or not a price
        return None
    found = {"price": price, "cached": _million(listed.get("input_cache_read")), "long": None}
    for tier in listed.get("overrides") or []:
        above = [_million(tier.get("prompt")), _million(tier.get("completion"))]
        if tier.get("min_prompt_tokens") and None not in above:
            found["long"] = [int(tier["min_prompt_tokens"]), above]
            break
    return found


def _get(url: str, headers: dict) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "STACKER", "Accept": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
        return json.loads(response.read(32 << 20))


def _own_list(key: str) -> Optional[tuple]:
    """(address, headers) of one provider's own list of models, for a key that is set; None: no list to ask."""
    secret = (os.environ.get(key) or "").strip()
    if not secret:
        return None
    if key == ANTHROPIC_KEY:
        return "https://api.anthropic.com/v1/models?limit=1000", {"x-api-key": secret, "anthropic-version": "2023-06-01"}
    spec = next((model_registry.spec(m) for m in model_registry.selectable_ids() if key_of(m) == key), None)
    base = spec and ((os.environ.get(spec.base_url_env or "") or "").strip() or spec.default_base_url)
    return (base.rstrip("/") + "/models", {"Authorization": f"Bearer {secret}"}) if base else None


def _names(answer: dict) -> list:
    return sorted({one["id"] for one in answer.get("data") or [] if isinstance(one, dict) and one.get("id")})


def read_lists(get: Callable[[str, dict], dict] = _get) -> dict:
    """{"prices": {model: ...}, "offered": {key: [names]}}: what answered. Raises only when the public list didn't."""
    public = {one["id"]: one for one in get(PUBLIC_LIST, {}).get("data") or [] if isinstance(one, dict) and one.get("id")}
    prices = {}
    for model in model_registry.selectable_ids():
        found = read_price(public.get(public_name(model) or ""))
        if found:
            prices[model] = found
    offered = {OPENROUTER_KEY: sorted(public)} if public else {}
    for key in {key_of(m) for m in model_registry.selectable_ids()} - {OPENROUTER_KEY}:
        ask = _own_list(key)
        if not ask:
            continue
        try:
            names = _names(get(*ask))
        except Exception:   # its list didn't answer: nothing is said of its models
            continue
        if names:
            offered[key] = names
    return {"prices": prices, "offered": offered}


def _use(found: dict, checked: float) -> None:
    pricing.LIVE.clear()
    pricing.LIVE.update({m: p for m, p in (found.get("prices") or {}).items() if m in pricing.PRICE_PER_MILLION_TOKENS})
    _state.update(offered=found.get("offered") or {}, checked=checked)


def _load() -> None:
    """What the last check found, from its file, once for each folder."""
    if _state["loaded"] == _file():
        return
    _state.update(loaded=_file(), next=0.0)
    try:
        with open(_file(), encoding="utf-8") as f:
            kept = json.load(f)
        _use(kept, float(kept["checked"]))
        _state["next"] = _state["checked"] + CHECK_EVERY
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        _use({}, 0.0)


def check(get: Callable[[str, dict], dict] = _get, clock: Callable[[], float] = time.time) -> bool:
    """Read the lists now. False when they didn't answer: what was known stays, and the next try is an hour later."""
    try:
        found = read_lists(get)
    except Exception:
        found = {}
    with _lock:
        _state["busy"] = False
        if not found.get("prices"):
            _state["next"] = clock() + RETRY_AFTER_FAILURE
            return False
        _use(found, clock())
        _state["next"] = clock() + CHECK_EVERY
        try:
            os.makedirs(os.path.dirname(_file()), exist_ok=True)
            with open(_file(), "w", encoding="utf-8") as f:
                json.dump({"checked": _state["checked"], **found}, f)
        except OSError:
            pass   # read again at the next start
    return True


def keep_fresh() -> None:
    """Use what is known, and read the lists again in the background when that is a day old. Never waits, never raises."""
    if os.environ.get(MODEL_LISTS_ENV, "").strip().lower() == "off":
        return
    with _lock:
        _load()
        if _state["busy"] or time.time() < _state["next"]:
            return
        _state["busy"] = True
    threading.Thread(target=check, name="model-lists", daemon=True).start()


def key_changed() -> None:
    """A key was saved or removed: its provider's list is worth reading now."""
    with _lock:
        _state["next"] = 0.0


def checked_on() -> str:
    """The day the lists were last read ("2026-12-31"), "" when never."""
    return time.strftime("%Y-%m-%d", time.localtime(_state["checked"])) if _state["checked"] else ""


def gone(model: str) -> bool:
    """Its provider's list was read and doesn't have it. False when nothing is known."""
    names = _state["offered"].get(key_of(model))
    if not names:
        return False
    wire = _wire(model)
    # A dated name stands for the plain one: Anthropic lists claude-haiku-4-5 as claude-haiku-4-5-20251001.
    return not any(n == wire or re.fullmatch(re.escape(wire) + r"-\d{8}", n) for n in names)
