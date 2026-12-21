"""Annual gift reminders. Only store a name, day and month for a birthday."""

from datetime import date, datetime

import telegram_ui
from settings import ZONE


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS gifts(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, label_key TEXT UNIQUE,
        month INTEGER, dom INTEGER, bought_year INTEGER, reminded INTEGER)""")


def add(db, name, dom, month, day):
    init(db)
    try:
        date(2000, month, dom)
    except ValueError:
        return False
    key = name.casefold()
    db.execute(
        "INSERT OR IGNORE INTO gifts(name,label_key,month,dom) VALUES(?,?,?,?)",
        (name, key, month, dom),
    )
    return db.execute("SELECT month,dom FROM gifts WHERE label_key=?", (key,)).fetchone() == (
        month,
        dom,
    )


def birthday_rows(db, day):
    init(db)
    result = []
    for i, name, month, dom in db.execute("SELECT id,name,month,dom FROM gifts"):
        for year in range(day.year, day.year + 9):
            try:
                target = date(year, month, dom)
            except ValueError:
                continue
            if target >= day:
                result.append((i, name, target))
                break
    return sorted(result, key=lambda r: r[2])


def bought(db, number, day):
    for i, _, target in birthday_rows(db, day):
        if i == number:
            db.execute("UPDATE gifts SET bought_year=? WHERE id=?", (target.year, i))
            return True
    return False


def notify(db, api, group, thread, allowed, now=None):
    now = now or datetime.now(ZONE)
    if not 8 <= now.hour < 21 or not thread:
        return
    pending = []
    for i, name, target in birthday_rows(db, now.date()):
        left = (target - now.date()).days
        if left > 14:
            continue
        bought_year, reminded = db.execute(
            "SELECT bought_year,reminded FROM gifts WHERE id=?", (i,)
        ).fetchone()
        stage = target.year * 10 + sum(left <= threshold for threshold in (14, 7, 3))
        if bought_year != target.year and (reminded or 0) < stage:
            pending.append((stage, i, f"#{i} · {name} · {target:%d %b}"))
    if not pending or not telegram_ui.members_ok(api, group, allowed):
        return
    batch = pending[:12]
    text = (
        "Gift reminder\n"
        + "\n".join(p[2] for p in batch)
        + f"\nAlready have it? Send Gift {batch[0][1]} bought."
    )
    api(
        "sendMessage",
        chat_id=group,
        message_thread_id=thread,
        text=text,
        link_preview_options={"is_disabled": True},
    )
    with db:
        db.executemany(
            "UPDATE gifts SET reminded=? WHERE id=?", [(stage, i) for stage, i, _ in batch]
        )
