"""SQLite storage with an explicit scope for exactly one household."""

import json
import sqlite3
from datetime import datetime

from elay_home.settings import DEFAULT_FEATURES, ZONE, validate, validate_features


def today():
    return datetime.now(ZONE).date()


def get(db, key, default=""):
    row = db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def put(db, key, value):
    db.execute("INSERT OR REPLACE INTO state(key,value) VALUES (?,?)", (key, str(value)))


def enabled(db):
    raw = get(db, "features")
    return frozenset(validate_features(json.loads(raw)) if raw else DEFAULT_FEATURES)


def can_configure(db, uid):
    return get(db, "family").split()[:1] == [str(uid)]


def set_features(db, uid, selected):
    if not can_configure(db, uid):
        raise ValueError("Only the first paired account can change household settings.")
    keys = validate_features(selected)
    if set(keys) != enabled(db):
        # Invalidate pending input, assignments and carts, including those from other users.
        db.execute("DELETE FROM state WHERE key LIKE 'draft:%'")
        if (
            "shopping" not in keys
            and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='shopping_picks'"
            ).fetchone()
        ):
            db.execute("DELETE FROM shopping_picks")
        put(db, "features", json.dumps(keys))


def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS entries(
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, label TEXT,
            created TEXT, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS expenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE, day TEXT,
            title TEXT, cents INTEGER, category TEXT, payer TEXT, cancelled INTEGER DEFAULT 0);
    """)
    return db


def bind(db, chat, topic, members, bot, *, approved_extension=False, start_offset=0, labels=None):
    scope = {
        "group": str(chat),
        "home-topic": str(topic),
        "family": " ".join(map(str, members)),
        "botname": bot.lower(),
    }
    for key, value in scope.items():
        existing = get(db, key, value)
        if key == "family" and approved_extension and value.startswith(existing + " "):
            continue
        if existing != value:
            raise ValueError("This database belongs to another household.")
    if labels:
        saved = get(db, "labels").split()
        if labels[: len(saved)] != saved:
            raise ValueError("Existing names must stay in the same order.")
        scope["labels"] = " ".join(labels)
    with db:
        if approved_extension:
            db.execute("DELETE FROM state WHERE key LIKE 'draft:%'")
        if not get(db, "offset") or approved_extension:
            put(db, "offset", max(int(get(db, "offset", "0")), start_offset))
        for key, value in scope.items():
            put(db, key, value)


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
        # Use the host questionnaire once. Later menu edits survive restarts and invites.
        if not get(db, "features"):
            with db:
                put(db, "features", json.dumps(cfg.get("features", DEFAULT_FEATURES)))
        return db
    except Exception:
        db.close()
        raise


def delete_state(db, key):
    db.execute("DELETE FROM state WHERE key=?", (key,))


def purge_drafts(db, now):
    # Draft contents are temporary even if the user left the flow.
    db.execute(
        "DELETE FROM state WHERE key LIKE 'draft:%' AND CAST(substr(value,1,10) AS INTEGER)<=?",
        (now,),
    )
