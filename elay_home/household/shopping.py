"""A shared list. Only open items count towards duplicates."""

import re

from elay_home.storage import today


def entries(db):
    return db.execute(
        "SELECT id,label,created FROM entries WHERE kind='buy' AND done=0 ORDER BY id DESC"
    ).fetchall()


QUANTITY = re.compile(
    r"(?:about |around )?\d+(?:[.,]\d+)?\s*(?:kg|g|ml|l|lb|oz|pcs|packs?|lit(?:er|re)s?)",
    re.IGNORECASE,
)


def split_items(value):
    """Keep hard line breaks, decimal commas and weights attached to the right product."""
    unique = {}
    for line in re.split(r"[;\r\n]+", value):
        line = re.sub(r"^(?:[-*•]|\d{1,2}[.)])\s+", "", line.strip())
        group = []
        for item in re.split(r"(?<!\d),|,(?!\d)", line):
            label = " ".join(item.split())
            if not label:
                continue
            if group and QUANTITY.fullmatch(label):
                group[-1] += " · " + label
            else:
                group.append(label)
        for label in group:
            unique.setdefault(label.casefold(), label)
    return list(unique.values())


def add_items(db, value):
    used = {s.casefold() for _, s, _ in entries(db)}
    for label in split_items(value):
        if label.casefold() not in used:
            db.execute(
                "INSERT INTO entries(kind,label,created) VALUES('buy',?,?)", (label, str(today()))
            )


def bought(db, number):
    db.execute("UPDATE entries SET done=1 WHERE kind='buy' AND id=? AND done=0", (number,))


def bought_by_name(db, text):
    targets = {v.casefold() for v in split_items(text)}
    for i, label, _ in entries(db):
        if label.casefold() in targets:
            bought(db, i)
