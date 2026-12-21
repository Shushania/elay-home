"""Run with python -m elay_home. The default is an offline demo."""

import argparse
import json
import os
import sqlite3
import time

from elay_home.demo import demo, playground
from elay_home.settings import CFG, CONFIG, DATA, exclusive
from elay_home.storage import open_household


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Elay Home")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--demo", action="store_true")
    group.add_argument("--try-it", action="store_true")
    group.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.try_it:
        return playground()
    if not args.live:
        return demo()
    os.umask(0o077)
    with exclusive(DATA):
        if json.loads(CONFIG.read_text(encoding="utf-8")) != CFG:
            raise SystemExit("Settings changed while launching. Please start again.")
        serve()


def serve():
    from elay_home.telegram.api import transport
    from elay_home.telegram.dispatch import tick

    api = transport()
    db = open_household(DATA, CFG, api("getMe")["username"])
    print("Elay Home is running. Send /menu in the paired topic. Ctrl+C stops the bot.", flush=True)
    while True:
        try:
            tick(db, api)
        except RuntimeError:
            print("Telegram update failed. Retrying in 15 seconds.", flush=True)
            time.sleep(15)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
        raise SystemExit(
            "Check settings and Telegram access. Error type: " + type(exc).__name__
        ) from None
