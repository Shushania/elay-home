"""Temporary shopping selections. The caller owns the database transaction and update offset."""

import re
import secrets
import time
from typing import NamedTuple

LIFETIME = 24 * 3600
UNDO = 30 * 60


class Selection(NamedTuple):
    key: str
    page: int
    items: list
    bought: int = 0
    restored: int = 0


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS shopping_picks(
        batch TEXT, item INTEGER, selected INTEGER, owner INTEGER, expires INTEGER,
        receipt INTEGER DEFAULT 0, PRIMARY KEY(batch,item))""")
    db.execute("CREATE INDEX IF NOT EXISTS picked_item ON shopping_picks(item)")
    # A toggle from the web UI, a text command or a different checkout supersedes every
    # earlier selection and undo for that item, even if it is later opened again.
    db.execute("""CREATE TRIGGER IF NOT EXISTS invalidate_pick
        AFTER UPDATE OF done,label,kind ON entries WHEN OLD.kind='buy' AND
        (OLD.done<>NEW.done OR OLD.label<>NEW.label OR OLD.kind<>NEW.kind)
        BEGIN DELETE FROM shopping_picks WHERE item=OLD.id; END""")


def clear_expired(db, now):
    db.execute("DELETE FROM shopping_picks WHERE expires<=?", (now,))


def pending(db, oldest=False):
    items = db.execute(
        "SELECT id,label FROM entries WHERE kind='buy' AND done=0 ORDER BY id DESC"
    ).fetchall()
    return items[::-1] if oldest else items


def _save(db, items, owner, expires, receipt=False):
    key = secrets.token_hex(7)
    db.executemany(
        "INSERT INTO shopping_picks(batch,item,selected,owner,expires,receipt) VALUES(?,?,?,?,?,?)",
        [(key, i, selected, owner, expires, int(receipt)) for i, _, selected in items],
    )
    return key


def start(db, page=1, *, oldest=False):
    init(db)
    now = int(time.time())
    clear_expired(db, now)
    items = [(i, s, True) for i, s in pending(db, oldest)]
    return Selection(_save(db, items, None, now + LIFETIME), page, items)


def apply(db, uid, code, *, oldest=False):
    match = re.fullmatch(r"pick:([0-9a-f]{14}):(\d{1,7}):(all|none|save|undo|page|i\d{1,18})", code)
    if not match:
        return "expired"
    key, page, action = match[1], int(match[2]), match[3]
    init(db)
    now = int(time.time())
    # Lock for writing before reading. Toggle/commit/undo all consume the previous key.
    clear_expired(db, now)
    data = db.execute(
        """SELECT e.id,e.label,p.selected,p.owner,p.receipt FROM shopping_picks p
           JOIN entries e ON p.item=e.id WHERE p.batch=? AND e.kind='buy'
           AND e.done=p.receipt ORDER BY e.id DESC""",
        (key,),
    ).fetchall()
    if not data or bool(data[0][4]) != (action == "undo"):
        return "expired"
    owner = data[0][3]
    if owner is not None and owner != uid:
        return "busy"
    items = [row[:3] for row in data]
    if oldest:
        items.reverse()
    if action.startswith("i") and not any(i == int(action[1:]) for i, _, _ in items):
        return "expired"
    db.execute("DELETE FROM shopping_picks WHERE batch=?", (key,))
    if action == "undo":
        existing = {s.casefold() for _, s in pending(db)}
        restored = 0
        for i, label, _ in items:
            if label.casefold() not in existing:
                restored += db.execute(
                    "UPDATE entries SET done=0 WHERE id=? AND kind='buy' AND done=1", (i,)
                ).rowcount
                existing.add(label.casefold())
        return start(db, oldest=oldest)._replace(restored=restored or -1)
    if action == "save":
        chosen = [row for row in items if row[2]]
        if not chosen:
            return "expired"
        db.executemany(
            "UPDATE entries SET done=1 WHERE id=? AND kind='buy' AND done=0",
            [(i,) for i, _, _ in chosen],
        )
        receipt = _save(db, chosen, uid, now + UNDO, True)
        remaining = [(i, s, False) for i, s in pending(db, oldest)]
        return Selection(receipt, 1, remaining, bought=len(chosen))
    if action != "page":
        owner = uid
        items = [
            (
                i,
                s,
                action == "all"
                if action in ("none", "all")
                else not selected
                if action == f"i{i}"
                else selected,
            )
            for i, s, selected in items
        ]
    return Selection(_save(db, items, owner, now + LIFETIME), page, items)
