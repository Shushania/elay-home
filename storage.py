"""SQLite storage with an explicit scope for exactly one household."""

import re
import sqlite3
from datetime import datetime

from settings import ZONE


def today():
    return datetime.now(ZONE).date()


def get(db, key, default=""):
    row = db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def put(db, key, value):
    db.execute("INSERT OR REPLACE INTO state(key,value) VALUES (?,?)", (key, str(value)))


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


def entries(db, kind="buy"):
    return db.execute(
        "SELECT id,label,created FROM entries WHERE kind=? AND done=0 ORDER BY id DESC", (kind,)
    ).fetchall()


def change(db, kind, value):
    if kind != "buy":
        raise ValueError("Unsupported list")
    used = {s.casefold() for _, s, _ in entries(db)}
    for item in re.split(r";|(?<!\d),|,(?!\d)", value):
        label = " ".join(item.split())
        if label and label.casefold() not in used:
            db.execute(
                "INSERT INTO entries(kind,label,created) VALUES(?,?,?)", (kind, label, str(today()))
            )
            used.add(label.casefold())
