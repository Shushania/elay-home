"""Shared feedback cards for an opted-in household."""

import re

from elay_home.chat.cards import card
from elay_home.chat.drafts import discard, step
from elay_home.household import feedback
from elay_home.household.tasks import owners, who
from elay_home.storage import today

LABELS = {"idea": "💡 Idea", "issue": "💬 Issue", "note": "📝 Note"}
STATUS = {"new": "New", "working": "In progress", "closed": "Resolved"}
OPEN = ("📥 Open", "feedback")
ARCHIVE = ("📁 Archive", "feedback:archive:1")
STALE = "This item has changed. Open the latest card."


def inbox(db, closed=False, page=1):
    items = feedback.items(db, closed)
    pages = max(1, (len(items) + 5) // 6)
    page = max(1, min(pages, page))
    title = "📁 Archive" if closed else "💡 Ideas & issues"
    lines = [f"{title} · {len(items)}"]
    rows = []
    if not closed:
        rows.append([("＋ Idea", "feedback:idea"), ("＋ Issue", "feedback:issue")])
    if not items:
        lines.append("Nothing here yet.")
    for item in items[6 * (page - 1) : 6 * page]:
        short = item.title if len(item.title) <= 90 else item.title[:89] + "…"
        lines.append(f"{LABELS[item.category]} #{item.number} · {STATUS[item.status]}\n{short}")
        rows.append([(f"#{item.number} · {short[:35]}", f"feedback:view:{item.number}")])
    section = "archive" if closed else "open"
    nav = [
        (label, f"feedback:{section}:{n}")
        for label, n in (("‹ Back", page - 1), ("Next ›", page + 1))
        if 1 <= n <= pages
    ]
    if nav:
        rows.append(nav)
    rows.append([OPEN if closed else ARCHIVE])
    return card("\n\n".join(lines), rows)


def detail(item, notice=""):
    if not item:
        return card(STALE, [[OPEN, ARCHIVE]])
    prefix = f"feedback:{item.number}:{item.revision}:"
    meta = " · ".join(filter(None, (STATUS[item.status], item.author, item.created)))
    text = f"{LABELS[item.category]} #{item.number}\n{meta}\n\n{item.title}"
    if item.decision:
        text += "\n\nOutcome" + " · " + item.decision
    if item.done:
        rows = [[("↩ Reopen", prefix + "reopen")]]
    else:
        actions = [] if item.working else [("Start", prefix + "work")]
        actions.append(("✓ Resolve", prefix + "close"))
        rows = [actions, [("Resolve with a note", prefix + "decision")]]
    return card((notice + "\n" if notice else "") + text, rows + [[OPEN, ARCHIVE]])


def prompt(db, uid, context, error=""):
    label = "What was decided?" if "number" in context else LABELS[context["category"]]
    return step(
        db,
        uid,
        context,
        "input-feedback",
        error + label + "\nUse Reply to send up to 400 characters. Your household can read this.",
    )


def save(db, uid, context, text, *, reply=False):
    title = " ".join(text.split())
    if not 1 <= len(title) <= 400:
        return prompt(db, uid, context, "Enter 1 to 400 characters.\n")
    if reply:
        discard(db, uid)
    if "number" in context:
        item = feedback.update(db, context["number"], context["revision"], "close", title)
        return detail(item) if item else detail(feedback.find(db, context["number"]), STALE)
    author = owners()[who(db, uid)]
    item, added = feedback.add(db, context["category"], author, title, today())
    return detail(item, "✓ Saved" if added else "Already on the list")


def button(db, uid, code):
    if code == "feedback":
        return inbox(db)
    if code in ("feedback:idea", "feedback:issue"):
        return prompt(db, uid, {"kind": "feedback", "category": code.split(":")[1]})
    nav = re.fullmatch(r"feedback:(open|archive|view):(\d{1,15})", code)
    if nav:
        if nav[1] == "view":
            return detail(feedback.find(db, int(nav[2])))
        return inbox(db, nav[1] == "archive", int(nav[2]))
    change = re.fullmatch(r"feedback:(\d{1,15}):(\d{1,12}):(work|close|reopen|decision)", code)
    if not change:
        return inbox(db)
    number, revision, action = int(change[1]), int(change[2]), change[3]
    item = feedback.find(db, number)
    if not item or item.revision != revision:
        return detail(item, STALE)
    if action == "decision" and not item.done:
        return prompt(db, uid, {"kind": "feedback", "number": number, "revision": revision})
    updated = feedback.update(db, number, revision, action)
    return detail(updated) if updated else detail(feedback.find(db, number), STALE)
