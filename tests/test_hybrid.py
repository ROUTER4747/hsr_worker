import threading
import unittest
from unittest.mock import Mock, patch

import numpy as np

from bridge import PACKAGE, Session, playable
from checks import dual, tour
from vision import GUIDE, TEMPLATES, UNKNOWN, WORLD, classify, measure, next_step


def fixture(*names):
    rgb = np.zeros((720, 1280, 3), np.uint8)
    for name in names:
        pixels, _, (x, y, r, b) = TEMPLATES[name]
        rgb[y:b, x:r, :] = pixels[:, :, None]
    return rgb


class TestHybrid(unittest.TestCase):
    def test_world(self):
        im = fixture("MAIN_GOTO_GUIDE", "MAIN_GOTO_ITEM", "MAIN_GOTO_MENU")
        self.assertEqual(classify(measure(im)), WORLD)
        self.assertEqual(next_step(measure(im), WORLD), (1012, 46))

    def test_guide(self):
        scores = measure(fixture("GUIDE_CHECK", "GUIDE_CLOSE"))
        self.assertEqual(classify(scores), GUIDE)
        with self.assertRaises(RuntimeError):
            next_step(scores, WORLD)

    def test_unknown(self):
        for frame in [fixture(), fixture("GUIDE_CLOSE"), fixture("MAIN_GOTO_GUIDE")]:
            self.assertEqual(classify(measure(frame)), UNKNOWN)
            with self.assertRaises(RuntimeError):
                next_step(measure(frame), UNKNOWN)

    def test_size(self):
        with self.assertRaises(ValueError):
            measure(np.zeros((100, 100, 3), np.uint8))

    def test_display(self):
        state = {
            "power": {"interactive": True, "keyguard_locked": False},
            "watchdog": {
                "package": PACKAGE,
                "target_display_id": 4,
                "task": {"display_id": 4, "visible": True},
            },
        }
        self.assertTrue(playable(state, 4))
        self.assertFalse(playable(state, 0))
        self.assertFalse(playable(state, 3))
        state["power"]["keyguard_locked"] = True
        self.assertFalse(playable(state, 4))

    def test_primary(self):
        s = Session()
        s.display = 0
        with self.assertRaises(ValueError):
            s.input("tap", 640, 360)

    def test_stopped(self):
        s = Mock()
        stop = threading.Event()
        stop.set()
        with self.assertRaises(RuntimeError):
            tour(s, stop)
        s.input.assert_not_called()

    def test_interrupted(self):
        s = Mock()
        s.input.side_effect = [0, ConnectionError()]
        with patch("checks.verify"), self.assertRaises(ConnectionError):
            dual(s, threading.Event())
        s.release.assert_called_once()

    def test_denies_stale_frame(self):
        session = Session()
        session.display = 8
        session.ask = Mock(
            return_value={
                "power": {"interactive": True, "keyguard_locked": False},
                "watchdog": {
                    "package": PACKAGE,
                    "target_display_id": 8,
                    "task": {"display_id": 8, "visible": True},
                },
                "frame": {"age_ms": 2000},
            }
        )
        with self.assertRaises(RuntimeError):
            session.input("tap", 800, 160)
        session.ask.assert_called_once_with("status")

    def test_cancel_before_start(self):
        stop = threading.Event()
        stop.set()
        with patch("bridge.usb") as detect:
            with self.assertRaises(RuntimeError):
                Session().open(stop=stop)
            detect.assert_not_called()

    def test_no_input_when_scene_changes(self):
        s = Mock()
        s.age = 0
        with (
            patch(
                "checks.verify",
                return_value=measure(fixture("GUIDE_CHECK", "GUIDE_CLOSE")),
            ),
            self.assertRaises(RuntimeError),
        ):
            tour(s, threading.Event(), rounds=1)
        s.input.assert_not_called()

    def test_mask(self):
        from PIL import Image

        from main import snapshot

        sample = Image.new("RGB", (1280, 720), "white")
        hidden = snapshot(sample)
        for p in [(110, 670), (1030, 690), (900, 70)]:
            self.assertNotEqual(hidden.getpixel(p), sample.getpixel(p))
        self.assertEqual(hidden.getpixel((600, 350)), sample.getpixel((600, 350)))
