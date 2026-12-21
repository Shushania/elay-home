"""Offline checks. Fictional participants, temporary in-memory database, fake Telegram."""

from datetime import datetime, timedelta
from unittest.mock import patch

from elay_home import demo, storage
from elay_home.household import gifts, shopping, tasks
from elay_home.settings import CFG, ZONE, validate
from elay_home.telegram import reminders
from tests.support import HouseholdTestCase


class HomeTest(HouseholdTestCase):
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
        self.assertEqual(shopping.entries(self.db), [])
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
        with (
            patch("elay_home.telegram.api.transport", side_effect=AssertionError),
            patch("builtins.print"),
        ):
            demo.demo()

    def test_deadline(self):
        now = datetime.now(ZONE).replace(hour=13)
        day = (now + timedelta(days=1)).date()
        self.send(f"Task daily 09:00 Buy milk until {day}")
        for offset, expected in [(1, True), (1, False), (2, False)]:
            self.last = None
            reminders.notify_tasks(
                self.db, self.api, -1, 7, {"1", "2"}, now + timedelta(days=offset)
            )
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
