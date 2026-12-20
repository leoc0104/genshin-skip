"""User preferences, stored as JSON next to the script."""

import json
import os

from . import engine, i18n

DEFAULTS = {
    "language": "en",
    "mode": engine.MODE_BACKGROUND,
    "action": "click_f",
    "interval_ms": engine.DEFAULT_INTERVAL_MS,
    "hotkey_vk": 0x77,  # F8
    "hotkey_mods": 0,
}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def load(path):
    """Saved preferences merged over the defaults; anything invalid is ignored."""
    prefs = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            stored = json.load(f)
    except (OSError, ValueError):
        return prefs
    if not isinstance(stored, dict):
        return prefs
    if stored.get("language") in i18n.LANGUAGES:
        prefs["language"] = stored["language"]
    if stored.get("mode") in engine.MODES:
        prefs["mode"] = stored["mode"]
    if stored.get("action") in engine.ACTIONS:
        prefs["action"] = stored["action"]
    if _is_int(stored.get("interval_ms")):
        prefs["interval_ms"] = engine.clamp_interval(stored["interval_ms"])
    vk, mods = stored.get("hotkey_vk"), stored.get("hotkey_mods")
    if _is_int(vk) and 0 < vk < 256 and _is_int(mods) and 0 <= mods <= 0xF:
        prefs["hotkey_vk"], prefs["hotkey_mods"] = vk, mods
    return prefs


def save(path, prefs):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(prefs, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass
