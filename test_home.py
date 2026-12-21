"""Offline checks. Fictional participants, temporary in-memory database, fake Telegram."""

import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import bot
import gifts
import storage
import tasks
from settings import CFG, ZONE, validate


class HomeTest(unittest.TestCase):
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
            bot.process(self.db, self.api, {"message": msg})
        return self.last["text"] if self.last else None

    def tap(self, label, user=1):
        keys = self.last["reply_markup"]["inline_keyboard"]
        codes = {b["text"]: b["callback_data"] for row in keys for b in row}
        self.assertIn(label, codes)
        self.assertLessEqual(len(codes[label].encode()), 64)
        q = {"id": "fake", "data": codes[label], "message": self.last, "from": {"id": user}}
        with self.db:
            bot.process(self.db, self.api, {"callback_query": q})

    def test_isolation(self):
        for extra in (
            {"message_thread_id": 8},
            {"user": 3},
            {"chat": {"id": -2, "type": "supergroup"}},
            {"forward_origin": {"type": "user"}},
            {"is_topic_message": False},
        ):
            self.assertIsNone(self.send("Buy rice", **extra))
        self.count = 4
        self.assertIsNone(self.send("Buy rice"))
        self.assertEqual(storage.entries(self.db), [])
        with self.assertRaises(ValueError):
            storage.bind(self.db, -2, 7, [1, 2], "demo")

    def test_config(self):
        with self.assertRaises(ValueError):
            validate(CFG, True)
        good = dict(CFG, chat_id=-1, topic_id=1, member_ids=[1, 2])
        self.assertEqual(validate(good, True), good)
        with self.assertRaises(ValueError):
            validate(dict(good, member_ids=[2, 2]), True)

    def test_offline_demo(self):
        with patch("bot.transport", side_effect=AssertionError), patch("builtins.print"):
            bot.demo()

    def test_deadline(self):
        now = datetime.now(ZONE).replace(hour=13)
        day = (now + timedelta(days=1)).date()
        self.send(f"Task daily 09:00 Buy milk until {day}")
        for offset, expected in [(1, True), (1, False), (2, False)]:
            self.last = None
            tasks.notify(self.db, self.api, -1, 7, {"1", "2"}, now + timedelta(days=offset))
            self.assertEqual(bool(self.last), expected)

    def test_february(self):
        from datetime import date

        d = date(2031, 3, 1)
        self.assertTrue(gifts.add(self.db, "Alex", 29, 2, d))
        self.assertTrue(gifts.add(self.db, "Alex", 29, 2, d))
        self.assertFalse(gifts.add(self.db, "Alex", 30, 2, d))
        self.assertEqual(gifts.birthday_rows(self.db, d), [(1, "Alex", date(2032, 2, 29))])

    def test_repeated_rotations(self):
        self.send("Rotate 19:00 Clean up")
        self.send("Done 1")
        self.send("Rotate 19:00 Clean up")
        self.assertEqual(len(tasks.opened(self.db)), 1)

    def test_wrong_topic_callback(self):
        self.send("Task tomorrow Collect parcel")
        self.last["message_thread_id"] = 8
        self.tap("✓ Done #1")
        self.assertTrue(tasks.opened(self.db))

    def test_secret_free_defaults(self):
        self.assertNotIn("token", CFG)
        self.assertIsNone(CFG["chat_id"])
        self.assertFalse(any(CFG["member_ids"]))
        self.assertEqual(CFG["monthly_limits_rub"], {})
