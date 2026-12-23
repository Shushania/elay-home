"""First-run checks with synthetic Telegram updates only."""

import json
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from elay_home import demo, setup, storage
from elay_home.household import shopping


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "home"
        for mock in (
            patch("builtins.print"),
            patch.object(setup, "DATA", self.folder),
            patch.object(setup, "local_zone", return_value="UTC"),
            patch.object(setup, "transport", return_value=self.api),
            patch.object(setup.os, "umask"),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        self.updates = [self.join(1, 1), self.join(2, 2)]
        self.count = 3
        self.admin = True
        self.webhook = False
        self.public = False

    def join(self, slot, uid, topic=4, chat=-1, **fields):
        m = {
            "chat": {"id": chat, "type": "supergroup"},
            "message_thread_id": topic,
            "is_topic_message": True,
            "from": {"id": uid, "first_name": "Demo"},
            "text": f"/join{slot}@DemoBot",
            "date": int(time.time()) + 5,
        }
        m.update(fields)
        return {"message": m}

    def api(self, method, **payload):
        if method == "getMe":
            return {"id": 9, "username": "DemoBot"}
        if method == "getWebhookInfo":
            return {"url": "active" if self.webhook else ""}
        if method == "getUpdates":
            if payload["offset"]:
                raise AssertionError("Unexpected second poll")
            return [dict(u, update_id=i) for i, u in enumerate(self.updates, 1)]
        if method == "getChatMemberCount":
            return self.count
        if method == "getChat":
            return {
                "title": "Test",
                "is_forum": True,
                "username": "public" if self.public else None,
            }
        if method == "getChatMember":
            return {
                "status": "administrator" if self.admin and payload["user_id"] == 9 else "member"
            }
        self.fail(method)

    def launch(self, consent="yes"):
        answers = iter(["", "Robin, Sam", "UTC", "", "n", consent])
        setup.run(lambda _: next(answers))
        return json.loads((self.folder / "settings.json").read_text())

    def test_multiple_invites_out_of_order(self):
        names = "Robin, Sam, Jay, Mia, Jon, Tom, Eva, Kim, Lia, Moe"
        self.updates = [self.join(i, i + 10) for i in reversed(range(1, 11))]
        self.count = 11
        answers = iter(["", names, "UTC", "", "n", "yes"])
        setup.run(lambda _: next(answers))
        cfg = json.loads((self.folder / "settings.json").read_text())
        self.assertEqual(cfg["member_ids"], list(range(11, 21)))

    def test_invite_requires_original_group_and_local_consent(self):
        cfg = self.launch()
        db = storage.open_household(self.folder, cfg, "DemoBot")
        shopping.add_items(db, "rice")
        db.commit()
        db.close()
        self.updates = [
            self.join(3, 7, topic=8),
            self.join(3, 6, chat=-2),
            self.join(3, 1),
            self.join(3, 3),
        ]
        self.count = 4
        answers = iter(["Jay", "no"])
        with self.assertRaises(SystemExit):
            setup.invite(lambda _: next(answers))
        self.assertEqual(json.loads((self.folder / "settings.json").read_text()), cfg)
        answers = iter(["Jay", "yes"])
        setup.invite(lambda _: next(answers))
        new = json.loads((self.folder / "settings.json").read_text())
        self.assertEqual(new["member_ids"], [1, 2, 3])
        self.assertEqual(new["labels"], ["Robin", "Sam", "Jay"])
        db = storage.open_household(self.folder, new, "DemoBot")
        self.assertEqual(storage.get(db, "family"), "1 2 3")
        self.assertEqual(storage.get(db, "offset"), "5")
        self.assertEqual(shopping.entries(db)[0][1], "rice")
        db.close()
        with self.assertRaises(ValueError):
            storage.open_household(self.folder, dict(new, member_ids=[2, 1, 3]), "DemoBot")
        with self.assertRaises(ValueError):
            storage.open_household(
                self.folder, dict(new, labels=["Jay", "Robin", "Sam"]), "DemoBot"
            )
        with self.assertRaises(ValueError):
            storage.open_household(self.folder, cfg, "DemoBot")

    def test_lock(self):
        with (
            setup.exclusive(self.folder),
            self.assertRaises(SystemExit),
            setup.exclusive(self.folder),
        ):
            self.fail("A second process acquired the lock")

    def test_setup_resume_and_skip_pairing_messages(self):
        cfg = self.launch()
        self.assertEqual(cfg["member_ids"], [1, 2])
        self.assertEqual(stat.S_IMODE((self.folder / "settings.json").stat().st_mode), 0o600)
        db = storage.open_household(self.folder, cfg, "DemoBot")
        self.assertEqual(storage.get(db, "offset"), "3")
        with db:
            storage.put(db, "offset", 42)
        db.close()
        db = storage.open_household(self.folder, cfg, "DemoBot")
        self.assertEqual(storage.get(db, "offset"), "42")
        db.close()
        with self.assertRaises(ValueError):
            storage.open_household(self.folder, cfg, "DifferentBot")
        with self.assertRaises(SystemExit):
            self.launch()

    def test_wrong_topic_sender_and_old_messages(self):
        self.updates = [
            self.join(1, 8, topic=8),
            self.join(1, 7, chat=-2),
            self.join(1, 9, date=0),
            self.join(1, 9, forward_origin={"type": "user"}),
            self.join(1, 9, sender_chat={"type": "supergroup"}),
            self.join(1, 9, **{"from": {"id": 9, "is_bot": True}}),
            self.join(1, 9, text="/join1@OtherBot"),
            self.join(2, 2),
            self.join(1, 2),
            self.join(1, 1),
        ]
        self.assertEqual(self.launch()["member_ids"], [1, 2])

    def test_invalid_names_timezone_and_limits(self):
        answers = iter(
            [
                "One,one",
                "Robin,Sam",
                "Unknown/Zone",
                "UTC",
                "",
                "y",
                "-5",
                "12.5",
                "900",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        )
        cfg = setup.questionnaire(lambda _: next(answers))
        self.assertEqual(cfg["monthly_limits_rub"], {"Dining": 900})
        self.assertEqual(cfg["labels"], ["Robin", "Sam"])

    def test_no_write_without_approval(self):
        with self.assertRaises(SystemExit):
            self.launch("no")
        self.assertFalse(self.folder.exists())

    def test_refuse_external_members_public_group_webhook_and_missing_bot_rights(self):
        for key, bad in (("public", True), ("webhook", True), ("count", 4), ("admin", False)):
            with self.subTest(key=key), patch.object(self, key, bad), self.assertRaises(SystemExit):
                self.launch()
            self.assertFalse(self.folder.exists())

    def test_preserve_existing_settings(self):
        cfg = self.launch()
        with self.assertRaises(FileExistsError):
            setup.save(dict(cfg, labels=["Alex", "Lee"]), self.folder)
        self.assertEqual(json.loads((self.folder / "settings.json").read_text()), cfg)

    def test_docs_examples_offline(self):
        with patch("elay_home.telegram.api.transport", side_effect=AssertionError):
            cards = list(demo.example_cards())
        self.assertGreaterEqual(len(cards), 10)
        for example, (answer, _) in cards:
            self.assertIn(example["contains"], answer)


if __name__ == "__main__":
    unittest.main()
