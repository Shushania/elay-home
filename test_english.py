"""Public English examples, group boundaries and offline interaction."""

import io
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import bot
import english
import gifts
import storage
import tasks
import test_home
from settings import ZONE


class EnglishTest(unittest.TestCase):
    api = test_home.HomeTest.api
    send = test_home.HomeTest.send
    tap = test_home.HomeTest.tap

    def setUp(self):
        test_home.HomeTest.setUp(self)

    def household(self, labels):
        saved = english.NAMES[:]
        self.addCleanup(english.NAMES.__setitem__, slice(None), saved)
        english.NAMES[:] = labels
        with self.db:
            storage.put(self.db, "family", " ".join(str(i + 1) for i in range(len(labels))))
        self.count = len(labels) + 1

    def test_solo(self):
        self.household(["Robin"])
        self.assertIn("Invite", self.send("Rotate 13:00 Make lunch"))
        self.assertIn("Robin", self.send("Task me tomorrow Walk dog"))
        self.assertIn("1 per lunch", self.send("Basket"))

    def test_round_robin_and_expense_with_three(self):
        self.household(["Robin", "Sam", "Jay"])
        self.assertIn("Sam", self.send("Rotate 19:00 Clean up", user=2))
        self.assertIn("Next turn · Jay", self.send("Done 1", user=2))
        self.assertIn("Next turn · Robin", self.send("Done 2", user=3))
        self.assertIn("Next turn · Sam", self.send("Done 3", user=1))
        self.assertIn("3 per lunch", self.send("Basket"))
        self.send("Expense cafe 625", user=3)
        self.assertIn("Jay", self.send("Expenses", user=2))
        self.assertIsNone(self.send("Expenses", user=4))

    def test_paginated_assignment(self):
        self.household(["Robin", "Sam", "Jay", "Mia", "Jon", "Tom", "Eva", "Kim", "Lia", "Moe"])
        self.send("Task tomorrow Collect parcel")
        self.tap("Assign #1")
        self.tap("Next ›")
        self.tap("Moe")
        self.assertIn("Collect parcel", self.send("My tasks", user=10))
        self.assertNotIn("Collect parcel", self.send("My tasks", user=2))

    def test_replaced_member_blocks_data(self):
        self.household(["Robin", "Sam", "Jay"])
        original = self.api

        def fake(method, **kw):
            if method == "getChatMember" and kw["user_id"] == 3:
                return {"status": "left"}
            return original(method, **kw)

        self.api = fake
        self.assertIsNone(self.send("Expense cafe 200"))
        self.assertFalse(self.db.execute("SELECT id FROM expenses").fetchall())

    def test_rotate_and_stop(self):
        self.assertIn("Taking turns", self.send("Rotate 19:00 Do the dishes"))
        card = self.last
        self.tap("✓ Done #1")
        self.assertIn("Next turn · Sam", self.last["text"])
        self.last = card
        self.tap("✓ Done #1")
        self.assertEqual(len(tasks.opened(self.db)), 1)
        self.assertIn("Do the dishes", self.send("My tasks", user=2))
        self.assertNotIn("Do the dishes", self.send("My tasks"))
        self.assertIn("Robin", self.send("Done 2", user=2))
        self.send("Stop 3")
        self.assertFalse(tasks.opened(self.db))

    def test_ownership_and_inputs(self):
        self.send("/menu@demo")
        self.tap("＋ New task")
        self.send("tomorrow 11:00 Check mail", reply_to_message=self.last)
        self.tap("Assign #1")
        old = self.last
        self.tap("Sam", user=2)
        self.assertEqual(tasks.opened(self.db)[0][7], "all")
        self.last = old
        self.tap("Sam")
        self.assertIn("Check mail", self.send("My tasks", user=2))
        self.send("Done 1")
        self.assertFalse(tasks.opened(self.db))
        self.send("Task today 29:72 test")
        self.assertFalse(tasks.opened(self.db))

    def test_shop_and_basket(self):
        self.send("Buy bread, apples")
        self.tap("✓ Bought #1 · bread", user=2)
        self.assertNotIn("bread", self.last["text"])
        self.send("Basket")
        self.tap("Mon")
        self.assertTrue(len(storage.entries(self.db)) == 1)
        self.tap("Add to shopping list")
        self.assertIn("rice", self.send("Shopping list") + english.shopping(self.db, 2)[0])
        self.assertNotRegex(self.send("Basket"), "[\u0400-\u04ff]")
        self.assertTrue(len(storage.entries(self.db)) > 1)

    def test_budget_and_duplicate_update(self):
        self.send("Expense cafe 350", message_id=14)
        self.tap("Change category")
        self.tap("Groceries")
        self.assertIn("Already recorded", self.send("Expense cafe 350", message_id=14))
        with patch.dict(english.LIMITS, {"Groceries": 375}):
            self.assertIn("Groceries · 350 RUB / 375 RUB · near limit", self.send("Summary"))
        self.send("Undo expense 1")
        self.assertNotIn("350", self.send("Summary"))

    def test_birthdays_and_notifications(self):
        now = datetime.now(ZONE).replace(hour=13, minute=5)
        upcoming = now + timedelta(days=7)
        self.send(f"Birthday Alex {upcoming:%d.%m}")
        self.send("Task today 10:00 Wash towels")
        tasks.notify(self.db, self.api, -1, 7, {"1", "2"}, now)
        self.assertIn("Reminder", self.last["text"])
        self.assertNotRegex(english.digest(self.db)[0], "[\u0400-\u04ff]")
        gifts.notify(self.db, self.api, -1, 7, {"1", "2"}, now)
        self.assertIn("Gift reminder", self.last["text"])
        self.assertNotRegex(self.last["text"], "[\u0400-\u04ff]")
        self.send("Gift 1 bought")
        self.assertIn("Alex", self.send("Birthdays"))

    def test_playground(self):
        stream = io.StringIO()
        with (
            patch("bot.transport", side_effect=AssertionError),
            patch("sys.stdout", stream),
            patch(
                "builtins.input", side_effect=["Rotate 09:00 Water plants", "1", "/switch", "/quit"]
            ),
        ):
            bot.playground()
        self.assertIn("Next turn · Sam", stream.getvalue())
        self.assertNotRegex(stream.getvalue(), "[\u0400-\u04ff]")

    def test_public_group_and_stranger_blocked(self):
        api = self.api

        def public(method, **kw):
            return (
                {"is_forum": True, "username": "public"}
                if method == "getChat"
                else api(method, **kw)
            )

        self.assertIsNone(self.send("Buy milk", user=3))
        self.assertIsNone(self.send("Buy milk", message_thread_id=8))
        self.send("Task tomorrow Test")
        self.tap("✓ Done #1", user=3)
        with patch.object(self, "api", public):
            self.tap("✓ Done #1")
            self.assertIsNone(self.send("Buy milk"))
        self.assertTrue(tasks.opened(self.db))
        self.assertFalse(storage.entries(self.db))
