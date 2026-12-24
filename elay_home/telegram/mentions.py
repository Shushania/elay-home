"""Show real @handles from the current membership check, scoped to this chat only."""

import re


def visible_mentions(text, entities, usernames):
    # Telegram offsets and lengths count UTF-16 code units, even for custom titles with emoji.
    raw = text.encode("utf-16-le")
    shift = 0
    updated = []
    for entity in sorted(entities, key=lambda e: e["offset"]):
        start = entity["offset"] + shift
        end = start + entity["length"]
        target = entity.get("url", "")
        match = (
            re.fullmatch(r"tg://user\?id=(\d+)", target) if entity["type"] == "text_link" else None
        )
        name = usernames.get(match[1]) if match else None
        if name:
            display = " @" + name
            raw = raw[: end * 2] + display.encode("utf-16-le") + raw[end * 2 :]
            updated.append({"type": "mention", "offset": end + 1, "length": len(display) - 1})
            shift += len(display)
        else:
            updated.append(dict(entity, offset=start))
    return raw.decode("utf-16-le"), updated


def with_usernames(api):
    """Reuse getChatMember responses. Never store handles on disk or derive them from titles."""
    current = None
    users = {}

    def wrapped(method, **data):
        nonlocal current
        chat = str(data.get("chat_id", ""))
        if method == "getChatMemberCount":
            current = chat
            users.clear()
        if chat == current and method == "sendMessage" and data.get("entities") and users:
            data["text"], data["entities"] = visible_mentions(data["text"], data["entities"], users)
        result = api(method, **data)
        if chat == current and method == "getChatMember":
            user = result.get("user", {})
            uid = str(data["user_id"])
            handle = user.get("username") or ""
            users.pop(uid, None)
            if str(user.get("id")) == uid and re.fullmatch(r"[a-zA-Z0-9_]{1,32}", handle):
                users[uid] = handle
        return result

    return wrapped
