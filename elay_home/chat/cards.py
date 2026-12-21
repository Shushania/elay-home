"""Build the English cards and keyboards shared by both interfaces."""

from elay_home.chat import drafts
from elay_home.chat.drafts import markup
from elay_home.household import basket, expenses, gifts, tasks
from elay_home.household.shopping import add_items, entries
from elay_home.settings import LIMITS, NAMES
from elay_home.storage import today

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
    data = expenses.current_month(db, day)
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
            add_items(db, pack)
        drafts.discard(db, uid)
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
    return drafts.step(db, uid, draft, "cart", title, rows)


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
    return drafts.step(db, uid, {"number": i}, "assign", f"Who owns task #{i}?", rows)
