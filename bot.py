"""One Telegram topic, one household, one local SQLite file."""

import argparse
import json
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import english
import gifts
import panel
import tasks
import telegram_ui
from settings import CFG, CONFIG, DATA, NAMES, ZONE, exclusive, validate
from storage import bind, connect, get, put, today


def handle(db, msg):
    """Route a pre-authorized message. No network calls."""
    text = msg["text"].strip()
    if not text or len(text) > 2500:
        return "Send 1 to 2500 characters.", {}
    if text.startswith("/"):
        head, _, rest = text.partition(" ")
        cmd, _, tag = head.lower().partition("@")
        if tag and tag != get(db, "botname"):
            return None
        text = rest.strip() if cmd == "/do" else cmd
    return english.handle(db, msg, text)


def authorized(db, msg, sender):
    return (
        msg.get("chat", {}).get("type") == "supergroup"
        and str(msg["chat"].get("id")) == get(db, "group")
        and msg.get("is_topic_message") is True
        and str(msg.get("message_thread_id")) == get(db, "home-topic")
        and str(sender.get("id")) in get(db, "family").split()
        and not sender.get("is_bot")
        and not msg.get("sender_chat")
        and not msg.get("forward_origin")
    )


def process(db, api, update):
    members = set(get(db, "family").split())
    q = update.get("callback_query")
    if q:
        if not authorized(db, q.get("message", {}), q.get("from", {})):
            return
        response = telegram_ui.complete(db, api, q, members)
        if isinstance(response, tuple):
            sent = telegram_ui.display(api, q, response)
            panel.bind_prompt(db, q["from"]["id"], sent, response[1])
            response = "Done"
        if response:
            telegram_ui.acknowledge(api, q, response)
        return
    msg = update.get("message", {})
    if not msg.get("text") or not authorized(db, msg, msg.get("from", {})):
        return
    if not telegram_ui.members_ok(api, get(db, "group"), members):
        return
    card = handle(db, msg)
    if card is None:
        return
    text, options = card
    sent = api(
        "sendMessage",
        chat_id=msg["chat"]["id"],
        message_thread_id=msg["message_thread_id"],
        text=text,
        link_preview_options={"is_disabled": True},
        **options,
    )
    panel.bind_prompt(db, msg["from"]["id"], sent, options)


def tick(db, api):
    batch = api(
        "getUpdates",
        offset=int(get(db, "offset", "0")),
        timeout=15,
        allowed_updates=["message", "callback_query"],
    )
    for u in batch:
        if u["update_id"] < int(get(db, "offset", "0")):
            continue
        with db:
            process(db, api, u)
            put(db, "offset", u["update_id"] + 1)
    with db:
        panel.purge(db)
    args = (db, api, get(db, "group"), int(get(db, "home-topic")), set(get(db, "family").split()))
    tasks.notify(*args)
    gifts.notify(*args)
    day = str(today())
    if (
        7 <= datetime.now(ZONE).hour < 12
        and get(db, "digest") != day
        and telegram_ui.members_ok(api, args[2], args[4])
    ):
        text, keys = english.digest(db)
        api(
            "sendMessage",
            chat_id=args[2],
            message_thread_id=args[3],
            text=text,
            **keys,
        )
        with db:
            put(db, "digest", day)


def transport():
    import requests
    from dotenv import dotenv_values

    key = dotenv_values(Path.home() / "secrets.env", interpolate=False).get("ELAY_HOME_BOT_TOKEN")
    if not key:
        raise SystemExit("Set ELAY_HOME_BOT_TOKEN in ~/secrets.env using a private editor.")

    def api(method, **data):
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{key}/{method}",
                timeout=35,
                json=data,
                allow_redirects=False,
            )
            packet = resp.json()
        except (requests.RequestException, ValueError):
            raise RuntimeError("Telegram connection error") from None
        if not packet.get("ok"):
            raise RuntimeError("Telegram rejected the request")
        return packet["result"]

    return api


def example_cards():
    db = connect()
    try:
        bind(db, -1, 1, list(range(1, len(NAMES) + 1)), "demo")
        source = Path(__file__).with_name("examples.json")
        for i, example in enumerate(json.loads(source.read_text(encoding="utf-8")), 1):
            m = {
                "chat": {"id": -1},
                "message_thread_id": 1,
                "from": {"id": example["person"]},
                "message_id": i,
                "date": int(time.time()),
                "text": example["message"],
            }
            with db:
                card = handle(db, m)
            yield example, card
    finally:
        db.close()


def playground():
    """Offline Telegram simulation with the same handler and inline buttons."""

    db = connect()
    bind(db, -1, 1, list(range(1, len(NAMES) + 1)), "demo")
    print(
        "Elay · Local demo · Type a message or button number. /switch changes person. /quit exits."
    )
    person = 1
    choices = []
    content = "/menu"
    try:
        index = 0
        while True:
            index += 1
            if content == "/switch":
                person = person % len(NAMES) + 1
                content = "My tasks"
            if content == "/quit":
                return
            with db:
                if (
                    content.isascii()
                    and content.isdigit()
                    and len(content) <= 2
                    and 1 <= int(content) <= len(choices)
                ):
                    result = english.button(db, person, choices[int(content) - 1]["callback_data"])
                else:
                    msg = {
                        "from": {"id": person},
                        "chat": {"id": -1},
                        "message_thread_id": 1,
                        "message_id": index,
                        "date": int(time.time()),
                        "text": content,
                    }
                    draft = panel.load(db, person)
                    if draft and draft.get("prompt") and not content.startswith("/"):
                        msg["reply_to_message"] = {
                            "from": {"is_bot": True, "username": "demo"},
                            "message_thread_id": 1,
                            "message_id": draft["prompt"],
                        }
                    result = handle(db, msg)
                choices = []
                if isinstance(result, tuple):
                    text, options = result
                    print(text)
                    panel.bind_prompt(db, person, {"message_id": index}, options)
                    for row in options.get("reply_markup", {}).get("inline_keyboard", []):
                        line = []
                        for b in row:
                            choices.append(b)
                            line.append(f"{len(choices)}. {b['text']}")
                        print("    ".join(line))
                elif result:
                    print(result)
            content = input(f"{NAMES[person - 1]} › ").strip()
    except EOFError:
        pass
    finally:
        db.close()


def demo():
    print("Elay Home  ·  Two fictional people  ·  Offline demo")
    for example, (answer, _) in example_cards():
        print(f"\n{example['intent']}\n{example['person']} › {example['message']}\n{answer}")


def open_household(folder, cfg, username):
    validate(cfg, True)
    if cfg.get("bot_username", username).lower() != username.lower():
        raise ValueError("Wrong bot for the paired household")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = connect(folder / "home.sqlite")
    try:
        members = cfg["member_ids"]
        previous = get(db, "family")
        extension = bool(previous and previous != " ".join(map(str, members)))
        bind(
            db,
            cfg["chat_id"],
            cfg["topic_id"],
            members,
            username,
            approved_extension=extension,
            start_offset=cfg.get("start_offset", 0),
            labels=cfg["labels"],
        )
        return db
    except Exception:
        db.close()
        raise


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
