"""Offline-only checks for single-destination farming."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from ledger import Ledger
from planner import CATALOG, Settings, Target, Usage, schedule
from routine import Halt


class QuickFarmPlan(unittest.TestCase):
    def test_spend_all_regular_power(self):
        for ident in (1030, 1031, 1129, 1217, 370):
            cfg = Settings.single(ident, 1)
            d = CATALOG[ident]
            for power in range(301):
                batches = schedule(cfg, Usage(540, ((ident, 54),)), power, 500)
                self.assertEqual(sum(b.cost for b in batches), power - power % d.price)
                self.assertTrue(
                    all(
                        b.target.id == ident and 1 <= b.count <= d.maximum
                        for b in batches
                    )
                )

    def test_splits(self):
        for ident, expected in [
            (1030, [24, 6]),
            (1031, [24, 6]),
            (1129, [8, 2]),
            (1217, [6, 1]),
            (370, [6, 1]),
        ]:
            cfg = Settings.single(ident, 1)
            self.assertEqual(
                [b.count for b in schedule(cfg, Usage(), 300, 500)], expected
            )

    def test_quick_independent_of_finished_queue(self):
        cfg = Settings.single(1217, 1)
        usage = Usage(120, ((1217, 3),))
        old = Settings((Target(1217, 3),), 120, 240, 0, "queue")
        self.assertFalse(schedule(old, usage, 116, 500))
        self.assertEqual([b.count for b in schedule(cfg, usage, 116, 500)], [2])
        self.assertFalse(schedule(cfg, usage, 39, 0))

    def test_limit_per_run(self):
        cfg = Settings.single(1217, 12, 2)
        for power, cost in [(300, 80), (60, 40), (30, 0)]:
            self.assertEqual(
                sum(b.cost for b in schedule(cfg, Usage(), power, 500)), cost
            )
        for invalid in [True, 0, 8]:
            with self.assertRaises(ValueError):
                Settings.single(1217, 1, invalid)

    def test_maximum_in_all_modes(self):
        levels = {"gold": 5, "red": 6, "shade": 4, "cave": 6, "ornament": 5}
        for d in CATALOG.values():
            for cfg in (
                Settings.single(d.id, 2),
                Settings((Target(d.id, 1, 1),)),
                Settings.single(d.id, 2, 1),
            ):
                self.assertEqual(cfg.targets[0].difficulty, levels[d.kind])

    def test_reject_inconsistent_plan(self):
        cfg = Settings.single(1217, 1)
        for fields in [
            {"session": 120},
            {"keep": 10},
            {"targets": ()},
            {"targets": (Target(1217, 1),)},
        ]:
            with self.assertRaises(ValueError):
                replace(cfg, **fields)

    def test_saved_quick_does_not_replace_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            queue = Path(folder) / "farm.json"
            quick = Path(folder) / "quick-farm.json"
            with patch("planner.QUICK_CONFIG", quick), patch("planner.CONFIG", queue):
                old = Settings((Target(1217, 3, 6, 2),), 120, 240, 5, "queue")
                old.save()
                raw = json.loads(queue.read_text())
                raw["targets"][0]["difficulty"] = 1
                queue.write_text(json.dumps(raw))
                before = queue.read_bytes()
                for cfg in (Settings.single(1030, 1), Settings.single(1217, 1, 2)):
                    cfg.save()
                    self.assertEqual(cfg, Settings.load(quick))
                    self.assertEqual(old, Settings.load(queue))
                    self.assertEqual(queue.read_bytes(), before)

    def test_reservations_cannot_exceed_initial_quote(self):
        with tempfile.TemporaryDirectory() as folder, Ledger(Path(folder)) as book:
            q = book.quote(Settings.single(1217, 1), "profile", 300, 500)
            first, second = q.batches
            key = book.reserve(q, first, 300, 500)
            with self.assertRaises(Halt):
                book.reserve(q, second, 60, 500)
            book.settle(key, 61)
            with self.assertRaises(Halt):
                book.reserve(q, second, 39, 500)
            book.settle(book.reserve(q, second, 61, 500), 21)
            self.assertEqual(book.last_balance()[0], 21)
            self.assertEqual(book.usage("profile", q.day).spent, 280)
            with self.assertRaises(Halt):
                book.reserve(q, second, 61, 500)
            book.remember_balance("other", 295)
            self.assertEqual(book.last_balance()[0], 21)
            book.remember_balance("profile", 25)
            self.assertEqual(book.last_balance()[0], 25)
            book.unbind()
            self.assertIsNone(book.last_balance())
