"""Reusable fake Telegram transport with an isolated, in-memory household."""

import time
import unittest

from elay_home import storage
from elay_home.telegram import dispatch


class HouseholdTestCase(unittest.TestCase):
    def setUp(self):
        self.db = storage.connect()
        self.addCleanup(self.db.close)
        storage.bind(self.db, -1, 7, [1, 2], "demo")
        self.base = {
            "chat": {"type": "supergroup", "id": -1},
            "is_topic_message": True,
            "message_thread_id": 7,
            "date": int(time.time()),
        }
        self.i = 0
        self.last = None
        self.count = 3

    def api(self, method, **payload):
        if method == "getChat":
            return {"is_forum": True}
        if method == "getChatMemberCount":
            return self.count
        if method == "getChatMember":
            return {"status": "member"}
        if method == "answerCallbackQuery":
            return True
        if method in ("sendMessage", "editMessageText"):
            self.method = method
            self.entities = payload.get("entities", [])
            self.assertEqual(str(payload["chat_id"]), "-1")
            if method == "sendMessage":
                self.assertEqual(payload["message_thread_id"], 7)
            self.last = dict(
                self.base,
                text=payload["text"],
                reply_markup=payload.get("reply_markup", {}),
                message_id=payload.get("message_id", self.i + 100),
            )
            self.last["from"] = {"id": 9, "is_bot": True, "username": "demo"}
            return self.last
        self.fail(method)

    def send(self, text, user=1, **extra):
        self.i += 1
        self.last = None
        msg = dict(self.base, text=text, message_id=self.i)
        msg["from"] = {"id": user}
        msg.update(extra)
        with self.db:
            dispatch.process(self.db, self.api, {"message": msg})
        return self.last["text"] if self.last else None

    def tap(self, label, user=1):
        keys = self.last["reply_markup"]["inline_keyboard"]
        codes = {b["text"]: b["callback_data"] for row in keys for b in row}
        self.assertIn(label, codes)
        self.assertLessEqual(len(codes[label].encode()), 64)
        q = {"id": "fake", "data": codes[label], "message": self.last, "from": {"id": user}}
        with self.db:
            dispatch.process(self.db, self.api, {"callback_query": q})
