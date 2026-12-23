"""Build the English cards and keyboards shared by both interfaces."""

from datetime import date

from elay_home.chat import drafts
from elay_home.chat.drafts import markup
from elay_home.household import basket, expenses, feeding, gifts, tasks
from elay_home.household.shopping import add_items, entries
from elay_home.settings import FEATURES, LIMITS, NAMES
from elay_home.storage import can_configure, enabled, today

CATEGORIES = expenses.EDITABLE
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
TASK_MODES = {0: "Once", 1: "Daily", tasks.ROTATE: "Taking turns"}
LUNCHES = tuple(name for name, items in basket.LUNCHES)

MENU = ("‹ Menu", "home")
HOME = {
    "tasks": [("＋ New task", "new"), ("My tasks", "mine"), ("All tasks", "tasks")],
    "shopping": [("Shopping list", "shopping"), ("Add items", "buy")],
    "meals": [("Weekly meals", "meals"), ("Grocery basket", "basket")],
    "expenses": [("Expenses", "expenses"), ("Log expense", "expense")],
    "birthdays": [("Birthdays", "birthdays")],
    "feeding": [("🥄 First foods", "feeding")],
}
HELP = {
    "tasks": "Task tomorrow 11:00 Collect parcel\nTask me daily 09:00 Water plants\n"
    "Rotate 18:00 Do dishes\nTasks · My tasks · Done 1 · Stop 1\nDates use YYYY-MM-DD.",
    "shopping": "Buy bread, apples\nBought bread · Shopping list",
    "meals": "Meals · Basket",
    "expenses": "Expense cafe 350\nExpenses 250 cafe 600 taxi\nSummary · Expenses · Undo expense 1\nUp to 10 items in RUB.",
    "birthdays": "Birthday Alex 07.06 (day.month)\nBirthdays · Gift 1 bought",
    "feeding": "First foods · Food day Pear, Oats\nAdd your own days, then tap Start plan.",
}


def home(db, uid, notice=""):
    selected = enabled(db)
    rows = [buttons for key, buttons in HOME.items() if key in selected]
    controls = [("How to use", "help")]
    if can_configure(db, uid):
        controls.append(("⚙ Features", "features"))
    return notice or "🐈‍⬛ Elay · What can I help with?", markup(rows + [controls])


def help_card(db):
    selected = enabled(db)
    sections = [v for k, v in HELP.items() if k in selected]
    return card(
        "\n\n".join(
            ["Elay · Try one message at a time", *sections, "/features · Household settings"]
        )
    )


def feature_picker(db, uid, selection=None, notice=""):
    selected = enabled(db) if selection is None else selection
    names = ", ".join(label for key, label in FEATURES.items() if key in selected)
    if not can_configure(db, uid):
        return card(f"Enabled · {names}\n{NAMES[0]} manages features for this household.")
    rows = [[(("✓ " if k in selected else "○ ") + label, k)] for k, label in FEATURES.items()]
    rows.append([("Clear", "clear"), ("Defaults", "defaults"), ("Save", "save")])
    prompt = "⚙ Household features\nTap to switch, then Save for everyone.\n"
    prompt += "Switching off keeps records. Saving changes closes pending forms."
    if "digest" in selected and not set(selected).intersection({"tasks", "shopping", "feeding"}):
        prompt += "\nNo active sections contribute to the digest."
    if notice:
        prompt += "\n" + notice
    return drafts.step(db, uid, {"selected": sorted(selected)}, "features", prompt, rows)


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


def _date_label(value, day):
    target = date.fromisoformat(value)
    year = f" {target.year}" if day.year != target.year else ""
    return f"{target.day} {MONTHS[target.month - 1]}{year}"


def _deadline(row):
    return row[6] if row[2] else row[3]


def _past_due(row, day):
    deadline = _deadline(row)
    return bool(deadline and deadline < str(day))


def _section(row, day, agenda, common_time):
    if _past_due(row, day):
        return "⚠️ Past due · reminders ended"
    if agenda:
        return "" if common_time else "🕒 " + row[4]
    if row[2] == tasks.ROTATE:
        return "🔄 Taking turns"
    if not row[2]:
        return "📅 One-time tasks"
    return "⏳ Daily with a deadline" if row[6] else "🔁 Daily until done"


def _task_details(row, day, agenda, common_time):
    i, _, daily, start, clock, _, end, owner = row
    details = [f"#{i}", tasks.owners()[owner]]
    if agenda:
        details.append(TASK_MODES[daily])
    if not daily and (not agenda or start != str(day)):
        details.append(_date_label(start, day))
    if daily and start > str(day) and start != end:
        details.append("from " + _date_label(start, day))
    if end:
        details.append("last day" if end == str(day) else "through " + _date_label(end, day))
    if not common_time and not agenda and not _past_due(row, day):
        details.append(clock)
    return "   " + " · ".join(details)


def _bold_headings(lines, headings):
    # Telegram counts UTF-16 code units. Labels are literal text, never markup.
    entities = []
    offset = 0
    for index, line in enumerate(lines):
        width = len(line.encode("utf-16-le")) // 2
        if index in headings:
            entities.append({"type": "bold", "offset": offset, "length": width})
        offset += width + 1
    return entities


def task_list(db, uid, view="tasks", number=1, selected=None, *, day=None):
    day = day or today()
    agenda = view in ("today", "remind")
    rows = tasks.opened(db) if selected is None else selected
    if view == "mine":
        owner = tasks.who(db, uid)
        rows = [r for r in rows if r[7] == owner]

    def order(row):
        deadline = _deadline(row) or "9999-12-31"
        if agenda:
            return _past_due(row, day), row[4], deadline, row[0]
        return deadline, row[4], row[0]

    total = len(rows)
    rows, nav = page(sorted(rows, key=order), number, view)
    title = {
        "tasks": "Tasks",
        "mine": "My tasks",
        "today": "Good morning!\nToday",
        "remind": "Reminder",
    }[view]
    lines = [f"{title} · {total}"]
    headings = {0}
    actions = [("＋ New task", "new"), ("My tasks", "mine"), ("All tasks", "tasks")]

    def buttons_for(i):
        return [(f"✓ Done #{i}", f"done:{i}"), (f"Assign #{i}", f"assign:{i}")]

    # Keep a single open task compact, including the receipt after creation.
    if total == 1 and not agenda and not _past_due(rows[0], day):
        i, label, daily, start, clock, _, end, owner = rows[0]
        mode = TASK_MODES[daily] if daily else _date_label(start, day)
        if end:
            mode += " through " + _date_label(end, day)
        text = f"{title}\n#{i} · {tasks.owners()[owner]} · {mode} at {clock}\n{label}"
        return card(text, [buttons_for(i), actions])

    times = {r[4] for r in rows if not _past_due(r, day)}
    common_time = len(times) == 1
    if common_time:
        lines.append("🔔 Reminders at " + times.pop())
    groups = {}
    for row in rows:
        section = _section(row, day, agenda, common_time)
        groups.setdefault(section, []).append(row)
    buttons = []
    for section, items in groups.items():
        lines.append("")
        if section:
            headings.add(len(lines))
            lines.append(section)
        for row in items:
            i, label = row[:2]
            lines.extend(["• " + label, _task_details(row, day, agenda, common_time)])
            buttons.append(buttons_for(i))
    if not rows:
        lines.append("Nothing pending.")
    if agenda and nav:
        lines.append("\nSee All tasks for more.")
        nav = []
    text, options = card("\n".join(lines), buttons + nav + [actions])
    options["entities"] = _bold_headings(lines, headings)
    return text, options


def digest(db):
    selected = enabled(db)
    if "digest" not in selected:
        return None
    day = today()
    d = str(day)
    lines, buttons = [], []
    if "shopping" in selected:
        lines.append(f"Shopping list · {len(entries(db))} items")
        buttons.append([("Shopping list", "shopping")])
    if "feeding" in selected and (menu := feeding.digest(db)):
        lines.append(menu)
        buttons.append([("🥄 First foods", "feeding")])
    if "tasks" in selected:
        rows = [r for r in tasks.opened(db) if r[3] <= d and (not r[6] or r[6] >= d)]
        text, keys = task_list(db, None, "today", selected=rows, day=day)
        keys["reply_markup"]["inline_keyboard"][-1:-1] = markup(buttons)["reply_markup"][
            "inline_keyboard"
        ]
        return "\n\n".join([text, *lines]), keys
    if lines:
        return card("\n\n".join(["Good morning!", *lines]), buttons)
    return None


def shopping(db, number=1):
    rows, nav = page(entries(db), number, "shopping")
    lines = ["Shopping list"] + [f"#{i} · {item}" for i, item, _ in rows]
    if not rows:
        lines.append("Your list is empty.")
    buttons = [[(f"✓ Bought #{i} · {item[:28]}", f"bought:{i}")] for i, item, _ in rows]
    actions = [("Add items", "buy")]
    if "meals" in enabled(db):
        actions.append(("Grocery basket", "basket"))
    return card("\n".join(lines), buttons + nav + [actions])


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
    with_list = "shopping" in enabled(db)
    listed = {s.split(" · ")[0].casefold() for _, s, _ in entries(db)} if with_list else set()
    skip = [key for key in basket.PACK if key in listed]
    order = basket.build(guests, listed, len(NAMES))
    packs = [
        f"{k} · {n} × {basket.PACK[k]} " + ("eggs" if k == "eggs" else "g")
        for k, n in order.items()
    ]
    if with_list and action == "save" and packs == draft.get("packs"):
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
    if packs and with_list:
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
