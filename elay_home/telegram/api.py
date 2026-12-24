"""Outbound Telegram calls. Load live dependencies only when opening a transport."""

from pathlib import Path


def transport():
    import requests
    from dotenv import dotenv_values

    key = dotenv_values(Path.home() / "secrets.env", interpolate=False).get("ELAY_HOME_BOT_TOKEN")
    if not key:
        raise SystemExit("Set ELAY_HOME_BOT_TOKEN in ~/secrets.env using a private editor.")

    def api(method, **data):
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{key}/{method}",
                timeout=35,
                json=data,
                allow_redirects=False,
            )
            packet = resp.json()
        except (requests.RequestException, ValueError):
            raise RuntimeError("Telegram connection error") from None
        if not packet.get("ok"):
            raise RuntimeError("Telegram rejected the request")
        return packet["result"]

    return api


def acknowledge(api, q, note):
    # Telegram may expire callbacks while the host sleeps. Never stall the queue.
    try:
        api("answerCallbackQuery", callback_query_id=q["id"], text=note)
    except (RuntimeError, ValueError):
        pass


def display(api, q, card):
    # Reuse a draft's own card. The shared main menu is never overwritten.
    m = q["message"]
    text, options = card
    chat = m["chat"]["id"]
    # An edit of an old draft won't notify a newly assigned member.
    mention = any(e["type"] == "text_link" for e in options.get("entities", ()))
    if not mention and q["data"].startswith(("w:", "c:", "pick:")):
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
