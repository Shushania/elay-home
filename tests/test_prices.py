"""Simulated Telegram updates and a local fake Packwise process."""

import json
import os
import subprocess
from unittest.mock import patch

from elay_home import storage
from elay_home.chat import prices
from elay_home.household import shopping
from tests.support import HouseholdTestCase


@patch.dict(os.environ, {"ELAY_PACKWISE_DIR": "/example/packwise", "ELAY_PACKWISE_CATALOG": "demo"})
@patch("elay_home.chat.prices.subprocess.run")
class PricesTest(HouseholdTestCase):
    def test_explicit_query_and_no_other_data(self, run):
        run.return_value.stdout = b'{"version":1,"text":"Demo prices"}'
        self.send("Buy private item")
        self.assertIn("/price", self.send("/help"))
        run.assert_not_called()
        before = shopping.entries(self.db)
        query = "Молоко 2,5% 2 л\nЯйца 20 шт."
        self.assertEqual(self.send("/price@demo\n" + query), "Demo prices")
        self.assertEqual(before, shopping.entries(self.db))
        run.assert_called_once()
        args, kwargs = run.call_args
        self.assertEqual(json.loads(kwargs["input"]), {"version": 1, "query": query})
        self.assertEqual(kwargs["env"], {})
        self.assertEqual(args[0][-1], "--demo")
        self.assertNotIn(query, args[0])
        self.assertEqual(kwargs["timeout"], 3)

    def test_off_by_default(self, run):
        with patch.dict(os.environ, {"ELAY_PACKWISE_DIR": ""}):
            self.assertNotIn("/price", self.send("/help"))
            self.assertIn("Packwise is off", self.send("/price eggs"))
        run.assert_not_called()

    def test_access_checks(self, run):
        self.assertIsNone(self.send("/price@another eggs"))
        self.assertIsNone(self.send("/price eggs", user=3))
        self.assertIsNone(self.send("/price eggs", message_thread_id=8))
        self.count = 4
        self.assertIsNone(self.send("/price eggs"))
        self.count = 3
        with self.db:
            storage.set_features(self.db, 1, ["tasks"])
        self.assertNotIn("/price", self.send("/help"))
        self.assertIn("feature is off", self.send("/price eggs"))
        run.assert_not_called()

    def test_failures_are_safe(self, run):
        for bad in [b"oops", b"[]", b'{"version":2,"text":"bad"}', b'{"version":1,"text":0}']:
            run.return_value.stdout = bad
            self.assertEqual(self.send("/price eggs"), prices.UNAVAILABLE)
        for error in (OSError(), subprocess.TimeoutExpired("bridge", 3)):
            run.side_effect = error
            self.assertEqual(self.send("/price eggs"), prices.UNAVAILABLE)
        self.assertIn("eggs", self.send("Buy eggs"))

    def test_catalog_mode(self, run):
        run.return_value.stdout = b'{"version":1,"text":"Prices"}'
        with patch.dict(os.environ, {"ELAY_PACKWISE_CATALOG": "/opt/catalog.json"}):
            self.assertEqual(self.send("/price milk"), "Prices")
            self.assertEqual(run.call_args.args[0][-2:], ["--catalog", "/opt/catalog.json"])
        with patch.dict(os.environ, {"ELAY_PACKWISE_CATALOG": "relative"}):
            self.assertEqual(self.send("/price milk"), prices.UNAVAILABLE)
        self.assertIn("1200", self.send("/price " + "x" * 1201))
        run.assert_called_once()
