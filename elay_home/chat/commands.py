"""Route validated text and button actions to the same household operations."""

import re
from datetime import date, datetime, timedelta

from elay_home.chat import drafts, feedback_ui, first_foods, prices
from elay_home.chat.cards import (
    CATEGORIES,
    DAYS,
    LUNCHES,
    assignment,
    basket_card,
    calendar,
    card,
    feature_picker,
    help_card,
    home,
    mention_owners,
    money,
    shopping,
    spending_review,
    task_list,
    totals,
)
from elay_home.household import basket, expenses, gifts, tasks
from elay_home.household.shopping import add_items, bought, bought_by_name, split_items
from elay_home.settings import DEFAULT_FEATURES, FEATURES, NAMES, ZONE
from elay_home.storage import can_configure, enabled, get, set_features, today

EXPENSE_COMMAND = re.compile(r"^expenses?(?:\s+|:\s*)", re.IGNORECASE)
ACTION_FEATURE = {
    action: section
    for section, actions in {
        "tasks": ("tasks", "mine", "new", "assign", "done"),
        "shopping": ("shopping", "buy", "bought", "pick"),
        "meals": ("meals", "basket", "cart"),
        "expenses": ("expenses", "summary", "expense", "category", "history"),
        "birthdays": ("birthdays",),
        "feeding": ("feeding",),
        "feedback": ("feedback",),
    }.items()
    for action in actions
}


def disabled():
    return card("This feature is off for this household. See /features.")


def edit_features(db, uid, draft, value):
    if not can_configure(db, uid):
        return feature_picker(db, uid)
    selected = set(draft["selected"])
    if value in FEATURES:
        selected.symmetric_difference_update({value})
    elif value == "defaults":
        selected = set(DEFAULT_FEATURES)
    elif value == "clear":
        selected.clear()
    elif value == "save":
        if not selected - {"digest"}:
            return feature_picker(
                db, uid, selected, "Choose at least one section besides the digest."
            )
        set_features(db, uid, list(selected))
        drafts.discard(db, uid)
        return home(db, uid, "✓ Household features saved.")
    return feature_picker(db, uid, selected)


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
    return task_list(db, uid, selected=new, announce=True)


def finish(db, i, stop=False):
    row, nxt = tasks.close_task(db, i, today(), stop)
    if not row:
        return card("Already closed or missing.")
    msg = f"Stopped #{i}." if stop else f"Done #{i} · {row[1]}"
    positions = []
    if nxt:
        number, other = nxt
        msg += "\nNext turn · "
        positions.append((other, len(msg)))
        msg += (
            f"{tasks.owners()[other]} tomorrow at {row[4]} (#{number}). Send Stop {number} to end."
        )
    response = card(msg, [[("All tasks", "tasks")]])
    return mention_owners(db, response, positions) if positions else response


def expense(db, msg, text):
    payer = NAMES[get(db, "family").split().index(str(msg["from"]["id"]))]
    reference = f"{msg['chat']['id']}:{msg['message_id']}"
    try:
        rows = expenses.record_batch(
            db, text, sent_at=msg["date"], reference=reference, payer=payer
        )
    except expenses.InvalidExpense as error:
        return card(f"Nothing saved. {error}", [[("Log expense", "expense")]])
    if not rows:
        return card("Already recorded.")
    lines, choices = [], []
    for i, title, cents, cat in rows:
        lines.append(f"Recorded #{i} · {title}\n{money(cents)} · {cat}")
        label = "Change category" if len(rows) == 1 else f"Change category #{i}"
        choices.append((label, f"category:{i}"))
    if len(rows) > 1:
        lines.append(f"Total · {money(sum(row[2] for row in rows))}")
    for category, spent, limit in expenses.limit_alerts(db, today(), {r[3] for r in rows}):
        status = "limit reached" if spent >= limit else "near limit"
        lines.append(f"{category} · {status} · {money(spent)} / {money(limit)}")
    buttons = [choices[i : i + 2] for i in range(0, len(choices), 2)]
    return card("\n".join(lines), buttons + [[("Summary", "summary")]])


def button(db, uid, code):
    action = code.partition(":")[0]
    if action in ACTION_FEATURE and ACTION_FEATURE[action] not in enabled(db):
        return disabled()
    if code == "home":
        return home(db, uid)
    if code == "help":
        return help_card(db)
    if code == "features":
        return feature_picker(db, uid)
    if action == "feeding":
        return first_foods.button(db, uid, code)
    if action == "feedback":
        return feedback_ui.button(db, uid, code)
    if action == "history":
        return spending_review(db, code)
    if action == "pick":
        return shopping(db, uid=uid, code=code)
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
            "buy": "Reply with one item per line or a short list, e.g. milk, bread.",
            "expense": "Reply with up to 10 expenses in RUB. Use one per line or send 250 cafe 600 taxi.",
        }
        return drafts.step(db, uid, {}, "input-" + code, hints[code])
    m = re.fullmatch(r"(category|assign|bought|done):([0-9]+)", code)
    if m:
        i = int(m[2])
        if m[1] == "done":
            return finish(db, i)
        if m[1] == "bought":
            bought(db, i)
            return shopping(db)
        if m[1] == "assign":
            return assignment(db, uid, i)
        old = expenses.details(db, i)
        if not old:
            return card("No active expense with this number.")
        choices = [(name, str(j)) for j, name in enumerate(CATEGORIES) if name != old[2]]
        return drafts.step(
            db,
            uid,
            {"number": i, "previous": old[2]},
            "category",
            f"Change category #{i} · {old[2]}",
            [choices[j : j + 2] for j in range(0, len(choices), 2)],
        )
    if code.startswith("w:"):
        _, token, value = code.split(":", 2)
        draft = drafts.load(db, uid)
        if not draft or draft["token"] != token:
            return "Open your own menu. This draft is expired or belongs to someone else."
        if value == "stop":
            drafts.discard(db, uid)
            return card("Cancelled.")
        stage = draft["stage"]
        if stage == "features":
            return edit_features(db, uid, draft, value)
        if stage == "buy" and value in ("save", "edit"):
            if "shopping" not in enabled(db):
                return disabled()
            drafts.discard(db, uid)
            if value == "edit":
                return button(db, uid, "buy")
            add_items(db, draft["items"])
            return shopping(db)
        if stage in ACTION_FEATURE and ACTION_FEATURE[stage] not in enabled(db):
            return disabled()
        if draft["stage"] == "cart":
            return basket_card(db, uid, draft, value)
        if draft["stage"] == "assign" and value.startswith("more:"):
            return assignment(db, uid, draft["number"], int(value.split(":")[1]))
        if draft["stage"] not in ("assign", "category"):
            return card("Use Reply on the current prompt.")
        drafts.discard(db, uid)
        i = draft["number"]
        if draft["stage"] == "assign" and value in tasks.owners():
            previous = next((r[7] for r in tasks.opened(db) if r[0] == i), None)
            if previous is None or not tasks.assign(db, i, value):
                return card("Task changed. Refresh your list.")
            current = [r for r in tasks.opened(db) if r[0] == i]
            return task_list(db, uid, selected=current, announce=previous != value)
        if draft["stage"] == "category" and value in map(str, range(len(CATEGORIES))):
            dest = expenses.EDITABLE[int(value)]
            result = expenses.change_category(db, i, dest, draft["previous"])
            if result:
                return card(f"Expense #{i} · {dest}", [[("Summary", "summary")]])
            return card("Expense changed. Refresh your list.")
    return card("Open the menu to try again.")


def handle(db, msg):
    """Route a pre-authorized message. No network calls."""
    text = msg["text"].strip()
    if not text or len(text) > 2500:
        return "Send 1 to 2500 characters.", {}
    if text.startswith("/"):
        head, *args = text.split(maxsplit=1)
        rest = args[0] if args else ""
        cmd, _, tag = head.lower().partition("@")
        if tag and tag != get(db, "botname"):
            return None
        if cmd == "/price":
            if "shopping" not in enabled(db):
                return disabled()
            return card(prices.ask(rest.strip()))
        if cmd in ("/idea", "/ideas"):
            text = "Idea " + rest.strip() if rest.strip() else "Ideas"
        else:
            text = rest.strip() if cmd == "/do" else cmd

    uid = msg["from"]["id"]
    via_add_items = False
    reply = msg.get("reply_to_message") or {}
    draft = drafts.load(db, uid)
    if (
        reply
        and draft
        and draft["stage"].startswith("input-")
        and reply.get("from", {}).get("is_bot")
        and reply["from"].get("username", "").lower() == get(db, "botname")
        and reply.get("message_thread_id") == msg["message_thread_id"]
        and draft.get("prompt") == reply.get("message_id")
    ):
        if draft["stage"] == "input-feedback":
            if "feedback" not in enabled(db):
                return disabled()
            return feedback_ui.save(db, uid, draft, text, reply=True)
        prefix = {
            "input-new": "Task ",
            "input-buy": "Buy ",
            "input-expense": "Expense ",
            "input-food": "Food day ",
        }[draft["stage"]]
        via_add_items = draft["stage"] == "input-buy"
        if via_add_items:
            text = "Buy " + re.sub(r"^buy[:\s]+", "", text, flags=re.IGNORECASE)
        elif draft["stage"] != "input-expense" or not EXPENSE_COMMAND.match(text):
            text = prefix + text
        drafts.discard(db, uid)
    if text.lower() in ("ideas", "issues", "feedback", "ideas archive"):
        return button(
            db, uid, "feedback:archive:1" if text.lower() == "ideas archive" else "feedback"
        )
    note = re.fullmatch(r"(idea|issue)(?:[:\s]+(.*))?", text, re.IGNORECASE | re.DOTALL)
    if note:
        if "feedback" not in enabled(db):
            return disabled()
        category = note[1].lower()
        if not note[2]:
            return button(db, uid, "feedback:" + category)
        return feedback_ui.save(db, uid, {"kind": "feedback", "category": category}, note[2])
    purchase = re.fullmatch(r"(buy|bought)[:\s]+([^?]+)", text, re.IGNORECASE)
    if purchase:
        if "shopping" not in enabled(db):
            return disabled()
        body = purchase[2].strip()
        if len(body) > 400:
            return card("Send up to 400 characters at a time. Nothing changed.")
        if purchase[1].lower() == "bought":
            bought_by_name(db, body)
        else:
            labels = split_items(body)
            if not labels:
                return card("Send at least one item.")
            if via_add_items or len(labels) > 4 or len(body) > 80:
                return drafts.step(
                    db,
                    uid,
                    {"items": body},
                    "buy",
                    "Check your items before saving\n" + "\n".join(f"• {s}" for s in labels),
                    [[("Save items", "save"), ("Edit list", "edit")]],
                )
            add_items(db, body)
        return shopping(db)
    # Keep line breaks until expenses have been routed, including replies to Log expense.
    batch = EXPENSE_COMMAND.match(text)
    if batch:
        if "expenses" not in enabled(db):
            return disabled()
        return expense(db, msg, text[batch.end() :])
    text = " ".join(text.split())
    low = text.casefold()
    code = {
        "/menu": "home",
        "/start": "home",
        "menu": "home",
        "/help": "help",
        "help": "help",
        "/features": "features",
        "features": "features",
        "first foods": "feeding",
        "tasks": "tasks",
        "my tasks": "mine",
        "shopping list": "shopping",
        "summary": "summary",
        "spending review": "history",
        "where to save": "history",
        "last month": "history:last:0",
        "my spending": "history:now:" + tasks.who(db, uid),
        "expenses": "expenses",
        "meals": "meals",
        "basket": "basket",
        "birthdays": "birthdays",
    }.get(low)
    if code:
        return button(db, uid, code)
    active = enabled(db)
    if low.startswith("food day "):
        if "feeding" not in active:
            return disabled()
        return first_foods.add_day(db, text[9:])
    if low.startswith(("task ", "rotate ")) and "?" not in text:
        if "tasks" not in active:
            return disabled()
        return new_task(db, uid, text, msg["date"])
    m = re.fullmatch(r"(done|stop|undo expense|assign) #?([0-9]{1,9})", low)
    if m:
        if ("expenses" if m[1] == "undo expense" else "tasks") not in active:
            return disabled()
        i = int(m[2])
        if m[1] == "assign":
            return button(db, uid, f"assign:{i}")
        if m[1] == "undo expense":
            changed = expenses.cancel(db, i)
            return card("Expense removed." if changed else "No active expense with this number.")
        return finish(db, i, m[1] == "stop")
    b = re.fullmatch(r"birthday ([^?]{1,60}) ([0-9]{1,2})\.([0-9]{1,2})", text, re.IGNORECASE)
    if b:
        if "birthdays" not in active:
            return disabled()
        if not gifts.add(db, b[1], int(b[2]), int(b[3]), today()):
            return card("Check the day.month and any previous date saved for this person.")
        return calendar(db)
    m = re.fullmatch(r"gift #?([0-9]{1,9}) bought", low)
    if m:
        if "birthdays" not in active:
            return disabled()
        if gifts.bought(db, int(m[1]), today()):
            return card("Gift marked as bought. The birthday stays on the calendar.")
        return card("No matching gift due this year.")
    return card("Try the examples under How to use.", [[("How to use", "help")]])
