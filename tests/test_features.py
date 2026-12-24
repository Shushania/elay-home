"""Exercise household choices through the same buttons and commands used in Telegram."""

from datetime import datetime
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from elay_home import settings, setup, storage
from elay_home.chat import cards, commands, drafts
from elay_home.household import feeding, shopping, tasks
from elay_home.telegram import reminders
from tests.support import HouseholdTestCase


class FeatureTests(HouseholdTestCase):
    def choose(self, *sections):
        with self.db:
            storage.set_features(self.db, 1, list(sections))

    def labels(self):
        return [b["text"] for row in self.last["reply_markup"]["inline_keyboard"] for b in row]

    @patch("builtins.print")
    def test_setup_skips_spending_without_expenses(self, _):
        answers = iter(["Robin, Sam", "UTC", "7", "1,1", "unknown", "1,2"])
        cfg = setup.questionnaire(lambda _: next(answers))
        self.assertEqual(cfg["features"], ["tasks", "shopping"])
        self.assertEqual(cfg["monthly_limits_rub"], {})
        self.assertEqual(setup.choose_features(lambda _: ""), list(settings.DEFAULT_FEATURES))
        for bad in (None, {}, "tasks", ["tasks", []], [], ["digest"], ["chores"], ["meals"] * 2):
            with self.assertRaises(ValueError):
                settings.validate(dict(settings.CFG, features=bad), False)

    def test_old_settings_restart_and_invite(self):
        cfg = dict(settings.CFG, chat_id=-1, topic_id=7, member_ids=[1, 2])
        del cfg["features"]
        with TemporaryDirectory() as folder:
            for initial in (None, ["shopping"]):
                path = Path(folder) / ("old" if initial is None else "new")
                config = dict(cfg, features=initial) if initial else cfg.copy()
                db = storage.open_household(path, config, "demo")
                self.assertEqual(storage.enabled(db), set(initial or settings.DEFAULT_FEATURES))
                with db:
                    storage.set_features(db, 1, ["feeding"])
                    feeding.add_day(db, "Pear")
                db.close()
                for size in (2, 3):
                    config.update(
                        labels=["Robin", "Sam", "Pat"][:size], member_ids=[1, 2, 3][:size]
                    )
                    db = storage.open_household(path, config, "demo")
                    self.assertEqual(storage.enabled(db), {"feeding"})
                    self.assertEqual(feeding.load(db).days, [["Pear"]])
                    self.assertFalse(storage.can_configure(db, size))
                    db.close()

    def test_all_valid_selections(self):
        self.send("Buy rice")
        self.send("Task today 10:00 Bring bag")
        for size in range(1, len(settings.FEATURES) + 1):
            for keys in combinations(settings.FEATURES, size):
                if keys == ("digest",):
                    continue
                with self.subTest(keys=keys):
                    self.choose(*keys)
                    self.send("/menu", user=2)
                    labels = self.labels()
                    self.assertNotIn("⚙ Features", labels)
                    help_text = self.send("/help")
                    for section, rows in cards.HOME.items():
                        for label, action in rows:
                            self.assertEqual(label in labels, section in keys)
                            self.assertEqual(commands.ACTION_FEATURE[action], section)
                        self.assertEqual(cards.HELP[section] in help_text, section in keys)
                    digest = cards.digest(self.db)
                    self.assertEqual(
                        bool(digest), "digest" in keys and bool({"tasks", "shopping"} & set(keys))
                    )
                    if digest:
                        self.assertEqual("Shopping list" in digest[0], "shopping" in keys)
                        self.assertEqual("Today" in digest[0], "tasks" in keys)

    def test_changes_are_private_to_editor_until_save(self):
        original = storage.enabled(self.db)
        self.assertNotIn("feeding", original)
        self.send("/menu")
        self.tap("⚙ Features")
        previous = self.last
        self.tap("Clear", user=2)
        self.assertIsNone(drafts.load(self.db, 2))
        self.assertEqual(storage.enabled(self.db), original)
        self.tap("Clear")
        current = self.last
        self.last = previous
        self.tap("Save")
        self.assertEqual(self.last, previous)
        self.last = current
        self.tap("○ Morning digest")
        self.tap("Save")
        self.assertIn("at least one", self.last["text"])
        self.tap("○ Shopping list")
        self.assertEqual(storage.enabled(self.db), original)
        self.tap("Save")
        self.assertEqual(storage.enabled(self.db), {"shopping", "digest"})
        self.assertIn("Shopping list", self.labels())
        self.assertNotIn("Expenses", self.labels())
        self.assertIn("Robin manages", self.send("/features@demo", user=2))
        self.assertNotIn("Save", self.labels())
        with self.assertRaises(ValueError):
            storage.set_features(self.db, 2, ["expenses"])
        self.send("/features")
        self.tap("Defaults")
        self.tap("Cancel")
        self.assertEqual(storage.enabled(self.db), {"shopping", "digest"})
        self.send("/features")
        self.tap("Defaults")
        self.tap("Save")
        self.assertEqual(storage.enabled(self.db), original)

    def test_old_buttons_text_and_drafts_cannot_bypass_switch(self):
        self.send("Task tomorrow Collect parcel")
        old_task = self.last
        self.send("Buy rice")
        self.send("Expense cafe 120")
        self.send("Birthday Alex 07.06")
        self.send("/menu", user=2)
        self.tap("Log expense", user=2)
        form = self.last
        self.send("/features")
        self.tap("Clear")
        self.tap("○ Meals & basket")
        self.tap("Save")
        self.assertIsNone(drafts.load(self.db, 2))
        self.last = old_task
        self.tap("✓ Done #1", user=2)
        self.assertIn("feature is off", self.last["text"])
        self.send("cafe 250", user=2, reply_to_message=form)
        for text in (
            "Tasks",
            "/do@demo Task tomorrow Other",
            "Rotate 18:00 Other",
            "Done 1",
            "Stop 1",
            "Assign 1",
            "Buy oats",
            "Bought rice",
            "Shopping list",
            "Expense tea 150",
            "Expenses\ntea 150\ntaxi 230",
            "Undo expense 1",
            "Summary",
            "Expenses",
            "Birthday Pat 01.01",
            "Gift 1 bought",
            "Birthdays",
            "Food day Pear",
            "First foods",
        ):
            self.assertIn("feature is off", self.send(text, user=2), text)
        self.send("Basket")
        self.assertNotIn("Add to shopping list", self.labels())
        self.assertNotIn("Already listed", self.last["text"])
        self.choose(*settings.DEFAULT_FEATURES)
        self.assertEqual(len(tasks.opened(self.db)), 1)
        self.assertEqual([r[1] for r in shopping.entries(self.db)], ["rice"])
        self.assertIn("120 RUB", self.send("Summary"))
        self.assertEqual(self.send("Birthdays").count("#"), 1)
        self.assertFalse(feeding.load(self.db).days)

    def test_cart_and_shopping_are_independent(self):
        self.send("Basket", user=2)
        old = self.last
        self.choose("shopping")
        self.assertIsNone(drafts.load(self.db, 2))
        self.last = old
        self.tap("Add to shopping list", user=2)
        self.assertFalse(shopping.entries(self.db))
        self.send("Shopping list")
        self.assertNotIn("Grocery basket", self.labels())
        self.assertIn("feature is off", self.send("Meals"))
        self.assertIn("feature is off", self.send("Basket"))

    def test_disabling_sources_suppresses_reminders(self):
        self.choose("meals", "digest")
        with (
            patch("elay_home.telegram.reminders.datetime") as clock,
            patch("elay_home.telegram.reminders.tasks.due", side_effect=AssertionError),
            patch("elay_home.telegram.reminders.gifts.due", side_effect=AssertionError),
        ):
            clock.now.return_value = datetime(2031, 1, 1, 9)
            reminders.deliver(self.db, self.api)
            self.assertIsNone(self.last)
            self.assertFalse(storage.get(self.db, "digest"))
            self.choose("shopping", "digest")
            reminders.deliver(self.db, self.api)
            self.assertIsNone(self.last)
            shopping.add_items(self.db, "tea")
            reminders.deliver(self.db, self.api)
            self.assertIsNone(self.last)
            clock.now.return_value = datetime(2031, 1, 2, 7)
            reminders.deliver(self.db, self.api)
            self.assertIn("Shopping list", self.last["text"])
            self.assertNotIn("Today", self.last["text"])

    def test_feedback_opt_in_outcome_and_replay(self):
        self.assertIn("feature is off", self.send("Idea Weekly prices"))
        self.choose("feedback", "digest")
        self.send("/menu")
        self.tap("💡 Ideas & issues")
        self.tap("＋ Issue")
        self.assertIn("Robin", self.send("Why is it missing?", reply_to_message=self.last))
        self.assertIn("Already on the list", self.send("Issue Why is it missing?"))
        previous = self.last
        self.tap("Start", user=2)
        self.assertIn("In progress", self.last["text"])
        self.last = previous
        self.tap("✓ Resolve")
        self.assertIn("has changed", self.last["text"])
        self.tap("Resolve with a note", user=2)
        self.assertIn("Outcome · Fixed", self.send("Fixed", user=2, reply_to_message=self.last))
        self.assertIsNone(cards.digest(self.db))
        self.assertIn("Nothing here", self.send("/ideas"))
        self.tap("📁 Archive")
        self.tap("#1 · Why is it missing?")
        self.tap("↩ Reopen")
        self.assertIn("New", self.last["text"])
        self.choose("tasks")
        self.tap("✓ Resolve")
        self.assertIn("feature is off", self.last["text"])
        self.choose("feedback")
        self.assertIn("Why is it missing?", self.send("Ideas"))

    def test_first_foods_opt_in_shared_controls_and_replay(self):
        self.send("/features")
        self.tap("Clear")
        self.tap("○ First foods")
        self.tap("○ Morning digest")
        self.tap("Save")
        self.tap("🥄 First foods", user=2)
        self.assertNotIn("Start plan", self.labels())
        self.tap("Add day", user=2)
        self.send("Pear, Oats", user=2, reply_to_message=self.last)
        self.assertIn("Added day 1", self.last["text"])
        self.send("Food day pear, Squash")
        self.assertIsNone(cards.digest(self.db))
        self.tap("Start plan")
        self.assertIn("Pear, Oats", cards.digest(self.db)[0])
        self.tap("Tried · Oats", user=2)
        self.tap("Hold · Pear")
        old = self.last
        self.tap("Day done")
        self.last = old
        self.tap("Day done", user=2)
        self.assertIn("card has changed", self.last["text"])
        self.assertIn("pear (on hold)", cards.digest(self.db)[0])
        self.assertEqual(feeding.load(self.db).tried, {"oats": "Oats"})
        self.tap("Pause")
        self.assertIsNone(cards.digest(self.db))
        self.tap("7 days")
        self.assertNotIn("Add week's foods to list", self.labels())
        self.tap("‹ First foods")
        self.tap("Resume")
        self.tap("Previous day")
        self.tap("Food log")
        self.tap("Clear · Tried · Oats")
        self.assertEqual(feeding.load(self.db).tried, {})
        self.choose("tasks", "digest")
        self.assertIsNone(cards.digest(self.db))
        self.choose("feeding", "digest")
        self.assertIn("Pear (on hold)", cards.digest(self.db)[0])
        self.send("First foods")
        self.tap("Day done")
        self.tap("Day done")
        self.assertIsNone(cards.digest(self.db))
        self.assertEqual(feeding.load(self.db).status, "complete")

    def test_week_is_limited_and_shopping_needs_both_sections(self):
        self.choose("feeding", "shopping")
        self.send("Food day Apple, apple")
        self.assertFalse(feeding.load(self.db).days)
        self.send("Food day Apple, Oats")
        for i in range(2, 9):
            self.send(f"Food day Pear {i}, apple")
        self.tap("Start plan")
        self.tap("Hold · Apple")
        self.tap("7 days")
        self.assertNotIn("Pear 8", self.last["text"])
        old = self.last
        for keys in (["feeding"], ["shopping"]):
            self.choose(*keys)
            self.last = old
            self.tap("Add week's foods to list")
            self.assertFalse(shopping.entries(self.db))
        self.choose("feeding", "shopping")
        self.send("First foods")
        self.tap("7 days")
        self.tap("Add week's foods to list")
        self.assertEqual(len(shopping.entries(self.db)), 7)
        self.assertNotIn("Apple", self.last["text"])
        self.assertIn("Oats", self.last["text"])
