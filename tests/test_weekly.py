"""Partial, anonymous English 720p mobile captures. No device input."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from desktop import Desktop, info
from dungeons import VICTORY, FarmView
from ornaments import ARENA, OE
from planner import CATALOG, Batch, Target
from routine import Halt
from weekly import PATTERNS, WeeklyPlan, WeeklyView


def frame(k):
    if not (Path(__file__).parent / "frames").is_dir():
        raise unittest.SkipTest("Optional local game captures")
    return cv2.imread(str(Path(__file__).parent / "frames" / ("v05_" + k + ".png")))[
        :, :, ::-1
    ].copy()


def screen(*keys):
    rgb = np.zeros((720, 1280, 3), np.uint8)
    for k in keys:
        im, _, (x, y, r, b) = PATTERNS[k]
        rgb[y:b, x:r] = im[:, :, None]
    return WeeklyView(rgb)


class TestOrnament(unittest.TestCase):
    def test_select(self):
        v = FarmView(frame("orn"))
        self.assertEqual(v.entry(CATALOG[370]), (1072, 328))
        self.assertIsNone(v.entry(CATALOG[230]))
        v = FarmView(frame("olist"))
        self.assertTrue(v.enabled(2))
        self.assertFalse(v.enabled(1))

    def test_cost(self):
        t = Target(370, 2, 5, 2)
        for k, n in (("lastprep", 1), ("otwo", 2)):
            v = FarmView(frame(k))
            self.assertEqual(v.page, OE)
            self.assertEqual(v.oe_cost, 40 * n)
            self.assertTrue(v.oe_start(Batch(t, n), 91, 606))
            self.assertIsNone(v.oe_start(Batch(t, n), 90, 606))
            self.assertFalse(v.oe_ready(t, 3 - n, 606))
            self.assertFalse(v.oe_ready(t, n, 605))
            v.immersifiers = 1
            self.assertFalse(v.oe_ready(t, n, 606))
        with self.assertRaises(ValueError):
            Target(370, support="Luocha")

    def test_no_save_or_refill(self):
        for x, y, r, b in (
            (110, 621, 431, 677),
            (1188, 501, 1259, 550),
            (1010, 10, 1171, 64),
            (945, 499, 1170, 545),
        ):
            a = frame("lastprep")
            a[y:b, x:r] = 0
            self.assertIsNone(FarmView(a).oe_start(Batch(Target(370), 1), 91, 606))

    def test_single_victory(self):
        self.assertEqual(FarmView(frame("engage2")).page, ARENA)
        v = FarmView(frame("res5"))
        self.assertEqual(v.page, VICTORY)
        self.assertTrue(v.oe_result(1, 91))
        self.assertFalse(v.oe_result(1, None))
        self.assertFalse(v.oe_result(2, 91))


class TestWeekly(unittest.TestCase):
    def test_open_never_plays(self):
        plan = WeeklyPlan()
        self.assertIsNone(
            screen("rank", "match", "speed", "iron", "one", "bottom").decide(plan)
        )
        for k in ("cwi", "cw3", "dom2", "sub4"):
            self.assertIsNone(WeeklyView(frame(k)).decide(plan))
        self.assertIsNone(
            screen("match", "speed", "iron", "one", "bottom").decide(
                WeeklyPlan(action="play")
            )
        )
        self.assertEqual(
            screen("rank", "match", "speed", "iron", "one", "bottom")
            .decide(WeeklyPlan(action="play"))
            .x,
            1081,
        )

    def test_bench(self):
        p = WeeklyPlan(action="resume")
        for k, end in (("cwi", (489, 265)), ("cf9", (789, 265)), ("cw3", ())):
            a = WeeklyView(frame(k))
            self.assertEqual(a.decide(p).end, end)
            self.assertIsNone(a.decide(WeeklyPlan(mode="simulated", action="resume")))

    def test_paths(self):
        plan = WeeklyPlan(mode="simulated", action="resume")
        for k, x in (
            ("suteam", 0),
            ("suall", 1050),
            ("supath", 871),
            ("suhunt", 1095),
            ("dom2", 246),
            ("dom3b", 1065),
            ("dom5", 639),
            ("sub4", 1095),
        ):
            with self.subTest(k=k):
                a = WeeklyView(frame(k))
                self.assertEqual(a.decide(plan).x, x)
                self.assertIsNone(a.decide(WeeklyPlan(mode="simulated")))
        a = frame("dom2")
        a[55:190, 44:178] = 0
        self.assertIsNone(WeeklyView(a).decide(plan))

    def test_free_only(self):
        with self.assertRaises(ValueError):
            WeeklyPlan(collect=True)
        with self.assertRaises(ValueError):
            WeeklyPlan(action="farm")
        with tempfile.TemporaryDirectory() as d, patch("desktop.emit"):
            home = Path(d)
            app = Desktop(home)
            self.assertNotIn("power", info(home))
            with self.assertRaises(Halt):
                app.command({"op": "weekly", "action": "resume", "mode": "currency"})
            app.live = True
            app.command({"op": "weekly", "action": "open", "mode": "currency"})
            _, (plan,) = app.pending.get_nowait()
            self.assertEqual(plan, WeeklyPlan())
            self.assertFalse(app.farming)


class TestNavigationRecovery(unittest.TestCase):
    def test_translated_next(self):
        p = WeeklyPlan(action="resume")
        a = screen("boss", "next")
        step = a.decide(p)
        self.assertEqual(step.anchor, "next")
        x, y = a.target(step, p, None)
        for dx, dy in ((1, -1), (9, 10), (-10, -8)):
            b = WeeklyView(
                cv2.warpAffine(a.rgb, np.float32([[1, 0, dx], [0, 1, dy]]), (1280, 720))
            )
            self.assertEqual(b.target(step, p, None), (x + dx, y + dy))
        self.assertIsNone(screen("next").target(step, p, None))
        self.assertIsNone(screen("boss").target(step, p, None))
        self.assertIsNone(WeeklyView(a.rgb // 2).target(step, p, None))

    def test_repeat_only_navigation(self):
        from unittest.mock import Mock

        from weekly import WeeklyRoutine

        for frame, repeats in (
            (screen("boss", "next"), 2),
            (screen("rank", "match", "speed", "iron", "one", "bottom"), 0),
        ):
            stop = Mock()
            stop.is_set.return_value = False
            stop.wait.return_value = False
            s = Mock(age=0)
            job = WeeklyRoutine(
                s, WeeklyPlan(action="play"), stop=stop, note=lambda _: None
            )
            job.frame = Mock(return_value=frame)
            job.wait = Mock(return_value=frame)
            job.clock = Mock(side_effect=iter(i * 0.5 for i in range(300)))
            self.assertFalse(job.run())
            self.assertEqual(s.input.call_count, 1)
            self.assertEqual(s.drag.call_count, repeats)
