"""English Telegram interface. Reuses the household's existing SQLite records."""

import re
from datetime import date, datetime, timedelta

import basket
import expenses
import gifts
import panel
import tasks
from panel import markup
from settings import LIMITS, NAMES, ZONE
from storage import change, entries, get, today

CATEGORIES = expenses.EDITABLE
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
LUNCHES = tuple(name for name, items in basket.LUNCHES)

MENU = ("‹ Menu", "home")
HOME = [
    [("＋ New task", "new"), ("My tasks", "mine"), ("All tasks", "tasks")],
    [("Shopping list", "shopping"), ("Add items", "buy")],
    [("Weekly meals", "meals"), ("Grocery basket", "basket")],
    [("Expenses", "expenses"), ("Log expense", "expense")],
    [("Birthdays", "birthdays"), ("How to use", "help")],
]
HELP = """Elay · Try one message at a time

Task tomorrow 11:00 Collect parcel
Task me daily 09:00 Water plants
Rotate 18:00 Do dishes
Tasks · My tasks · Done 1 · Stop 1
Buy bread, apples
Bought bread
Expense cafe 350
Summary · Expenses · Undo expense 1
Birthday Alex 07.06
Birthdays · Gift 1 bought
Meals · Basket

Use YYYY-MM-DD for a task date and DD.MM for a birthday. Times are local. Amounts are in RUB."""


def card(text, rows=()):
    return text, markup(list(rows) + [[MENU]])


def money(cents):
    whole, part = divmod(cents, 100)
    return f"{whole:,}" + (f".{part:02d}" if part else "") + " RUB"


def page(items, number, action):
    number = max(1, min(number, (len(items) + 7) // 8))
    nav = []
    if number > 1:
        nav.append(("‹ Back", f"{action}:{number - 1}"))
    if number * 8 < len(items):
        nav.append(("Next ›", f"{action}:{number + 1}"))
    return items[(number - 1) * 8 : number * 8], [nav] if nav else []


def task_list(db, uid, view="tasks", number=1, selected=None):
    rows = tasks.opened(db) if selected is None else selected
    if view == "mine":
        rows = [r for r in rows if r[7] == tasks.who(db, uid)]
    rows, nav = page(rows, number, view)
    lines = [{"tasks": "Tasks", "mine": "My tasks", "today": "Today", "remind": "Reminder"}[view]]
    buttons = []
    for i, label, daily, start, clock, _, end, owner in rows:
        mode = "Taking turns" if daily == tasks.ROTATE else "Daily" if daily else start
        if end:
            mode += " through " + end
        lines.append(f"#{i} · {tasks.owners()[owner]} · {mode} at {clock}\n{label}")
        buttons.append([(f"✓ Done #{i}", "done:" + str(i)), (f"Assign #{i}", "assign:" + str(i))])
    if not rows:
        lines.append("Nothing pending.")
    return card(
        "\n".join(lines),
        buttons + nav + [[("＋ New task", "new"), ("My tasks", "mine"), ("All tasks", "tasks")]],
    )


def digest(db):
    d = str(today())
    rows = [r for r in tasks.opened(db) if r[3] <= d and (not r[6] or r[6] >= d)]
    text, keys = task_list(db, None, "today", selected=rows[:8])
    extra = " · see All tasks for more" if len(rows) > 8 else ""
    return f"Good morning!\n{text}{extra}\nShopping list · {len(entries(db))} items", keys


def new_task(db, uid, text, stamp):
    now = datetime.now(ZONE)
    sent = datetime.fromtimestamp(stamp, ZONE).date()
    rotate = text.lower().startswith("rotate ")
    if rotate:
        if len(NAMES) == 1:
            return card(
                "Invite a second member to rotate chores, or use Task me daily 18:00 Do dishes."
            )
        text = "Task me daily " + text[7:]
    users = {
        "me": tasks.who(db, uid),
        "shared": "all",
        **{n.casefold(): p for p, n in tasks.owners().items()},
    }
    pattern = r"task (?:(\w+) )?(today|tomorrow|daily|[0-9]{4}-[0-9]{2}-[0-9]{2}) (?:([01][0-9]|2[0-3]):([0-5][0-9]) )?(.{1,120})"
    m = re.fullmatch(pattern, text, re.IGNORECASE)
    if not m or (m[1] and m[1].casefold() not in users) or re.match(r"[0-9]+:", m[5]):
        return card("Try Task tomorrow 11:00 Collect parcel or Rotate 18:00 Do dishes.")
    owner = users[m[1].casefold()] if m[1] else "all"
    clock = f"{m[3] or '09'}:{m[4] or '00'}"
    label = m[5]
    day = m[2].lower()
    daily = day == "daily"
    end = None
    try:
        if daily:
            start = now.date() + timedelta(days=int(clock <= now.strftime("%H:%M")))
            if " until " in label.lower():
                label, limit = re.split(" until ", label, flags=re.IGNORECASE, maxsplit=1)
                end = str(date.fromisoformat(limit))
                if end < str(start):
                    raise ValueError()
        elif day in ("today", "tomorrow"):
            start = sent + timedelta(days=int(day == "tomorrow"))
        else:
            start = date.fromisoformat(day)
        if start < now.date() or not label.strip():
            raise ValueError()
    except ValueError:
        return card("Check the date. Use YYYY-MM-DD and a future reminder time.")
    number = tasks.save(
        db, label, tasks.ROTATE if rotate else int(daily), str(start), clock, end, owner
    )
    new = [r for r in tasks.opened(db) if r[0] == number]
    if not new:
        return card("That task is already open.", [[("All tasks", "tasks")]])
    return task_list(db, uid, selected=new)


def finish(db, i, stop=False):
    row, nxt = tasks.close_task(db, i, today(), stop)
    if not row:
        return card("Already closed or missing.")
    msg = f"Stopped #{i}." if stop else f"Done #{i} · {row[1]}"
    if nxt:
        number, other = nxt
        msg += f"\nNext turn · {tasks.owners()[other]} tomorrow at {row[4]} (#{number}). Send Stop {number} to end."
    return card(msg, [[("All tasks", "tasks")]])


def shopping(db, number=1):
    rows, nav = page(entries(db), number, "shopping")
    lines = ["Shopping list"] + [f"#{i} · {item}" for i, item, _ in rows]
    if not rows:
        lines.append("Your list is empty.")
    buttons = [[(f"✓ Bought #{i} · {item[:28]}", f"bought:{i}")] for i, item, _ in rows]
    return card(
        "\n".join(lines), buttons + nav + [[("Add items", "buy"), ("Grocery basket", "basket")]]
    )


def totals(db, number=1, details=False):
    day = today()
    data = db.execute(
        """SELECT id,title,cents,category,payer FROM expenses WHERE cancelled=0
                       AND day BETWEEN ? AND ? ORDER BY day DESC,id DESC""",
        (str(day.replace(day=1)), str(day)),
    ).fetchall()
    lines = [f"Expenses · {day:%Y-%m}", "Total · " + money(sum(r[2] for r in data))]
    buttons = []
    if details:
        rows, nav = page(data, number, "expenses")
        for i, title, cents, cat, payer in rows:
            lines.append(f"#{i} · {title} · {money(cents)} · {cat} · {payer}")
            buttons.append([(f"Change category #{i}", f"category:{i}")])
        buttons += nav + [[("Summary", "summary")]]
    else:
        for key in CATEGORIES:
            title = key
            n = sum(r[2] for r in data if r[3] == key)
            limit = LIMITS.get(key, 0) * 100
            if n or limit:
                note = " · near limit" if limit and n * 10 >= limit * 9 else ""
                if limit and n >= limit:
                    note = " · limit reached"
                lines.append(
                    title + " · " + money(n) + (" / " + money(limit) if limit else "") + note
                )
        buttons.append([("Expenses", "expenses")])
    return card("\n".join(lines), buttons + [[("Log expense", "expense")]])


def expense(db, msg, text):
    i = expenses.record(db, msg, text)
    if not i:
        return card(
            "Already recorded." if i == 0 else "Try Expense cafe 350 or Expense 07.06 taxi 200."
        )
    title, cents, cat = db.execute(
        "SELECT title,cents,category FROM expenses WHERE id=?", (i,)
    ).fetchone()
    return card(
        f"Recorded #{i} · {title}\n{money(cents)} · {cat}",
        [[("Change category", "category:" + str(i))], [("Summary", "summary")]],
    )


def calendar(db):
    rows = gifts.birthday_rows(db, today())
    lines = ["Birthdays"] + [f"#{i} · {name} · {d:%d %b}" for i, name, d in rows]
    lines.append("Add one with Birthday Alex 07.06 (day.month).")
    return card("\n".join(lines)[:3500])


def basket_card(db, uid, draft, action):
    day = today()
    if draft["week"] != str(basket.monday(day)):
        return card("Start a fresh basket.")
    guests = draft["guests"]
    if action.startswith("guest"):
        idx = int(action[5:])
        guests.remove(idx) if idx in guests else guests.append(idx)
    listed = {s.split(" · ")[0].casefold() for _, s, _ in entries(db)}
    skip = [key for key in basket.PACK if key in listed]
    order = basket.build(guests, listed, len(NAMES))
    packs = [
        f"{k} · {n} × {basket.PACK[k]} " + ("eggs" if k == "eggs" else "g")
        for k, n in order.items()
    ]
    if action == "save" and packs == draft.get("packs"):
        for pack in packs:
            change(db, "buy", pack)
        panel.discard(db, uid)
        return shopping(db)
    draft["packs"] = packs
    title = f"Grocery basket · {len(NAMES)} per lunch\nTap a day to add a guest.\n" + "\n".join(
        packs
    )
    if skip:
        title += "\nAlready listed · " + ", ".join(skip)
    if action == "save":
        title += "\nThe list changed. Check it before adding."
    opts = [(("✓ " if i in guests else "") + day, f"guest{i}") for i, day in enumerate(DAYS)]
    rows = [opts[:4], opts[4:]]
    if packs:
        rows.append([("Add to shopping list", "save")])
    return panel.step(db, uid, draft, "cart", title, rows)


def assignment(db, uid, i, number=1):
    row = next((r for r in tasks.opened(db) if r[0] == i), None)
    if not row:
        return card("That task is already closed or missing.")
    options = [
        (label, slot)
        for slot, label in tasks.owners().items()
        if slot != "all" or row[2] != tasks.ROTATE
    ]
    choices, nav = page(options, number, "more")
    rows = [choices[j : j + 2] for j in range(0, len(choices), 2)]
    if nav:
        rows.extend(nav)
    return panel.step(db, uid, {"number": i}, "assign", f"Who owns task #{i}?", rows)


def button(db, uid, code):
    if code == "home":
        return "🐈‍⬛ Elay · What can I help with?", markup(HOME)
    if code == "help":
        return card(HELP)
    nav = re.fullmatch(r"(tasks|mine|shopping|expenses|summary)(?::([0-9]+))?", code)
    if nav:
        view = nav[1]
        number = int(nav[2] or 1)
        if view == "shopping":
            return shopping(db, number)
        if view in ("expenses", "summary"):
            return totals(db, number, view == "expenses")
        return task_list(db, uid, view, number)
    if code == "birthdays":
        return calendar(db)
    if code == "meals":
        return card(
            "Weekly lunches\n" + "\n".join(f"{d} · {meal}" for d, meal in zip(DAYS, LUNCHES)),
            [[("Grocery basket", "basket")]],
        )
    if code == "basket":
        return basket_card(db, uid, {"guests": [], "week": str(basket.monday(today()))}, "start")
    if code in ("new", "buy", "expense"):
        hints = {
            "new": "Reply with the task and schedule, e.g. tomorrow 11:00 Water plants or me daily 09:00 Check mail.",
            "buy": "Reply with the items, e.g. milk, bread.",
            "expense": "Reply with the purchase and amount in RUB, e.g. cafe 350.",
        }
        return panel.step(db, uid, {}, "input-" + code, hints[code])
    m = re.fullmatch(r"(category|assign|bought|done):([0-9]+)", code)
    if m:
        i = int(m[2])
        if m[1] == "done":
            return finish(db, i)
        if m[1] == "bought":
            db.execute("UPDATE entries SET done=1 WHERE kind='buy' AND id=?", (i,))
            return shopping(db)
        if m[1] == "assign":
            return assignment(db, uid, i)
        old = db.execute(
            "SELECT category FROM expenses WHERE id=? AND cancelled=0", (i,)
        ).fetchone()
        if not old:
            return card("No active expense with this number.")
        choices = [(name, str(j)) for j, name in enumerate(CATEGORIES) if name != old[0]]
        return panel.step(
            db,
            uid,
            {"number": i, "previous": old[0]},
            "category",
            f"Change category #{i} · {old[0]}",
            [choices[j : j + 2] for j in range(0, len(choices), 2)],
        )
    if code.startswith("w:"):
        _, token, value = code.split(":", 2)
        draft = panel.load(db, uid)
        if not draft or draft["token"] != token:
            return "Open your own menu. This draft is expired or belongs to someone else."
        if value == "stop":
            panel.discard(db, uid)
            return card("Cancelled.")
        if draft["stage"] == "cart":
            return basket_card(db, uid, draft, value)
        if draft["stage"] == "assign" and value.startswith("more:"):
            return assignment(db, uid, draft["number"], int(value.split(":")[1]))
        if draft["stage"] not in ("assign", "category"):
            return card("Use Reply on the current prompt.")
        panel.discard(db, uid)
        i = draft["number"]
        if draft["stage"] == "assign" and value in tasks.owners():
            if not tasks.assign(db, i, value):
                return card("Task changed. Refresh your list.")
            return task_list(db, uid)
        if draft["stage"] == "category" and value in map(str, range(len(CATEGORIES))):
            dest = expenses.EDITABLE[int(value)]
            result = expenses.change_category(db, i, dest, draft["previous"])
            if result:
                return card(f"Expense #{i} · {dest}", [[("Summary", "summary")]])
            return card("Expense changed. Refresh your list.")
    return card("Open the menu to try again.")


def handle(db, msg, text):
    uid = msg["from"]["id"]
    text = " ".join(text.split())
    reply = msg.get("reply_to_message") or {}
    draft = panel.load(db, uid)
    if (
        reply
        and draft
        and draft["stage"].startswith("input-")
        and reply.get("from", {}).get("is_bot")
        and reply["from"].get("username", "").lower() == get(db, "botname")
        and reply.get("message_thread_id") == msg["message_thread_id"]
        and draft.get("prompt") == reply.get("message_id")
    ):
        prefix = {"input-new": "Task ", "input-buy": "Buy ", "input-expense": "Expense "}[
            draft["stage"]
        ]
        text = prefix + text
        panel.discard(db, uid)
    low = text.casefold()
    code = {
        "/menu": "home",
        "/start": "home",
        "menu": "home",
        "/help": "help",
        "help": "help",
        "tasks": "tasks",
        "my tasks": "mine",
        "shopping list": "shopping",
        "summary": "summary",
        "expenses": "expenses",
        "meals": "meals",
        "basket": "basket",
        "birthdays": "birthdays",
    }.get(low)
    if code:
        return button(db, uid, code)
    if low.startswith(("task ", "rotate ")) and "?" not in text:
        return new_task(db, uid, text, msg["date"])
    m = re.fullmatch(r"(done|stop|undo expense|assign) #?([0-9]{1,9})", low)
    if m:
        i = int(m[2])
        if m[1] == "assign":
            return button(db, uid, f"assign:{i}")
        if m[1] == "undo expense":
            changed = db.execute("UPDATE expenses SET cancelled=1 WHERE id=? AND cancelled=0", (i,))
            return card(
                "Expense removed." if changed.rowcount else "No active expense with this number."
            )
        return finish(db, i, m[1] == "stop")
    m = re.fullmatch(r"(buy|bought) ([^?]{1,400})", text, re.IGNORECASE)
    if m:
        if m[1].lower() == "buy":
            change(db, "buy", m[2])
        else:
            targets = {v.strip().casefold() for v in m[2].split(",")}
            for i, label, _ in entries(db):
                if label.casefold() in targets:
                    db.execute("UPDATE entries SET done=1 WHERE id=?", (i,))
        return shopping(db)
    if low.startswith("expense "):
        return expense(db, msg, text[8:])
    b = re.fullmatch(r"birthday ([^?]{1,60}) ([0-9]{1,2})\.([0-9]{1,2})", text, re.IGNORECASE)
    if b:
        if not gifts.add(db, b[1], int(b[2]), int(b[3]), today()):
            return card("Check the day.month and any previous date saved for this person.")
        return calendar(db)
    m = re.fullmatch(r"gift #?([0-9]{1,9}) bought", low)
    if m:
        if gifts.bought(db, int(m[1]), today()):
            return card("Gift marked as bought. The birthday stays on the calendar.")
        return card("No matching gift due this year.")
    return card("Try the examples under How to use.", [[("How to use", "help")]])
