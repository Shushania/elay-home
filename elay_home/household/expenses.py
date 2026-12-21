"""A manual ledger with positive integer cents and one entry per Telegram message."""

import re
from datetime import datetime
from decimal import Decimal

from elay_home.settings import ZONE
from elay_home.storage import today

RULES = {
    "Dining": r"cafe|café|restaurant|pizza|diner",
    "Groceries": r"grocer|food|milk|bread|market|fruit",
    "Transport": r"\bbus\b|taxi|metro|train|fuel",
    "Home": r"\brent\b|internet|repair",
    "Gifts": r"gift|flowers",
    "Leisure": r"movie|cinema|concert",
}
EDITABLE = tuple(RULES) + ("Other",)


def change_category(db, number, name, previous):
    return (
        name in EDITABLE
        and db.execute(
            "UPDATE expenses SET category=? WHERE id=? AND cancelled=0 AND category=?",
            (name, number, previous),
        ).rowcount
        == 1
    )


def record(db, text, *, sent_at, reference, payer):
    s = text.strip()
    m = re.fullmatch(
        r"(?:(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))? )?(.{2,80}?) (\d{1,7}(?:[.,]\d{1,2})?) ?₽?",
        s,
        re.IGNORECASE,
    )
    if not m or "?" in s or not any(c.isalpha() for c in m[4]) or re.search(r"\d$", m[4]):
        return None
    day = datetime.fromtimestamp(sent_at, ZONE).date()
    if m[1]:
        try:
            day = day.replace(year=int(m[3] or day.year), day=int(m[1]), month=int(m[2]))
        except ValueError:
            return None
    if day > today():
        return None
    label = m[4]
    cents = int(Decimal(m[5].replace(",", ".")) * 100)
    if cents <= 0:
        return None
    cat = next(
        (name for name, pattern in RULES.items() if re.search(pattern, label, re.IGNORECASE)),
        "Other",
    )
    cur = db.execute(
        """INSERT OR IGNORE INTO expenses(ref,day,title,cents,category,payer)
                        VALUES (?,?,?,?,?,?)""",
        (reference, str(day), label, cents, cat, payer),
    )
    return cur.lastrowid if cur.rowcount else 0


def current_month(db, day):
    return db.execute(
        """SELECT id,title,cents,category,payer FROM expenses WHERE cancelled=0
           AND day BETWEEN ? AND ? ORDER BY day DESC,id DESC""",
        (str(day.replace(day=1)), str(day)),
    ).fetchall()


def details(db, number):
    return db.execute(
        "SELECT title,cents,category FROM expenses WHERE id=? AND cancelled=0", (number,)
    ).fetchone()


def cancel(db, number):
    return bool(
        db.execute("UPDATE expenses SET cancelled=1 WHERE id=? AND cancelled=0", (number,)).rowcount
    )
