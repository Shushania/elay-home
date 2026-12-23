"""Optional, shared first-foods cards. There is no built-in menu or start date."""

import re

from elay_home.chat import drafts
from elay_home.chat.cards import card, page, shopping
from elay_home.household import feeding
from elay_home.storage import enabled


def overview(plan, notice=""):
    lines = ["🥄 First foods"]
    if notice:
        lines.append(notice)
    rows = []
    prefix = f"feeding:{plan.version}:"
    if not plan.days:
        lines.append("Add your own days in order. Try Food day Pear, Oats.")
    elif not plan.day:
        lines.append(f"{len(plan.days)} days planned · Start when you choose.")
        rows.append([("Start plan", prefix + "start")])
    else:
        lines.append(f"Day {plan.day} of {len(plan.days)} · {plan.status}")
        lines.append(plan.labels(plan.current))
        actions = []
        if plan.status == "active":
            actions.extend([("Day done", prefix + "next"), ("Pause", prefix + "pause")])
        elif plan.status == "paused":
            actions.append(("Resume", prefix + "resume"))
        if plan.status == "complete":
            actions.append(("Reopen day", prefix + "back"))
        elif plan.day > 1:
            actions.append(("Previous day", prefix + "back"))
        rows.append(actions)
        for i, food in enumerate(plan.current):
            key = food.casefold()
            if key in plan.held:
                continue
            choices = []
            if key not in plan.tried:
                choices.append((f"Tried · {food}", prefix + f"tried:{i}"))
            choices.append((f"Hold · {food}", prefix + f"hold:{i}"))
            rows.append(choices)
        lines.append(
            "Only Tried adds to the log. Hold flags matching names and skips them in shopping."
        )
    if plan.days:
        rows.append([("7 days", "feeding:week"), ("Food log", "feeding:log")])
    rows.append([("Add day", "feeding:add")])
    return card("\n".join(lines), rows)


def add_day(db, text):
    try:
        plan = feeding.add_day(db, text)
    except ValueError as exc:
        return card(str(exc), [[("Add day", "feeding:add")]])
    return overview(plan, f"Added day {len(plan.days)} · {plan.labels(plan.days[-1])}")


def button(db, uid, code):
    if code == "feeding:add":
        return drafts.step(
            db, uid, {}, "input-food", "Reply with foods for one day, e.g. Pear, Oats."
        )
    plan = feeding.load(db)
    if code == "feeding:week":
        lines = [f"Day {i} · {plan.labels(foods)}" for i, foods in plan.week()]
        rows = []
        if "shopping" in enabled(db) and plan.shopping() and plan.status != "complete":
            rows.append([("Add week's foods to list", f"feeding:{plan.version}:shop")])
        rows.append([("‹ First foods", "feeding")])
        return card("\n".join(["🥄 Up to 7 planned days", *lines]), rows)
    log = re.fullmatch(r"feeding:log(?::([0-9]+))?", code)
    if log:
        items, nav = page(list(enumerate(plan.log())), int(log[1] or 1), "feeding:log")
        lines, rows = ["Food log" if items else "Food log · No marks yet."], []
        for i, (mark, food) in items:
            label = ("On hold" if mark == "hold" else "Tried") + " · " + food
            lines.append(label)
            rows.append([("Clear · " + label, f"feeding:{plan.version}:clear:{i}")])
        return card("\n".join(lines), rows + nav + [[("‹ First foods", "feeding")]])
    match = re.fullmatch(r"feeding:(\d+):([a-z]+)(?::(\d+))?", code)
    if match:
        version, action, index = match.groups()
        if int(version) != plan.version or not feeding.apply(
            db, plan, action, int(index) if index is not None else None
        ):
            return overview(plan, "This card has changed. Check the latest plan.")
        if action == "shop":
            return shopping(db)
    return overview(plan)
