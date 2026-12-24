"""Validate a whole Telegram expense list before writing any integer kopecks."""

import re
from datetime import datetime
from decimal import Decimal

from elay_home.settings import LIMITS, ZONE
from elay_home.storage import get, put, today

RULES = {
    "Dining": r"cafe|café|restaurant|pizza|diner",
    "Groceries": r"grocer|food|milk|bread|market|fruit",
    "Transport": r"\bbus\b|taxi|metro|train|fuel",
    "Home": r"\brent\b|internet|repair|electricity|utilities|water bill|housing fee",
    "Gifts": r"gift|flowers",
    "Leisure": r"movie|cinema|concert",
}
EDITABLE = tuple(RULES) + ("Other",)
PRICE = re.compile(
    r"(?<!\S)([0-9]{1,7}(?:[.,][0-9]{1,2})?)(?:\s*(?:₽|rub))?(?=\s|$)", re.IGNORECASE
)
DATE = re.compile(r"^([0-9]{1,2})\.([0-9]{1,2})(?:\.([0-9]{4}))?(?=\s|$)")


class InvalidExpense(ValueError):
    """A short explanation suitable for the shared chat."""


def change_category(db, number, name, previous):
    return (
        name in EDITABLE
        and db.execute(
            "UPDATE expenses SET category=? WHERE id=? AND cancelled=0 AND category=?",
            (name, number, previous),
        ).rowcount
        == 1
    )


def line_items(line, number):
    prices = list(PRICE.finditer(line))
    if not prices:
        raise InvalidExpense(f"Line {number} needs an amount in RUB.")
    if prices[0].start() == 0:
        for i, price in enumerate(prices):
            end = prices[i + 1].start() if i + 1 < len(prices) else len(line)
            yield line[price.end() : end].strip(), price[1]
    elif len(prices) == 1 and prices[0].end() == len(line):
        yield line[: prices[0].start()].strip(), prices[0][1]
    else:
        raise InvalidExpense(
            f"Line {number} is unclear. Use one expense per line or put each amount first."
        )


def parse_batch(text, sent_at):
    day = datetime.fromtimestamp(sent_at, ZONE).date()
    text = text.strip()
    match = DATE.match(text)
    if (
        match
        and (match[3] or int(match[2]) <= 12)
        and not re.match(r"\s+(?:₽|rub)(?:\s|$)", text[match.end() :], re.IGNORECASE)
    ):
        try:
            day = day.replace(
                year=int(match[3] or day.year), day=int(match[1]), month=int(match[2])
            )
        except ValueError:
            raise InvalidExpense("Check the date. Use DD.MM or DD.MM.YYYY.") from None
        text = text[match.end() :].strip()
    if day > today():
        raise InvalidExpense("Choose today or a past date.")
    if re.search(r"\b(?:total|subtotal)\b", text, re.IGNORECASE):
        raise InvalidExpense("Leave out the total. Elay adds it up.")
    if not text or "?" in text:
        raise InvalidExpense("Try Expense cafe 350 or Expense 07.06 taxi 200.")
    items = []
    for number, line in enumerate(re.split(r"[;\n]", text), 1):
        line = " ".join(line.split())
        if not line:
            continue
        for label, amount in line_items(line, number):
            if (
                not 2 <= len(label) <= 80
                or not any(c.isalpha() for c in label)
                or re.search(r"(?<!\w)\d|\d$", label)
                or re.match(r"^(?:kg|g|ml|liters?|pcs|packs?)\b", label, re.IGNORECASE)
            ):
                raise InvalidExpense(f"Check the name and amount on line {number}. Try cafe 350.")
            cents = int(Decimal(amount.replace(",", ".")) * 100)
            if cents <= 0:
                raise InvalidExpense(f"Use a positive amount on line {number}.")
            category = next(
                (
                    name
                    for name, pattern in RULES.items()
                    if re.search(pattern, label, re.IGNORECASE)
                ),
                "Other",
            )
            items.append((str(day), label, cents, category))
            if len(items) > 10:
                raise InvalidExpense("Split the list into messages of up to 10 expenses each.")
    if not items:
        raise InvalidExpense("Try Expense cafe 350.")
    return items


def record_batch(db, text, *, sent_at, reference, payer):
    # Keep the pre-batch reference for item one, including cancelled expenses.
    if db.execute("SELECT 1 FROM expenses WHERE ref=?", (reference,)).fetchone():
        return []
    items = parse_batch(text, sent_at)
    saved = []
    for index, item in enumerate(items):
        ref = f"{reference}:{index}" if index else reference
        cur = db.execute(
            """INSERT INTO expenses(ref,day,title,cents,category,payer) VALUES (?,?,?,?,?,?)""",
            (ref, *item, payer),
        )
        saved.append((cur.lastrowid, *item[1:]))
    return saved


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


def limit_alerts(db, day, categories):
    """Report each configured threshold once per category and calendar month."""
    for category in sorted(categories):
        limit = LIMITS.get(category, 0) * 100
        if not limit:
            continue
        spent = db.execute(
            """SELECT COALESCE(SUM(cents),0) FROM expenses
               WHERE cancelled=0 AND category=? AND day BETWEEN ? AND ?""",
            (category, str(day.replace(day=1)), str(day)),
        ).fetchone()[0]
        level = 100 if spent >= limit else 90 if spent * 10 >= 9 * limit else 0
        key = f"limit:{day:%Y-%m}:{category}"
        if level > int(get(db, key, "0")):
            put(db, key, level)
            yield category, spent, limit


def cancel(db, number):
    return bool(
        db.execute("UPDATE expenses SET cancelled=1 WHERE id=? AND cancelled=0", (number,)).rowcount
    )
