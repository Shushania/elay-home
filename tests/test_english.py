"""Public English examples, group boundaries and offline interaction."""

import io
from datetime import datetime, timedelta
from unittest.mock import patch

from elay_home import demo, storage
from elay_home.chat import cards
from elay_home.household import shopping, tasks
from elay_home.settings import ZONE
from elay_home.telegram import reminders
from tests.support import HouseholdTestCase


class EnglishTest(HouseholdTestCase):
    def mentions(self):
        raw = self.last["text"].encode("utf-16-le")
        return [
            (e["url"], raw[2 * e["offset"] : 2 * (e["offset"] + e["length"])].decode("utf-16-le"))
            for e in self.entities
            if e["type"] == "text_link"
        ]

    def test_mentions_on_assignment_list_and_due_reminders(self):
        self.household(["Robin", "Sam", "Jay"])
        self.send("Task Sam today 09:00 🎈 Ask Jay")
        self.assertEqual(self.mentions(), [("tg://user?id=2", "Sam")])
        self.send("Task Sam today 09:00 Wash towels")
        self.send("Task today 09:00 Look for Sam")
        self.assertFalse(self.mentions())
        self.send("Task Jay today 09:00 🌱 Water plants")
        self.send("Tasks")
        self.assertEqual(self.mentions(), [("tg://user?id=2", "Sam"), ("tg://user?id=3", "Jay")])
        self.assertFalse(
            any(e["type"] == "text_link" for e in cards.digest(self.db)[1]["entities"])
        )
        now = datetime.now(ZONE).replace(hour=10)
        reminders.notify_tasks(self.db, self.api, -1, 7, {"1", "2", "3"}, now)
        self.assertEqual(self.mentions(), [("tg://user?id=2", "Sam"), ("tg://user?id=3", "Jay")])
        self.tap("Assign #1")
        self.tap("Jay")
        self.assertEqual(self.method, "sendMessage")
        self.assertEqual(self.mentions(), [("tg://user?id=3", "Jay")])
        self.tap("Assign #1")
        self.tap("Jay")
        self.assertFalse(self.mentions())

    def household(self, labels):
        saved = cards.NAMES[:]
        self.addCleanup(cards.NAMES.__setitem__, slice(None), saved)
        cards.NAMES[:] = labels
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

    def test_grouped_tasks_preserve_actions_and_literal_titles(self):
        self.household(["Robin", "Sam", "Jay"])
        limit = storage.today() + timedelta(days=4)
        # Keep the first reminder today, even when the suite runs after 09:00.
        with patch("elay_home.chat.commands.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.now(ZONE).replace(hour=8)
            self.send("Task Sam daily 09:00 Water plants")
            self.send(f"Task Jay daily 09:00 Pick up parcel until {limit}")
        self.send("Task tomorrow 09:00 Pick up parcel")
        self.send("Task Robin tomorrow 09:00 🎈 **Party** <&> #99")
        self.send("Rotate 09:00 Wash towels")
        body = self.send("Tasks")
        self.assertEqual(body.count("09:00"), 1)
        self.assertIn("🤝 Shared\n• #3 · Pick up parcel", body)
        self.assertIn("👤 Jay\n• #2 · Pick up parcel\n   Daily · through", body)
        self.assertIn("👤 Robin\n• #4 · 🎈 **Party** <&> #99", body)
        self.assertEqual(body.count("Robin"), 1)
        self.assertIn("• #5 · Wash towels\n   Taking turns", body)
        self.assertLess(body.index("#2 ·"), body.index("#3 ·"))
        keys = self.last["reply_markup"]["inline_keyboard"]
        self.assertEqual(
            [r[0]["callback_data"] for r in keys[:5]],
            ["done:4", "done:5", "done:1", "done:2", "done:3"],
        )
        text, options = cards.task_list(self.db, 1)
        self.assertEqual(text, body)
        self.assertEqual(
            self.headings(text, options),
            [
                "Tasks · 5",
                "👤 Robin",
                "👤 Sam",
                "👤 Jay",
                "🤝 Shared",
            ],
        )
        self.tap("Assign #3")
        self.tap("Sam")
        self.assertIn("👤 Sam\n• #3 · Pick up parcel", self.send("My tasks", user=2))
        self.tap("✓ Done #3", user=2)
        self.assertEqual({r[0] for r in tasks.opened(self.db)}, {1, 2, 4, 5})

    @staticmethod
    def headings(text, options):
        raw = text.encode("utf-16-le")
        return [
            raw[e["offset"] * 2 : (e["offset"] + e["length"]) * 2].decode("utf-16-le")
            for e in options["entities"]
            if e["type"] == "bold"
        ]

    def test_agenda_keeps_first_eight_by_time_and_buttons_by_id(self):
        day = str(storage.today())
        for i in range(8):
            tasks.save(self.db, f"Chore {i}", 1, day, "17:00", None, "1")
        tasks.save(self.db, "Collect parcel", 0, day, "11:30", None, "1")
        body = self.send("My tasks")
        self.assertIn("👤 Robin\n• #9 · Collect parcel", body)
        self.assertNotIn("Chore 7", body)
        self.tap("Next ›")
        self.assertIn("Chore 7", self.last["text"])
        self.assertNotIn("Collect parcel", self.last["text"])
        self.tap("‹ Back")
        self.assertEqual(self.last["text"], body)
        text, options = cards.digest(self.db)
        self.assertEqual(self.headings(text, options)[1:], ["👤 Robin"])
        self.assertIn("#9 · Collect parcel\n   11:30", text)
        self.assertEqual(text.count("17:00 · Daily"), 7)
        self.assertIn("See All tasks for more.", text)
        keys = options["reply_markup"]["inline_keyboard"]
        self.assertEqual(keys[0][0]["callback_data"], "done:9")
        self.assertFalse(any(b["callback_data"].startswith("today:") for r in keys for b in r))

    def test_deadlines_across_years_and_expired_reminders(self):
        day = datetime(2030, 12, 31, 12, tzinfo=ZONE)
        tasks.save(self.db, "Last call", 1, "2030-12-29", "10:00", "2030-12-31", "2")
        tasks.save(self.db, "Post mail", 0, "2031-01-02", "10:00", None, "1")
        tasks.save(self.db, "Old errand", 0, "2030-12-30", "08:00", None, "all")
        text = cards.task_list(self.db, 1, day=day.date())[0]
        self.assertIn("Past due", text)
        self.assertIn("2 Jan 2031", text)
        self.assertEqual(text.count("10:00"), 1)
        reminders.notify_tasks(self.db, self.api, -1, 7, {"1", "2"}, day)
        self.assertIn("last day", self.last["text"])
        self.assertNotIn("Old errand", self.last["text"])
        self.assertNotIn("Post mail", self.last["text"])

    def test_paginated_assignment(self):
        self.household(["Robin", "Sam", "Jay", "Mia", "Jon", "Tom", "Eva", "Kim", "Lia", "Moe"])
        self.send("Task tomorrow Collect parcel")
        self.tap("Assign #1")
        self.tap("Next ›")
        self.tap("Moe")
        self.assertEqual(self.mentions(), [("tg://user?id=10", "Moe")])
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
        self.assertEqual(self.mentions(), [("tg://user?id=2", "Sam")])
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

    def test_multiline_shopping_and_decimal_amounts(self):
        body = "• Milk 1,5 l\n2. Pears, about 500 g\nBread, tea"
        self.send("Buy\n" + body)
        self.assertEqual(
            {s for _, s, _ in shopping.entries(self.db)},
            {"Milk 1,5 l", "Pears · about 500 g", "Bread", "tea"},
        )
        self.send("Bought\nMilk 1,5 l\nPears, about 500 g", user=2)
        self.assertEqual({s for _, s, _ in shopping.entries(self.db)}, {"Bread", "tea"})

    def test_shopping_review_is_bound_to_sender(self):
        self.send("/menu")
        self.tap("Add items")
        answer = self.send("Bread\nJuice\nbread", reply_to_message=self.last)
        self.assertIn("• Bread\n• Juice", answer)
        self.assertFalse(shopping.entries(self.db))
        old = self.last
        self.tap("Save items", user=2)
        self.assertFalse(shopping.entries(self.db))
        self.last = old
        self.tap("Edit list")
        self.send("Rice\nOlives", reply_to_message=self.last)
        edited = self.last
        self.last = old
        self.tap("Save items")
        self.assertFalse(shopping.entries(self.db))
        self.last = edited
        self.tap("Save items")
        self.assertEqual({s for _, s, _ in shopping.entries(self.db)}, {"Rice", "Olives"})
        self.send("Buy milk, butter, jam, bread, eggs")
        self.tap("Cancel")
        self.assertEqual(len(shopping.entries(self.db)), 2)

    def test_shop_and_basket(self):
        self.send("Buy bread, apples")
        self.tap("✅ apples", user=2)
        self.assertEqual(self.method, "editMessageText")
        self.assertEqual(len(shopping.entries(self.db)), 2)
        self.tap("Bought · 1", user=2)
        self.assertNotIn("bread", self.last["text"])
        self.send("Basket")
        self.tap("Mon")
        self.assertTrue(len(shopping.entries(self.db)) == 1)
        self.tap("Add to shopping list")
        self.assertIn("rice", self.send("Shopping list") + cards.shopping(self.db, 2)[0])
        self.assertNotRegex(self.send("Basket"), "[\u0400-\u04ff]")
        self.assertTrue(len(shopping.entries(self.db)) > 1)

    def test_checkout_snapshot_undo_and_feature_switch(self):
        for i in range(10):
            shopping.add_items(self.db, f"Product {i}")
        self.send("Shopping list")
        original = self.last
        self.tap("✅ Product 9")
        self.tap("Next ›")
        self.tap("✅ Product 1")
        current = self.last
        self.last = original
        self.tap("Bought all · 10")
        self.assertEqual(len(shopping.entries(self.db)), 10)
        self.last = current
        self.tap("Bought · 8", user=2)
        self.assertEqual(len(shopping.entries(self.db)), 10)
        shopping.add_items(self.db, "Tea")
        self.tap("Bought · 8")
        receipt = self.last
        self.assertEqual(
            {s for _, s, _ in shopping.entries(self.db)}, {"Tea", "Product 1", "Product 9"}
        )
        shopping.add_items(self.db, "Product 0")
        self.tap("↩ Undo purchase")
        self.assertEqual(len(shopping.entries(self.db)), 11)
        self.last = receipt
        self.tap("↩ Undo purchase")
        self.assertEqual(len(shopping.entries(self.db)), 11)
        self.send("Shopping list")
        self.tap("Clear selection")
        self.tap("⬜ Tea")
        current = self.last
        storage.set_features(self.db, 1, ["tasks"])
        self.tap("Bought · 1")
        self.assertIn("feature is off", self.last["text"])
        storage.set_features(self.db, 1, ["shopping"])
        self.last = current
        self.tap("Bought · 1")
        self.assertEqual(len(shopping.entries(self.db)), 11)

    def test_budget_and_duplicate_update(self):
        self.send("Expense cafe 350", message_id=14)
        self.tap("Change category")
        self.tap("Groceries")
        self.assertIn("Already recorded", self.send("Expense cafe 350", message_id=14))
        with patch.dict(cards.LIMITS, {"Groceries": 375}):
            self.assertIn("Groceries · 350 RUB / 375 RUB · near limit", self.send("Summary"))
        self.send("Undo expense 1")
        self.assertNotIn("350", self.send("Summary"))

    def test_spending_review_is_scoped_and_alerts_are_deduplicated(self):
        with patch.dict(cards.LIMITS, {"Dining": 1000}):
            self.assertIn("near limit", self.send("Expense cafe 900"))
            self.assertNotIn("near limit", self.send("Expense cafe 25"))
            self.assertIn("limit reached", self.send("Expense cafe 75"))
            self.assertNotIn("limit reached", self.send("Expense cafe 100"))
        with patch("elay_home.chat.cards.today", return_value=datetime(2034, 1, 15).date()):
            for day, cents, payer in [
                ("2033-10-10", 100000, "Robin"),
                ("2033-11-02", 120000, "Robin"),
                ("2033-12-20", 999999, "Robin"),
                ("2034-01-01", 80000, "Robin"),
                ("2034-01-07", 90000, "Robin"),
                ("2034-01-05", 900000, "Sam"),
            ]:
                self.db.execute(
                    "INSERT INTO expenses(day,cents,payer,category) VALUES(?,?,?,'Dining')",
                    (day, cents, payer),
                )
            self.assertIn("up 600 RUB", self.send("My spending"))
            self.tap("Sam")
            self.assertIn("9,000 RUB", self.last["text"])
            self.assertNotIn("1,700 RUB", self.last["text"])
            self.tap("Household")
            self.assertIn("10,700 RUB", self.last["text"])
            self.tap("Last month")
            self.assertIn("2033-12-31", self.last["text"])
            storage.set_features(self.db, 1, ["shopping"])
            self.tap("This month")
            self.assertIn("feature is off", self.last["text"])
            self.assertIn("feature is off", self.send("My spending"))

    def test_multiple_bills_and_independent_changes(self):
        command = "Expenses 415,25 electricity 560.50 water bill"
        receipt = self.send(command, user=2, message_id=71)
        self.assertIn("Total · 975.75 RUB", receipt)
        self.assertEqual(receipt.count("· Home"), 2)
        self.assertEqual(
            self.db.execute("SELECT title,cents,payer FROM expenses ORDER BY id").fetchall(),
            [("electricity", 41525, "Sam"), ("water bill", 56050, "Sam")],
        )
        self.tap("Change category #2", user=2)
        self.tap("Other", user=2)
        self.assertIn("Other · 560.50", self.send("Summary"))
        self.send("Undo expense 1")
        self.assertIn("Already recorded", self.send(command, user=2, message_id=71))
        self.assertIn("Total · 560.50 RUB", self.send("Summary"))

    def test_expense_button_preserves_line_breaks_and_shared_date(self):
        for text in ("125,10 cafe 220 taxi", "Expenses:\ncafe 125.10\ntaxi 220"):
            self.send("/menu")
            self.tap("Log expense")
            receipt = self.send(text, reply_to_message=self.last)
            self.assertIn("Total · 345.10 RUB", receipt)
        self.send("/do@demo Expense 07.06.2020\ncoffee 120;rent 900")
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM expenses WHERE day='2020-06-07'").fetchone()[0], 2
        )
        self.assertIn("Home", self.send("Expense 12.05 RUB electricity"))

    def test_invalid_lists_never_partially_save(self):
        for text, reason in [
            ("cafe 150\ntaxi", "Line 2"),
            ("cafe 220 taxi 300", "Line 1"),
            ("100 milk 2 packs", "line 1"),
            ("50 cafe 60", "line 1"),
            ("cafe 250\nTotal 250", "total"),
            ("31.02.2020\ncafe 100", "date"),
            ("cafe 100\ntaxi 0", "positive"),
            ("milk 100\n" * 11, "10 expenses"),
        ]:
            answer = self.send("Expense " + text)
            self.assertIn("Nothing saved", answer, text)
            self.assertIn(reason, answer, text)
        self.send("350 cafe 600 taxi")
        self.assertFalse(self.db.execute("SELECT id FROM expenses").fetchall())
        self.assertEqual(self.send("Expenses\n" + "milk 100\n" * 10).count("Recorded #"), 10)

    def test_birthdays_and_notifications(self):
        now = datetime.now(ZONE).replace(hour=13, minute=5)
        upcoming = now + timedelta(days=7)
        self.send(f"Birthday Alex {upcoming:%d.%m}")
        self.send("Task today 10:00 Wash towels")
        reminders.notify_tasks(self.db, self.api, -1, 7, {"1", "2"}, now)
        self.assertIn("Reminder", self.last["text"])
        self.assertNotRegex(cards.digest(self.db)[0], "[\u0400-\u04ff]")
        reminders.notify_gifts(self.db, self.api, -1, 7, {"1", "2"}, now)
        self.assertIn("Gift reminder", self.last["text"])
        self.assertNotRegex(self.last["text"], "[\u0400-\u04ff]")
        self.send("Gift 1 bought")
        self.assertIn("Alex", self.send("Birthdays"))

    def test_playground(self):
        stream = io.StringIO()
        with (
            patch("elay_home.telegram.api.transport", side_effect=AssertionError),
            patch("sys.stdout", stream),
            patch(
                "builtins.input", side_effect=["Rotate 09:00 Water plants", "1", "/switch", "/quit"]
            ),
        ):
            demo.playground()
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
        self.assertFalse(shopping.entries(self.db))
