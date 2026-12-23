"""An offline tour and an interactive chat with in-memory storage."""

import json
import time

from elay_home.chat import commands, drafts
from elay_home.settings import NAMES, ROOT
from elay_home.storage import bind, connect, enabled


def example_cards():
    db = connect()
    try:
        bind(db, -1, 1, list(range(1, len(NAMES) + 1)), "demo")
        source = ROOT / "examples" / "scenarios.json"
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
                card = commands.handle(db, m)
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
                content = "My tasks" if "tasks" in enabled(db) else "/menu"
            if content == "/quit":
                return
            with db:
                if (
                    content.isascii()
                    and content.isdigit()
                    and len(content) <= 2
                    and 1 <= int(content) <= len(choices)
                ):
                    result = commands.button(db, person, choices[int(content) - 1]["callback_data"])
                else:
                    msg = {
                        "from": {"id": person},
                        "chat": {"id": -1},
                        "message_thread_id": 1,
                        "message_id": index,
                        "date": int(time.time()),
                        "text": content,
                    }
                    draft = drafts.load(db, person)
                    if draft and draft.get("prompt") and not content.startswith("/"):
                        msg["reply_to_message"] = {
                            "from": {"is_bot": True, "username": "demo"},
                            "message_thread_id": 1,
                            "message_id": draft["prompt"],
                        }
                    result = commands.handle(db, msg)
                choices = []
                if isinstance(result, tuple):
                    text, options = result
                    print(text)
                    drafts.bind_prompt(db, person, {"message_id": index}, options)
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
