"""Private family topic checks and one-way, idempotent shortcuts."""


def members_ok(api, group, allowed):
    if not group or not allowed or api("getChatMemberCount", chat_id=group) != len(allowed) + 1:
        return False
    info = api("getChat", chat_id=group)
    if not info.get("is_forum") or info.get("username") or info.get("active_usernames"):
        return False
    return all(
        api("getChatMember", chat_id=group, user_id=int(uid))["status"]
        in ("creator", "administrator", "member")
        for uid in allowed
    )


def complete(db, api, q, allowed):
    from storage import get

    m = q.get("message", {})
    sender = q.get("from", {})
    author = m.get("from", {})
    group = get(db, "group")
    thread = get(db, "home-topic")
    data = q.get("data", "")
    keys = m.get("reply_markup", {}).get("inline_keyboard", [])
    if (
        not data
        or not q.get("id")
        or not thread
        or not get(db, "botname")
        or str(sender.get("id")) not in allowed
        or sender.get("is_bot")
        or not author.get("is_bot")
        or author.get("username", "").casefold() != get(db, "botname").casefold()
        or str(m.get("chat", {}).get("id")) != group
        or not m.get("is_topic_message")
        or not m.get("message_id")
        or str(m.get("message_thread_id")) != thread
        or not any(b.get("callback_data") == data for row in keys for b in row)
        or not members_ok(api, group, allowed)
    ):
        return
    import english

    return english.button(db, sender["id"], data)


def acknowledge(api, q, note):
    # Telegram may expire callbacks while the Mac sleeps. Never stall the queue.
    try:
        api("answerCallbackQuery", callback_query_id=q["id"], text=note)
    except (RuntimeError, ValueError):
        pass


def display(api, q, card):
    # Reuse a draft's own card. The shared main menu is never overwritten.
    m = q["message"]
    text, options = card
    chat = m["chat"]["id"]
    if q["data"].startswith(("w:", "c:")):
        try:
            sent = api(
                "editMessageText",
                chat_id=chat,
                message_id=m["message_id"],
                text=text,
                link_preview_options={"is_disabled": True},
                **options,
            )
            return sent
        except RuntimeError:
            pass
    return api(
        "sendMessage",
        chat_id=chat,
        message_thread_id=m["message_thread_id"],
        text=text,
        link_preview_options={"is_disabled": True},
        **options,
    )
