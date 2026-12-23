"""Network boundary, replay and delivery guarantees using simulated updates."""

from datetime import datetime
from unittest.mock import patch

from elay_home import storage
from elay_home.household import gifts, tasks
from elay_home.settings import ZONE
from elay_home.telegram import dispatch, reminders
from tests.support import HouseholdTestCase


class DeliveryTest(HouseholdTestCase):
    def test_failed_batch_receipt_rolls_back_all_rows_and_offset(self):
        message = dict(self.base, message_id=9, text="Expense 31 bread 56 milk")
        message["from"] = {"id": 1}

        def api(method, **payload):
            if method == "getUpdates":
                return [{"update_id": 1, "message": message}]
            if method == "sendMessage":
                raise RuntimeError("offline")
            return self.api(method, **payload)

        with self.assertRaises(RuntimeError):
            dispatch.tick(self.db, api)
        self.assertEqual(storage.get(self.db, "offset"), "0")
        self.assertFalse(self.db.execute("SELECT id FROM expenses").fetchall())
        self.assertIn("Total · 87 RUB", self.send(message["text"], message_id=9))

    def test_replayed_update_and_new_message_with_same_amount(self):
        def update(number, msg_id):
            msg = dict(self.base, message_id=msg_id, text="Expense cafe 350")
            msg["from"] = {"id": 1}
            return {"update_id": number, "message": msg}

        batch = [update(1, 11), update(1, 11), update(2, 11), update(3, 12)]

        def api(method, **payload):
            if method == "getUpdates":
                return batch
            return self.api(method, **payload)

        with patch.object(reminders, "deliver"):
            dispatch.tick(self.db, api)
            dispatch.tick(self.db, api)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*), SUM(cents) FROM expenses").fetchone(), (2, 70000)
        )
        self.assertEqual(storage.get(self.db, "offset"), "4")

    def test_incomplete_delivery_retries_without_marking_sent(self):
        now = datetime.now(ZONE).replace(hour=14)
        self.send("Task today 10:00 Walk dog")

        def broken(method, **kwargs):
            if method == "sendMessage":
                raise RuntimeError("offline")
            return self.api(method, **kwargs)

        with self.assertRaises(RuntimeError):
            reminders.notify_tasks(self.db, broken, -1, 7, {"1", "2"}, now)
        self.assertEqual(len(tasks.due(self.db, now)), 1)
        reminders.notify_tasks(self.db, self.api, -1, 7, {"1", "2"}, now)
        self.assertFalse(tasks.due(self.db, now))

    def test_changed_membership_blocks_notifications(self):
        now = datetime.now(ZONE).replace(hour=13)
        self.send("Task today 10:00 Walk dog")
        self.send(f"Birthday Lee {now:%d.%m}")
        self.last = None
        self.count = 4
        reminders.notify_tasks(self.db, self.api, -1, 7, {"1", "2"}, now)
        reminders.notify_gifts(self.db, self.api, -1, 7, {"1", "2"}, now)
        self.assertIsNone(self.last)
        self.assertTrue(tasks.due(self.db, now))
        self.assertTrue(gifts.due(self.db, now))

    def test_foreign_button_or_missing_keyboard_has_no_effect(self):
        self.send("Task tomorrow Collect parcel")
        old = self.last
        for changes in (
            {"from": {"is_bot": True, "username": "other"}},
            {"reply_markup": {}},
            {"forward_origin": {"type": "user"}},
        ):
            q = {"id": "fake", "data": "done:1", "message": dict(old, **changes), "from": {"id": 1}}
            dispatch.process(self.db, self.api, {"callback_query": q})
            self.assertTrue(tasks.opened(self.db))

    def test_rotation_does_not_depend_on_telegram(self):
        now = datetime.now(ZONE).date()
        with self.db:
            number = tasks.save(self.db, "Clean up", tasks.ROTATE, str(now), "18:00", None, "1")
            _, next_turn = tasks.close_task(self.db, number, now)
            self.assertEqual(tasks.close_task(self.db, number, now), (None, None))
        self.assertEqual(next_turn, (2, "2"))
        self.assertEqual([row[0] for row in tasks.opened(self.db)], [2])
