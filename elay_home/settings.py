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


def validate(cfg, live):
    if not isinstance(cfg, dict):
        raise TypeError("Invalid configuration")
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
