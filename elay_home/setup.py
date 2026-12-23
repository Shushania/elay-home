"""One-time, local onboarding for one new bot. Never sends a Telegram message."""

import json
import os
import re
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from elay_home.household.expenses import EDITABLE
from elay_home.settings import (
    CFG,
    DATA,
    DEFAULT_FEATURES,
    FEATURES,
    exclusive,
    validate,
    validate_features,
)
from elay_home.storage import open_household
from elay_home.telegram.access import members_ok
from elay_home.telegram.api import transport


def local_zone():
    try:
        name = str(Path("/etc/localtime").resolve()).split("/zoneinfo/")[1]
        ZoneInfo(name)
        return name
    except (OSError, IndexError, ValueError, ZoneInfoNotFoundError):
        return "UTC"


def choose_features(ask):
    print("Which features should your household use? * marks the defaults.")
    numbers = {}
    for i, (key, label) in enumerate(FEATURES.items(), 1):
        numbers[str(i)] = key
        print(f"  {i}  {'*' if key in DEFAULT_FEATURES else ' '} {label}")
    print("First foods starts empty. The digest covers tasks, shopping and active food plans.")
    while True:
        raw = ask("Numbers, e.g. 1,2 or Enter for defaults: ").strip().lower()
        if not raw:
            return list(DEFAULT_FEATURES)
        try:
            return validate_features([numbers.get(v, v) for v in re.split(r"[, ]+", raw)])
        except ValueError as exc:
            print(exc)


def questionnaire(ask):
    print("1 / 3   Set up your household in Telegram")
    while True:
        labels = [v.strip() for v in ask("Household names, separated by commas: ").split(",")]
        try:
            cfg = validate(dict(CFG, labels=labels, monthly_limits_rub={}), False)
            break
        except ValueError:
            print("Use unique first names of 2–18 letters each.")
    default = local_zone()
    while True:
        zone = ask(f"Time zone, e.g. Europe/Lisbon [{default}]: ").strip() or default
        try:
            ZoneInfo(zone)
            cfg["timezone"] = zone
            break
        except (ValueError, ZoneInfoNotFoundError):
            print("Use an IANA zone such as Europe/Lisbon or UTC.")
    cfg["features"] = choose_features(ask)
    print(f"{labels[0]} can change the shared selection with /features in Telegram.")
    if "expenses" in cfg["features"] and ask(
        "Set optional monthly spending limits in RUB? [y/N] "
    ).strip().lower() in ("y", "yes"):
        for key in EDITABLE:
            while True:
                amount = ask(f"{key} · whole RUB, Enter to skip: ").strip()
                if not amount:
                    break
                if re.fullmatch(r"[1-9][0-9]{0,8}", amount):
                    cfg["monthly_limits_rub"][key] = int(amount)
                    break
                print("Enter a positive whole number, up to 9 digits.")
    return cfg


def display(value):
    # A Telegram name is untrusted terminal input.
    return "".join(ch for ch in str(value) if ch.isprintable())[:60] or "(unnamed)"


def pair(api, cfg, ask, existing=None):
    existing = existing or []
    size = len(cfg["labels"])
    slots = range(len(existing) + 1, size + 1)
    if not slots:
        raise ValueError("No new invitations")

    bot = api("getMe")
    name = bot["username"].lower()
    if api("getWebhookInfo").get("url"):
        raise SystemExit("This bot already has a webhook. Use a new bot for Elay Home.")
    if existing and name != cfg["bot_username"]:
        raise SystemExit("This is not your paired bot.")
    print("2 / 3   The private group should contain just the invited members and this bot.")
    if existing:
        print(f"Use your existing private topic with @{name}.")
    else:
        print(f"Make @{name} an admin with minimal rights. Open a new topic, outside General.")
    print("Send these messages in that same topic within five minutes, one per account.")
    started = int(time.time())
    for slot in slots:
        label = cfg["labels"][slot - 1]
        print(f"  {label}  →  /join{slot}@{name}", flush=True)
    offset = 0
    pairs = {}
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        for u in api("getUpdates", offset=offset, timeout=10, allowed_updates=["message"]):
            offset = u["update_id"] + 1
            m = u.get("message", {})
            chat = m.get("chat", {})
            sender = m.get("from", {})
            thread = m.get("message_thread_id")
            command = m.get("text", "").strip().lower()
            match = re.fullmatch(r"/join([1-9][0-9]{0,8})@" + re.escape(name), command)
            if not (
                match
                and m.get("date", 0) >= started
                and chat.get("type") == "supergroup"
                and m.get("is_topic_message")
                and thread
                and sender.get("id")
                and not sender.get("is_bot")
                and not m.get("sender_chat")
                and not m.get("forward_origin")
            ):
                continue
            key = chat["id"], thread
            slot = int(match[1])
            if slot not in slots or sender["id"] in existing:
                continue
            if existing and key != (cfg["chat_id"], cfg["topic_id"]):
                continue
            p = pairs.setdefault(key, {})
            p[slot] = sender
            if len(p) < len(slots):
                print(f"Joined {len(p)} of {len(slots)} invited accounts.", flush=True)
                continue
            ids = existing + [p[i]["id"] for i in slots]
            if len(set(ids)) != size:
                print("Each invitation requires a different account.")
                continue
            info = api("getChat", chat_id=key[0])
            if not info.get("is_forum") or info.get("username") or info.get("active_usernames"):
                raise SystemExit("Use a private group with topics enabled.")
            if api("getChatMember", chat_id=key[0], user_id=bot["id"])["status"] != "administrator":
                raise SystemExit("Give the new bot minimal admin rights and run setup again.")
            if not members_ok(api, key[0], set(ids)):
                raise SystemExit(
                    "The group must contain all and only the invited people and the bot."
                )
            cfg.update(
                chat_id=key[0],
                topic_id=thread,
                member_ids=ids,
                bot_username=name,
                start_offset=offset,
            )
            validate(cfg, True)
            print("3 / 3   Review before saving")
            print(
                "Group ·", display(info["title"]), "  Topic #", thread, "  Time ·", cfg["timezone"]
            )
            for i in slots:
                label = cfg["labels"][i - 1]
                print(label, "←", display(p[i].get("first_name", "")), "· account", ids[i - 1])
            if not existing:
                print(
                    "Features ·",
                    ", ".join(FEATURES[k] for k in cfg.get("features", DEFAULT_FEATURES)),
                )
            print("Everyone shares the same records. The first paired account manages features.")
            if (
                ask("Correct group, topic and accounts? Type yes to save: ").strip().lower()
                != "yes"
            ):
                raise SystemExit("Cancelled. No configuration saved.")
            return cfg
    raise SystemExit(
        "Pairing timed out. Run setup again and send the invitation commands when prompted."
    )


def save(cfg, folder):
    validate(cfg, True)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (folder / "home.sqlite").exists():
        raise SystemExit("Existing household database detected. Restore its original settings.")
    # Publish only a complete file and never replace concurrent or existing settings.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder) as fp:
        json.dump(cfg, fp, ensure_ascii=False, indent=2)
        fp.flush()
        os.fsync(fp.fileno())
        os.link(fp.name, folder / "settings.json")


def invite(ask=input):
    path = DATA / "settings.json"
    if not path.is_file() or path.is_symlink():
        raise SystemExit("Run setup first.")
    raw = path.read_bytes()
    cfg = validate(json.loads(raw), True)
    prior = cfg["member_ids"].copy()
    if (DATA / "home.sqlite").exists():
        db = open_household(DATA, cfg, cfg["bot_username"])
        db.close()
    print("Stop other pollers. Only invite trusted people. They can see all shared records.")
    labels = [s.strip() for s in ask("New names, separated by commas: ").split(",")]
    cfg["labels"].extend(labels)
    validate(cfg, False)
    cfg = pair(transport(), cfg, ask, existing=prior)
    if path.read_bytes() != raw:
        raise SystemExit("Settings changed. Retry enrollment.")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=DATA, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            json.dump(cfg, fp, ensure_ascii=False, indent=2)
            fp.flush()
            os.fsync(fp.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    print("Invitations accepted. Restart Elay with sh start.sh.")


def run(ask=input):
    os.umask(0o077)
    if (DATA / "settings.json").exists() or (DATA / "home.sqlite").exists():
        raise SystemExit("Existing household detected. Use sh start.sh to resume.")
    print("Elay Home  ·  First run  ·  Ctrl+C cancels without pairing")
    print("Create a new bot at https://t.me/BotFather using /newbot. Stop other pollers.")
    print("In your private editor, set ELAY_HOME_BOT_TOKEN in ~/secrets.env.")
    print(
        "Keep other entries intact. Restrict the file to your account. Never paste the token here."
    )
    ask("Press Enter once the file is ready. ")
    api = transport()
    cfg = pair(api, questionnaire(ask), ask)
    save(cfg, DATA)
    print(
        "Saved in ~/.elay-home. Once running, send /menu@" + cfg["bot_username"] + " in your topic."
    )


if __name__ == "__main__":
    try:
        os.umask(0o077)
        with exclusive(DATA):
            if sys.argv[1:] == ["--invite"]:
                invite()
            else:
                run()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("Setup cancelled.") from None
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        raise SystemExit(
            "Setup could not finish. Check Telegram access, permissions and settings. "
            + type(exc).__name__
        ) from None
