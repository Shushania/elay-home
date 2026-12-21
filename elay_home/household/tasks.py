"""One-time tasks, daily reminders and alternating chores."""

from datetime import timedelta

from elay_home.settings import NAMES
from elay_home.storage import get


def owners():
    return {**{str(i): name for i, name in enumerate(NAMES, 1)}, "all": "Shared"}


def who(db, uid):
    return next(
        (str(i) for i, member in enumerate(get(db, "family").split(), 1) if member == str(uid)),
        "all",
    )


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS tasks(
        id INTEGER PRIMARY KEY, label TEXT NOT NULL, daily INTEGER NOT NULL,
        start_day TEXT NOT NULL, clock TEXT NOT NULL, last_sent TEXT, done INTEGER DEFAULT 0,
        end_day TEXT, owner TEXT NOT NULL)""")


def opened(db):
    init(db)
    return db.execute(
        "SELECT id,label,daily,start_day,clock,last_sent,end_day,owner FROM tasks WHERE done=0 ORDER BY start_day,clock,id"
    ).fetchall()


def assign(db, number, person):
    if person not in owners():
        return False
    return bool(
        db.execute(
            """UPDATE tasks SET owner=? WHERE id=? AND done=0
                       AND (daily<>2 OR ?<>'all')""",
            (person, number, person),
        ).rowcount
    )


def save(db, label, daily, start, clock, end, assigned):
    for r in opened(db):
        if (
            r[1].casefold() == label.casefold()
            and r[2] == daily
            and (daily or r[3] == start)
            and r[4] == clock
            and r[6] == end
            and (daily == ROTATE or r[7] == assigned)
        ):
            return None
    return db.execute(
        "INSERT INTO tasks(label,daily,start_day,clock,end_day,owner) VALUES(?,?,?,?,?,?)",
        (label, daily, start, clock, end, assigned),
    ).lastrowid


ROTATE = 2


def close_task(db, number, day, stop=False):
    row = next((r for r in opened(db) if r[0] == int(number)), None)
    if (
        not row
        or not db.execute("UPDATE tasks SET done=1 WHERE id=? AND done=0", (number,)).rowcount
    ):
        return None, None
    tomorrow = str(day + timedelta(days=1))
    if stop or row[2] != ROTATE or (row[6] and row[6] < tomorrow):
        return row, None
    other = str(int(row[7]) % len(NAMES) + 1)
    nxt = db.execute(
        "INSERT INTO tasks(label,daily,start_day,clock,end_day,owner) VALUES(?,?,?,?,?,?)",
        (row[1], ROTATE, tomorrow, row[4], row[6], other),
    ).lastrowid
    return row, (nxt, other)


def due(db, now):
    day = str(now.date())
    clock = now.strftime("%H:%M")
    return [
        r
        for r in opened(db)
        if r[3] <= day
        and (r[2] or r[3] == day)
        and (not r[6] or day <= r[6])
        and r[4] <= clock
        and r[5] != day
    ][:8]


def mark_reminded(db, rows, day):
    db.executemany("UPDATE tasks SET last_sent=? WHERE id=?", [(str(day), r[0]) for r in rows])
