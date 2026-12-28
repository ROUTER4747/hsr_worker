import io
import json
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from desktop import Desktop
from vision import LOGIN, WORLD
from weekly import WeeklyPlan


class SupportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Desktop(Path(tmp.name))
        self.app.live = self.app.busy = True
        self.app.last_plan = WeeklyPlan(action="play")
        self.app.pause.set()
        self.img = Image.new("RGB", (1280, 720), "white")

    def archive(self):
        with patch("desktop.emit") as emit, patch("desktop.reveal") as reveal:
            self.app.command({"op": "diagnostics"})
            emit.assert_called_once()
            self.assertEqual(emit.call_args.args[0], "diagnosticSaved")
            path = Path(reveal.call_args.args[0])
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent, self.app.home / "Exports")
            return zipfile.ZipFile(path)

    def test_busy(self):
        self.app.history = [
            "UID: 123456789",
            "abc@example.com",
            "/Users/name/test",
            r"C:\Users\Example\PrivateFile",
            "Step",
        ]
        self.app.latest = (time.monotonic(), self.img, WORLD, WORLD, 5, 12)
        with self.archive() as f:
            raw = f.read("diagnostics.json").decode()
            for s in ["123456789", "abc@example.com", "/Users/", "PrivateFile"]:
                self.assertNotIn(s, raw)
            data = json.loads(raw)
            self.assertTrue(data["session"]["paused"])
            self.assertEqual(data["screen"]["sequence"], 5)
            self.assertEqual(data["plan"]["action"], "play")
            self.assertEqual(data["events"][-1], "Step")
            masked = Image.open(io.BytesIO(f.read("screen.jpg")))
            self.assertLess(max(masked.getpixel((60, 680))), 60)
            self.assertEqual(self.img.getpixel((60, 680)), (255, 255, 255))
        self.assertTrue(self.app.busy)
        self.assertFalse(self.app.stop.is_set())

    def test_no_login_or_unknown(self):
        for scene in [LOGIN, "Unknown", "Profile", "menu", "Mail"]:
            self.app.latest = (time.monotonic(), self.img, scene, scene, 4, 2)
            with self.archive() as f:
                self.assertEqual(f.namelist(), ["diagnostics.json"])

    def test_end(self):
        self.app.latest = (time.monotonic(), self.img, WORLD, WORLD, 10, 0)
        with patch("desktop.emit"), patch.object(self.app, "sync"):
            self.app.event("end", None)
        with self.archive() as f:
            data = json.loads(f.read("diagnostics.json"))
            self.assertFalse(data["session"]["live"])
            self.assertEqual(data["screen"]["sequence"], 10)
