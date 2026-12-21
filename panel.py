"""Inline keyboards and user-bound drafts that expire after 15 minutes."""

import json
import time
import uuid


def markup(rows):
    return {
        "reply_markup": {
            "inline_keyboard": [
                [{"text": title, "callback_data": value} for title, value in row] for row in rows
            ]
        }
    }


def key(db, uid):
    from storage import get

    return "draft:" + get(db, "group") + ":" + get(db, "home-topic") + ":" + str(uid)


def purge(db):
    # Draft contents are temporary even if the user left the flow.
    db.execute(
        "DELETE FROM state WHERE key LIKE 'draft:%' AND CAST(substr(value,1,10) AS INTEGER)<=?",
        (int(time.time()),),
    )


def load(db, uid):
    from storage import get

    raw = get(db, key(db, uid))
    if raw and int(raw[:10]) > time.time():
        return json.loads(raw[11:])


def discard(db, uid):
    db.execute("DELETE FROM state WHERE key=?", (key(db, uid),))


def step(db, uid, draft, stage, title, rows=()):
    from storage import put

    token = uuid.uuid4().hex[:12]
    draft.pop("prompt", None)
    draft.update(token=token, stage=stage)
    put(db, key(db, uid), str(int(time.time()) + 900) + " " + json.dumps(draft, ensure_ascii=False))
    choices = list(rows) + [[("Cancel", "stop")]]
    prefix = "w:"
    return title, markup(
        [[(name, prefix + token + ":" + code) for name, code in row] for row in choices]
    )


def bind_prompt(db, uid, message, options):
    from storage import put

    if not isinstance(message, dict) or not message.get("message_id"):
        return
    draft = load(db, uid)
    if not draft:
        return
    keys = options.get("reply_markup", {}).get("inline_keyboard", [])
    if any(b.get("callback_data") == "w:" + draft["token"] + ":stop" for row in keys for b in row):
        draft["prompt"] = message["message_id"]
        put(
            db,
            key(db, uid),
            str(int(time.time()) + 900) + " " + json.dumps(draft, ensure_ascii=False),
        )
