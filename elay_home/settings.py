"""Public defaults for offline mode. Live settings stay outside the source tree."""

import fcntl
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = Path.home() / ".elay-home"
CONFIG = DATA / "settings.json"
LIVE = "--live" in sys.argv
SOURCE = CONFIG if LIVE else ROOT / "examples" / "settings.example.json"

FEATURES = {
    "tasks": "Tasks & rotations",
    "shopping": "Shopping list",
    "meals": "Meals & basket",
    "expenses": "Expenses",
    "birthdays": "Birthdays & gifts",
    "feeding": "First foods",
    "digest": "Morning digest",
    "feedback": "Ideas & issues",
}
# Legacy households keep their current sections. New modules require opt-in.
DEFAULT_FEATURES = ("tasks", "shopping", "meals", "expenses", "birthdays", "digest")


def validate_features(selected):
    if not isinstance(selected, list) or not all(
        isinstance(key, str) and key in FEATURES for key in selected
    ):
        raise ValueError("Choose known feature names.")
    if len(set(selected)) != len(selected) or not set(selected) - {"digest"}:
        raise ValueError("Choose at least one section and enter each choice once.")
    return [key for key in FEATURES if key in selected]


def validate(cfg, live):
    if not isinstance(cfg, dict):
        raise TypeError("Invalid configuration")
    if "features" in cfg:
        validate_features(cfg["features"])
    labels = cfg.get("labels")
    if (
        not isinstance(labels, list)
        or not labels
        or not all(isinstance(s, str) and s.isalpha() and 2 <= len(s) <= 18 for s in labels)
    ):
        raise ValueError("Check the display names")
    names = {name.casefold() for name in labels}
    if len(names) != len(labels) or names & {
        "me",
        "shared",
        "today",
        "tomorrow",
        "daily",
        "mine",
        "all",
        "menu",
        "back",
        "cancel",
        "done",
    }:
        raise ValueError("Choose distinct labels")
    ids = cfg.get("member_ids")
    if live and not (
        type(cfg.get("chat_id")) is int
        and cfg["chat_id"] < 0
        and type(cfg.get("topic_id")) is int
        and cfg["topic_id"] > 0
        and isinstance(ids, list)
        and len(ids) == len(labels)
        and all(type(n) is int and n > 0 for n in ids)
        and len(set(ids)) == len(ids)
    ):
        raise ValueError("Check chat_id, topic_id and member_ids")
    if not isinstance(cfg.get("monthly_limits_rub"), dict) or not all(
        type(n) is int and n > 0 for n in cfg["monthly_limits_rub"].values()
    ):
        raise ValueError("Limits must be positive integers")
    offset = cfg.get("start_offset", 0)
    if type(offset) is not int or offset < 0:
        raise ValueError("Invalid start offset")
    if "bot_username" in cfg and not isinstance(cfg["bot_username"], str):
        raise ValueError("Invalid bot name")
    ZoneInfo(cfg["timezone"])
    return cfg


try:
    CFG = validate(json.loads(SOURCE.read_text(encoding="utf-8")), LIVE)
except (OSError, KeyError, TypeError, ValueError):
    sys.exit("Check settings.json and the time zone. See examples/settings.example.json.")
NAMES = CFG["labels"]
ZONE = ZoneInfo(CFG["timezone"])
LIMITS = CFG["monthly_limits_rub"]


@contextmanager
def exclusive(folder):
    """Protect live polling and enrollment from concurrent local launches."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (folder / "bot.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit(
                "Elay is already running. Stop it before changing the household."
            ) from None
        yield
