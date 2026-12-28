"""Opt-in local price comparison. Never pass a Telegram message or household record."""

import json
import os
import subprocess
import sys
from pathlib import Path

UNAVAILABLE = "Packwise is unavailable. Try again later. Your shopping list is unchanged."


def configured():
    return bool(os.getenv("ELAY_PACKWISE_DIR") and os.getenv("ELAY_PACKWISE_CATALOG"))


def ask(query):
    if not configured():
        return "Packwise is off. See docs/packwise.md in Elay Home."
    if len(query) > 1200:
        return "Send up to 1200 characters after /price."
    root = Path(os.environ["ELAY_PACKWISE_DIR"])
    source = os.environ["ELAY_PACKWISE_CATALOG"]
    if not root.is_absolute() or (source != "demo" and not Path(source).is_absolute()):
        return UNAVAILABLE
    args = ["--demo"] if source == "demo" else ["--catalog", source]
    try:
        # Only the host operator can choose the trusted checkout and price file.
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", str(root / "bridge.py"), *args],
            input=json.dumps({"version": 1, "query": query}).encode("ascii"),
            cwd=root,
            env={},
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=True,
        )
        if len(result.stdout) > 48000:
            return UNAVAILABLE
        reply = json.loads(result.stdout)
        if not isinstance(reply, dict) or reply.get("version") != 1:
            return UNAVAILABLE
        text = reply.get("text")
        if not isinstance(text, str) or not text.strip() or len(text.encode("utf-16-le")) > 8192:
            return UNAVAILABLE
        return text
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        return UNAVAILABLE
