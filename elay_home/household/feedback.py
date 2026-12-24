"""Shared feedback. Store the original entry once and keep its workflow metadata separately."""

from typing import NamedTuple


class Item(NamedTuple):
    number: int
    title: str
    created: str
    done: int
    category: str
    author: str
    working: int
    decision: str
    revision: int

    @property
    def status(self):
        return "closed" if self.done else "working" if self.working else "new"


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS feedback_meta(
        entry_id INTEGER PRIMARY KEY REFERENCES entries(id),
        category TEXT NOT NULL DEFAULT 'note', author TEXT NOT NULL DEFAULT '',
        working INTEGER NOT NULL DEFAULT 0, decision TEXT NOT NULL DEFAULT '',
        revision INTEGER NOT NULL DEFAULT 0)""")


_QUERY = """SELECT e.id,e.label,e.created,e.done,COALESCE(f.category,'note'),
    COALESCE(f.author,''),COALESCE(f.working,0),COALESCE(f.decision,''),COALESCE(f.revision,0)
    FROM entries e LEFT JOIN feedback_meta f ON f.entry_id=e.id WHERE e.kind='idea'"""


def items(db, closed=False):
    init(db)
    rows = db.execute(_QUERY + " AND e.done=? ORDER BY e.id DESC", (int(closed),))
    return [Item(*row) for row in rows]


def find(db, number):
    init(db)
    row = db.execute(_QUERY + " AND e.id=?", (number,)).fetchone()
    return Item(*row) if row else None


def add(db, category, author, title, day):
    title = " ".join(title.split())
    if not 1 <= len(title) <= 400 or category not in ("idea", "issue"):
        raise ValueError("Invalid feedback")
    for item in items(db):
        if item.category in (category, "note") and item.title.casefold() == title.casefold():
            return item, False
    number = db.execute(
        "INSERT INTO entries(kind,label,created) VALUES('idea',?,?)", (title, str(day))
    ).lastrowid
    db.execute(
        "INSERT INTO feedback_meta(entry_id,category,author) VALUES(?,?,?)",
        (number, category, author),
    )
    return find(db, number), True


def update(db, number, revision, action, decision=""):
    """Caller owns the transaction, including Telegram's update offset."""
    item = find(db, number)
    if not item or item.revision != revision:
        return None
    if action not in {"work", "close", "reopen"} or (action == "reopen") != bool(item.done):
        return None
    if (action == "work" and item.working) or len(decision) > 400:
        return None
    db.execute("INSERT OR IGNORE INTO feedback_meta(entry_id) VALUES(?)", (number,))
    changed = db.execute(
        """UPDATE feedback_meta SET working=?, decision=?, revision=revision+1
           WHERE entry_id=? AND revision=?""",
        (int(action == "work"), decision or item.decision, number, revision),
    )
    if not changed.rowcount:
        return None
    db.execute(
        "UPDATE entries SET done=? WHERE id=? AND kind='idea'", (int(action == "close"), number)
    )
    return find(db, number)
