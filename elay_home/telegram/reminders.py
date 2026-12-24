"""Send reminders only to a verified household. Record delivery after a successful send."""

from datetime import datetime

from elay_home.chat import cards
from elay_home.household import gifts, tasks
from elay_home.settings import ZONE
from elay_home.storage import enabled, get, put
from elay_home.telegram.access import members_ok


def notify_tasks(db, api, group, thread, allowed, now):
    if "tasks" not in enabled(db):
        return
    rows = tasks.due(db, now)
    if not rows or not thread or not members_ok(api, group, allowed):
        return
    body, keys = cards.task_list(db, None, "remind", selected=rows, day=now.date())
    api(
        "sendMessage",
        chat_id=group,
        message_thread_id=thread,
        text=body,
        link_preview_options={"is_disabled": True},
        **keys,
    )
    with db:
        tasks.mark_reminded(db, rows, now.date())


def notify_gifts(db, api, group, thread, allowed, now):
    if "birthdays" not in enabled(db):
        return
    batch = gifts.due(db, now)
    if not batch or not thread or not members_ok(api, group, allowed):
        return
    text = (
        "Gift reminder\n"
        + "\n".join(f"#{i} · {name} · {target:%d %b}" for _, i, name, target in batch)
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
        gifts.mark_reminded(db, batch)


def deliver(db, api):
    now = datetime.now(ZONE)
    group = get(db, "group")
    thread = int(get(db, "home-topic"))
    allowed = set(get(db, "family").split())
    notify_tasks(db, api, group, thread, allowed, now)
    notify_gifts(db, api, group, thread, allowed, now)
    day = str(now.date())
    if 7 <= now.hour < 12 and get(db, "digest") != day:
        digest = cards.digest(db)
        if not digest:
            selected = enabled(db)
            if "digest" in selected and selected.intersection({"tasks", "shopping", "feeding"}):
                with db:
                    put(db, "digest", day)
            return
        if not members_ok(api, group, allowed):
            return
        text, keys = digest
        api(
            "sendMessage",
            chat_id=group,
            message_thread_id=thread,
            text=text,
            **keys,
        )
        with db:
            put(db, "digest", day)
