"""Build the English cards and keyboards shared by both interfaces."""

from datetime import date

from elay_home.chat import drafts
from elay_home.chat.drafts import markup
from elay_home.household import (
    basket,
    expenses,
    feeding,
    gifts,
    shopping_batch,
    spending_history,
    tasks,
)
from elay_home.household.shopping import add_items, entries
from elay_home.settings import FEATURES, LIMITS, NAMES
from elay_home.storage import can_configure, enabled, get, today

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
    "feedback": [("💡 Ideas & issues", "feedback")],
}
HELP = {
    "tasks": "Task tomorrow 11:00 Collect parcel\nTask me daily 09:00 Water plants\n"
    "Rotate 18:00 Do dishes\nTasks · My tasks · Done 1 · Stop 1\nDates use YYYY-MM-DD.",
    "shopping": "Buy bread, apples\nBought bread · Shopping list",
    "meals": "Meals · Basket",
    "expenses": "Expense cafe 350\nExpenses 250 cafe 600 taxi\nSummary · Expenses · Undo expense 1\nSpending review · My spending · Last month\nUp to 10 items in RUB.",
    "birthdays": "Birthday Alex 07.06 (day.month)\nBirthdays · Gift 1 bought",
    "feeding": "First foods · Food day Pear, Oats\nAdd your own days, then tap Start plan.",
    "feedback": "Ideas · Idea Add prices · Issue Small buttons · Ideas archive",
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


def mention_owners(db, response, positions):
    """Link the first generated name per assignee, never a name in a task title."""
    text, options = response
    members = dict(enumerate(get(db, "family").split(), 1))
    seen = set()
    for owner, start in positions:
        if owner == "all" or owner in seen:
            continue
        member = members.get(int(owner))
        if not member or not member.isdecimal():
            continue
        seen.add(owner)
        name = tasks.owners()[owner]
        options.setdefault("entities", []).append(
            {
                "type": "text_link",
                "url": "tg://user?id=" + member,
                "offset": len(text[:start].encode("utf-16-le")) // 2,
                "length": len(name.encode("utf-16-le")) // 2,
            }
        )
    if seen:
        options["entities"].sort(key=lambda e: e["offset"])
    return response


def task_list(db, uid, view="tasks", number=1, selected=None, *, day=None, announce=False):
    announce = announce or (selected is None and view in ("tasks", "mine"))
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
        prefix = f"{title}\n#{i} · "
        text = f"{prefix}{tasks.owners()[owner]} · {mode} at {clock}\n{label}"
        response = card(text, [buttons_for(i), actions])
        return mention_owners(db, response, [(owner, len(prefix))]) if announce else response

    times = {r[4] for r in rows if not _past_due(r, day)}
    common_time = len(times) == 1
    if common_time:
        lines.append("🔔 Reminders at " + times.pop())
    groups = {}
    for row in rows:
        section = _section(row, day, agenda, common_time)
        groups.setdefault(section, []).append(row)
    buttons = []
    positions = []
    for section, items in groups.items():
        lines.append("")
        if section:
            headings.add(len(lines))
            lines.append(section)
        for row in items:
            i, label = row[:2]
            lines.append("• " + label)
            if view == "remind" or announce:
                start = sum(len(line) + 1 for line in lines) + len(f"   #{i} · ")
                positions.append((row[7], start))
            lines.append(_task_details(row, day, agenda, common_time))
            buttons.append(buttons_for(i))
    if not rows:
        lines.append("Nothing pending.")
    if agenda and nav:
        lines.append("\nSee All tasks for more.")
        nav = []
    text, options = card("\n".join(lines), buttons + nav + [actions])
    options["entities"] = _bold_headings(lines, headings)
    if positions:
        return mention_owners(db, (text, options), positions)
    return text, options


def digest(db):
    selected = enabled(db)
    if "digest" not in selected:
        return None
    day = today()
    d = str(day)
    lines, buttons = [], []
    if "shopping" in selected and (items := entries(db)):
        lines.append(f"Shopping list · {len(items)} {'item' if len(items) == 1 else 'items'}")
        buttons.append([("Shopping list", "shopping")])
    if "feeding" in selected and (menu := feeding.digest(db)):
        lines.append(menu)
        buttons.append([("🥄 First foods", "feeding")])
    rows = []
    if "tasks" in selected:
        rows = [r for r in tasks.opened(db) if r[3] <= d and (not r[6] or r[6] >= d)]
    if rows:
        text, keys = task_list(db, None, "today", selected=rows, day=day)
        keys["reply_markup"]["inline_keyboard"][-1:-1] = markup(buttons)["reply_markup"][
            "inline_keyboard"
        ]
        return "\n\n".join([text, *lines]), keys
    if lines:
        return card("\n\n".join(["Good morning!", *lines]), buttons)
    return None


def shopping(db, number=1, *, uid=None, code=None):
    view = shopping_batch.apply(db, uid, code) if code else shopping_batch.start(db, number)
    if isinstance(view, str):
        return (
            "Another member is editing this selection. Open your own shopping list."
            if view == "busy"
            else "This button expired. Open your shopping list again."
        )
    actions = [("Add items", "buy")]
    if "meals" in enabled(db):
        actions.append(("Grocery basket", "basket"))
    total = len(view.items)
    if view.bought:
        lines = [f"✓ Bought · {view.bought}"]
        if total:
            lines.append(f"Still needed · {total}")
            lines.extend("• " + s[:150] for _, s, _ in view.items[:8])
            if total > 8:
                lines.append(f"{total - 8} more")
        else:
            lines.append("Your list is empty.")
        return card(
            "\n".join(lines),
            [[("↩ Undo purchase", f"pick:{view.key}:1:undo")], [("Shopping list", "shopping")]],
        )
    if not total:
        return card("Shopping list\nYour list is empty.", [actions])
    pages = (total + 7) // 8
    current = max(1, min(pages, view.page))
    prefix = f"pick:{view.key}:{current}:"
    subset, nav = page(view.items, current, f"pick:{view.key}")
    nav = [[(name, action + ":page") for name, action in row] for row in nav]
    chosen = sum(row[2] for row in view.items)
    lines = [f"Shopping list · {total}" + (f" · page {current}/{pages}" if pages > 1 else "")]
    if view.restored:
        lines.append(
            f"↩ Restored · {view.restored}" if view.restored > 0 else "Already on your list."
        )
    lines.append(" · ".join(label[:145] for _, label, _ in subset))
    lines.append(f"\nSelected {chosen} of {total}" + (" across all pages." if pages > 1 else "."))
    lines.append("Uncheck anything you didn't buy." if chosen else "Select what you bought.")
    buttons = []
    for i, label, checked in subset:
        name = label if len(label) <= 34 else label[:33] + "…"
        buttons.append([(("✅ " if checked else "⬜ ") + name, prefix + f"i{i}")])
    buttons.extend(nav)
    if chosen:
        label = "Bought all" if chosen == total else "Bought"
        buttons.append([(f"{label} · {chosen}", prefix + "save")])
    toggles = [("Select all", prefix + "all")] if chosen < total else []
    if chosen:
        toggles.append(("Clear selection", prefix + "none"))
    return card("\n".join(lines), buttons + [toggles, actions])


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
        buttons.append([("Expenses", "expenses"), ("Spending review", "history")])
    return card("\n".join(lines), buttons + [[("Log expense", "expense")]])


TIPS = {
    "Dining": "Try replacing one order with a meal from the weekly plan.",
    "Groceries": "Check the pantry for duplicates before ordering.",
    "Leisure": "Try one free outing before booking another paid event.",
    "Gifts": "Set a shared amount for upcoming gifts before shopping.",
}


def spending_review(db, code):
    parts = code.split(":")[1:] or ["now", "0"]
    if (
        len(parts) not in (2, 3)
        or parts[0] not in ("now", "last")
        or not all(p.isdecimal() and len(p) <= 8 for p in parts[1:])
    ):
        return card("Refresh the summary.")
    period, slot = parts[:2]
    index = int(slot)
    if index > len(NAMES):
        return card("Refresh the summary.")
    payer = NAMES[index - 1] if index else None
    day = spending_history.previous(today()) if period == "last" else today()
    result = spending_history.review(db, day, TIPS, payer)
    lines = [
        f"Spending review · {payer or 'Household'} · {day:%Y-%m-%d}",
        "Total · " + money(sum(result.totals.values())),
    ]
    lines.extend(f"{cat} · {money(amount)}" for cat, amount in result.totals.most_common())
    if not result.count:
        lines.append("No entries in this period.")
    elif result.changes:
        for item in result.changes[:3]:
            lines.append(
                f"\n{item.category} · up {money(item.difference)} from a median of "
                f"{money(item.baseline)} over {item.months} months.\n{TIPS[item.category]}"
            )
    elif not result.comparable:
        lines.append(
            "A comparison needs records in the same category in at least two prior months."
        )
    else:
        lines.append("No recurring increase meets the review thresholds.")
    lines.append(
        "\nBased on entries for matching days in the previous three months. "
        "Missing months are skipped. A difference is not a savings forecast."
    )
    prefix = f"history:{period}"
    people, nav = page(
        list(enumerate(NAMES, 1)), int(parts[2]) if len(parts) == 3 else 1, f"{prefix}:{slot}"
    )
    choices = [(name, f"{prefix}:{i}") for i, name in people]
    buttons = [
        [
            ("Household", f"{prefix}:0"),
            ("This month", "history:now:" + slot),
            ("Last month", "history:last:" + slot),
        ]
    ]
    buttons.extend(choices[i : i + 2] for i in range(0, len(choices), 2))
    return card("\n".join(lines), buttons + nav + [[("Summary", "summary")]])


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
