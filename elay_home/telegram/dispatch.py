"""Poll Telegram and dispatch only verified messages and callback queries."""

from elay_home.chat import commands, drafts
from elay_home.storage import get, put
from elay_home.telegram import access, reminders
from elay_home.telegram.api import acknowledge, display
from elay_home.telegram.mentions import with_usernames


def process(db, api, update):
    members = set(get(db, "family").split())
    q = update.get("callback_query")
    if q:
        if not access.authorized_button(db, api, q, members):
            return
        response = commands.button(db, q["from"]["id"], q["data"])
        if isinstance(response, tuple):
            sent = display(api, q, response)
            drafts.bind_prompt(db, q["from"]["id"], sent, response[1])
            response = "Done"
        if response:
            acknowledge(api, q, response)
        return
    msg = update.get("message", {})
    if not msg.get("text") or not access.authorized(db, msg, msg.get("from", {})):
        return
    if not access.members_ok(api, get(db, "group"), members):
        return
    card = commands.handle(db, msg)
    if card is None:
        return
    text, options = card
    sent = api(
        "sendMessage",
        chat_id=msg["chat"]["id"],
        message_thread_id=msg["message_thread_id"],
        text=text,
        link_preview_options={"is_disabled": True},
        **options,
    )
    drafts.bind_prompt(db, msg["from"]["id"], sent, options)


def tick(db, api):
    api = with_usernames(api)
    batch = api(
        "getUpdates",
        offset=int(get(db, "offset", "0")),
        timeout=15,
        allowed_updates=["message", "callback_query"],
    )
    for u in batch:
        if u["update_id"] < int(get(db, "offset", "0")):
            continue
        with db:
            process(db, api, u)
            put(db, "offset", u["update_id"] + 1)
    with db:
        drafts.purge(db)

    reminders.deliver(db, api)
