"""A shared list. Only open items count towards duplicates."""

import re

from elay_home.storage import today


def entries(db):
    return db.execute(
        "SELECT id,label,created FROM entries WHERE kind='buy' AND done=0 ORDER BY id DESC"
    ).fetchall()


def add_items(db, value):
    used = {s.casefold() for _, s, _ in entries(db)}
    for item in re.split(r";|(?<!\d),|,(?!\d)", value):
        label = " ".join(item.split())
        if label and label.casefold() not in used:
            db.execute(
                "INSERT INTO entries(kind,label,created) VALUES('buy',?,?)", (label, str(today()))
            )
            used.add(label.casefold())


def bought(db, number):
    db.execute("UPDATE entries SET done=1 WHERE kind='buy' AND id=? AND done=0", (number,))


def bought_by_name(db, text):
    targets = {v.strip().casefold() for v in text.split(",")}
    for i, label, _ in entries(db):
        if label.casefold() in targets:
            bought(db, i)
