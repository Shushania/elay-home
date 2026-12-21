"""Access checks shared by pairing, inbound updates and outbound reminders."""

from elay_home.storage import get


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


def authorized(db, msg, sender):
    return (
        msg.get("chat", {}).get("type") == "supergroup"
        and str(msg["chat"].get("id")) == get(db, "group")
        and msg.get("is_topic_message") is True
        and str(msg.get("message_thread_id")) == get(db, "home-topic")
        and str(sender.get("id")) in get(db, "family").split()
        and not sender.get("is_bot")
        and not msg.get("sender_chat")
        and not msg.get("forward_origin")
    )


def authorized_button(db, api, q, allowed):
    m = q.get("message", {})
    sender = q.get("from", {})
    author = m.get("from", {})
    group = get(db, "group")
    data = q.get("data", "")
    keys = m.get("reply_markup", {}).get("inline_keyboard", [])
    return (
        bool(data)
        and bool(q.get("id"))
        and bool(get(db, "home-topic"))
        and bool(get(db, "botname"))
        and authorized(db, m, sender)
        and author.get("is_bot") is True
        and author.get("username", "").casefold() == get(db, "botname").casefold()
        and bool(m.get("message_id"))
        and any(b.get("callback_data") == data for row in keys for b in row)
        and members_ok(api, group, allowed)
    )
