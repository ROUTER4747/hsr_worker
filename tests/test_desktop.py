"""Flutter bridge tests without phone input, game launch or user data."""

import base64
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from desktop import Desktop, config, info
from farm import FarmPlan
from ledger import Ledger
from planner import CATALOG, Settings, Target
from routine import Halt, Plan
from vision import WORLD


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.app = Desktop(self.home)
        self.app.live = True
        self.emit = patch("desktop.emit")
        self.output = self.emit.start()
        self.addCleanup(self.emit.stop)
        self.quick = {"mode": "all", "id": 1217, "team": 1, "count": 1}
        self.start = {
            "op": "run",
            "action": "collect",
            "tasks": ["mail", "assign"],
            "monthly": True,
            "close": False,
        }

    def pop(self):
        kind, args = self.app.pending.get_nowait()
        self.assertEqual(kind, "routine")
        return args[0]

    def test_existing_plan_and_save(self):
        cfg = Settings((Target(1217, 3, 6, 2),), 120, 240, 0, "queue")
        cfg.save(self.home / "farm.json")
        self.assertEqual(info(self.home, True)["quick"]["team"], 2)
        self.app.command({"op": "save", "config": self.quick})
        self.assertEqual(info(self.home, True)["quick"]["team"], 1)
        self.assertEqual(Settings.load(self.home / "farm.json"), cfg)
        self.assertTrue(self.app.pending.empty())

    def test_free_plan(self):
        self.app.command(self.start)
        p = self.pop()
        self.assertIs(type(p), Plan)
        self.assertEqual(p.tasks, ("mail", "assign"))
        self.assertFalse(self.app.farming)

    def test_check_does_not_authorize_collection(self):
        self.app.command({**self.start, "action": "check", "config": self.quick})
        p = self.pop()
        self.assertIsInstance(p, FarmPlan)
        self.assertEqual(p.tasks, ("assign", "daily", "energy"))
        self.assertFalse(p.collect)
        self.assertFalse(self.app.farming)

    def test_paid_dispatch_and_stop(self):
        self.app.command({**self.start, "config": self.quick})
        self.assertTrue(self.app.farming)
        self.assertEqual(self.pop().config, Settings.single(1217, 1))
        with self.assertRaises(Halt):
            self.app.command(self.start)
        for op in ("pause", "after", "stop"):
            self.app.command({"op": op})
        self.assertTrue(self.app.stop.is_set())
        self.assertTrue(self.app.after_batch.is_set())
        self.assertFalse(self.app.pause.is_set())

    def test_no_payment_during_uncertainty(self):
        with Ledger(self.home) as ledger:
            q = ledger.quote(Settings.single(1217, 1), "test", 120, 0)
            ledger.reserve(q, q.batches[0], 120, 0)
        with self.assertRaises(Halt):
            self.app.command({**self.start, "config": self.quick})
        self.assertTrue(self.app.pending.empty())

    def test_only_selected(self):
        queue = {
            "mode": "queue",
            "day": 240,
            "session": 120,
            "keep": 0,
            "targets": [{"id": 1217, "count": 3}, {"id": 1030, "count": 1}],
        }
        self.app.command({**self.start, "config": queue, "only": 1030})
        self.assertEqual([x.id for x in self.pop().config.targets], [1030])
        self.assertEqual(len(Settings.load(self.home / "farm.json").targets), 2)
        self.assertEqual(config(queue).targets[0].difficulty, 6)

    def test_unknown_action_does_not_authorize_start(self):
        with self.assertRaises(ValueError):
            self.app.command({**self.start, "action": "farm"})
        self.assertTrue(self.app.pending.empty())

    def test_frame_and_stale_gesture(self):
        self.app.latest = (
            time.monotonic(),
            Image.new("RGB", (1280, 720)),
            WORLD,
            "Мир",
            7,
            20,
        )
        self.app.frame()
        data = self.output.call_args.kwargs
        self.assertEqual(
            Image.open(io.BytesIO(base64.b64decode(data["image"]))).size, (1280, 720)
        )
        self.assertTrue(data["world"])
        with self.assertRaises(Halt):
            self.app.command(
                {
                    "op": "gesture",
                    "ts": time.monotonic() - 1,
                    "a": [0, 0],
                    "b": [0, 0],
                    "duration": 0.1,
                }
            )
        self.assertTrue(self.app.pending.empty())

    def test_archive(self):
        reports = self.home / "Reports"
        reports.mkdir()
        (reports / "1.txt").write_text("Тест")
        (reports / "link.txt").symlink_to(reports / "1.txt")
        self.app.reports()
        self.assertEqual(list(self.app.paths), ["1.txt"])
        self.app.command({"op": "read", "file": "1.txt"})
        self.output.assert_called_with("report", text="Тест", file="1.txt")

    def test_catalog_matches_game(self):
        ui = Path(__file__).resolve().parents[1] / "ui/assets"
        rows = json.loads((ui / "catalog.json").read_text())
        self.assertEqual(len(rows), len(CATALOG))
        for row, d in zip(rows, CATALOG.values(), strict=True):
            self.assertEqual(
                [row[k] for k in ("id", "name", "kind", "place")],
                [d.id, d.name, d.kind, d.place],
            )

    def test_close_releases_display(self):
        s = Mock()
        s.info = {"model": "demo", "android": "17"}
        s.read.side_effect = RuntimeError("Остановлено")
        with patch("session_worker.Session") as factory:
            factory.return_value.__enter__.return_value = s
            self.app.worker()
            factory.return_value.__exit__.assert_called_once()
            s.input.assert_not_called()
