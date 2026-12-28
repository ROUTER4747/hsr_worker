"""Currency Wars decisions against masked mobile captures and simulated delays."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
from test_currency import view
from test_weekly import screen

from currency import Match, Move
from match_state import Monitor, Observation, Pending
from routine import Halt
from weekly import WeeklyPlan, WeeklyRoutine, WeeklyView

PLAY = WeeklyPlan(action="resume")


def worker():
    job = WeeklyRoutine(Mock(age=0), PLAY, note=lambda _: None)
    job.match = Match()
    job.stop.wait = Mock(return_value=False)
    return job


class Economy(unittest.TestCase):
    def test_delayed_card_and_transient_ocr(self):
        a, b = view("shop2"), view("bought")
        job = worker()
        buy = a.decide(PLAY, job.match)
        job.monitor.sent(a.observation, buy)
        self.assertFalse(job.monitor.pending.confirmed(replace(a.observation, gold=73)))
        job.frame = Mock(side_effect=[a, b, None, b, b])
        job.verify_economy()
        self.assertEqual(job.frame.call_count, 5)
        self.assertIsNone(job.monitor.pending)
        job.s.input.assert_not_called()

    def test_no_resend_or_false_receipt(self):
        a = view("shop2")
        job = worker()
        job.frame = Mock(return_value=a)
        job.wait = Mock(return_value=a)
        job.clock = Mock(side_effect=iter(i * 0.5 for i in range(100)))
        self.assertFalse(job.run())
        self.assertIn("Повтор отключён", job.problem)
        self.assertEqual(job.match.purchases, 0)
        self.assertEqual(job.s.input.call_count, 1)
        with tempfile.TemporaryDirectory() as d:
            job.monitor.save(d, job.problem)
            events = json.loads((Path(d) / "events.json").read_text())
            self.assertTrue(events["unverified"])
            self.assertEqual(events["events"][0]["state"]["gold"], 74)
            image = cv2.imread(str(Path(d) / "1.jpg"))
            self.assertEqual(image[15:120, 800:1100].max(), 0)

    def test_refresh(self):
        a, b = view("c064-step"), view("c065-step")
        pending = Pending(a.decide(PLAY), a.observation)
        self.assertTrue(pending.confirmed(b.observation))
        self.assertFalse(pending.confirmed(a.observation))
        self.assertFalse(pending.confirmed(replace(b.observation, stage="3-2")))

    def test_free_counter(self):
        a = view("free54")
        m = Match(bought={("2-1", i) for i in range(5)})
        step = a.market(m)
        self.assertEqual((step.kind, step.price), ("freeRefresh", 0))
        pending = Pending(step, a.observation)
        self.assertFalse(pending.confirmed(a.observation))
        self.assertFalse(pending.confirmed(replace(a.observation, free=4, gold=17)))
        self.assertTrue(pending.confirmed(replace(a.observation, free=4)))
        m.commit(step)
        self.assertFalse(m.refreshes)
        self.assertFalse(m.bought)
        m.free_rolls["2-1"] = 3
        m.bought.update(("2-1", i) for i in range(5))
        self.assertEqual(a.market(m).kind, "hide")

    def test_xp_and_level(self):
        a = view("xp26")
        p = Pending(a.decide(PLAY), a.observation)
        paid = replace(a.observation, gold=53)
        self.assertFalse(p.confirmed(paid))
        self.assertTrue(p.confirmed(replace(paid, xp=(30, 36))))
        self.assertTrue(p.confirmed(replace(paid, level=7)))
        self.assertFalse(p.confirmed(replace(paid, xp=(30, 48))))

    def test_sale(self):
        a, b, c = view("stuck59"), view("detail59"), view("after59")
        m = Match()
        m.commit(a.decide(PLAY, m))
        pending = Pending(b.decide(PLAY, m), b.observation)
        self.assertEqual(pending.step.balance, 32)
        self.assertFalse(pending.confirmed(a.observation))
        self.assertFalse(pending.confirmed(replace(c.observation, gold=32)))
        self.assertTrue(pending.confirmed(c.observation))


class Recovery(unittest.TestCase):
    def test_moved_cards(self):
        for name, y, x in [("stuck57", 100, 995), ("stuck58", 116, 1051)]:
            frame = view(name).rgb
            frame[y:370] = np.roll(frame[y:370], (14, 26), axis=(0, 1))
            v = WeeklyView(frame)
            self.assertEqual(v.decide(PLAY).x, x + 26)
            self.assertIsNone(v.decide(WeeklyPlan()))

    def test_shifted_button_only_with_title(self):
        a = screen("boss", "next")
        step = a.decide(PLAY)
        x, y = a.target(step, PLAY, None)
        for page in (a, screen("next")):
            rgb = page.rgb.copy()
            rgb[610:] = np.roll(rgb[610:], (18, 24), axis=(0, 1))
            self.assertEqual(
                WeeklyView(rgb).target(step, PLAY, None),
                (x + 24, y + 18) if page is a else None,
            )

    def test_unresponsive_drag(self):
        a = view("stuck63")
        job = worker()
        job.frame = Mock(return_value=a)
        step = a.decide(PLAY, job.match)
        self.assertFalse(job.verify_deployment(step))
        self.assertNotEqual(a.decide(PLAY, job.match), step)
        self.assertEqual(job.s.drag.call_count, 1)
        self.assertFalse(job.match.sold_stages)

    def test_bounded_loot(self):
        a = view("field55")
        a.__dict__["drops"] = [(918, 147), (925, 152)]
        m = Match()
        for row in (144, 152):
            step = a.collect_drops(m)
            self.assertEqual(step.y, row)
            self.assertLessEqual(step.end[0], 1048)
            m.commit(step)
        self.assertIsNone(a.collect_drops(m))
        self.assertIsNone(view("full56").collect_drops(Match()))

    def test_cycle(self):
        monitor = Monitor()
        state = Observation("Подготовка", "2-3", 44)
        a, b = Move("a", kind="hide"), Move("b", kind="shop")
        for step in (a, b, a, b, a):
            monitor.sent(state, step)
        self.assertFalse(monitor.cycle(replace(state, gold=42), b))
        self.assertTrue(monitor.cycle(state, b))
        for step in (a, b, a, b, a):
            monitor.sent(state, step)
        with self.assertRaises(Halt):
            monitor.cycle(state, b)


class BenchRewards(unittest.TestCase):
    def test_box_verify_card_and_exclude_other_buttons(self):
        a = view("placed63")
        m = Match(active=True)
        action = a.decide(PLAY, m)
        self.assertEqual((action.kind, a.target(action, PLAY, m)), ("box", (205, 632)))
        self.assertIsNone(a.decide(WeeklyPlan(), m))
        changed = a.rgb.copy()
        changed[553:609, 171:239] = 0
        self.assertIsNone(WeeklyView(changed).target(action, PLAY, m))
        m.commit(action)
        self.assertEqual(a.decide(PLAY, m).x, 309)
        self.assertNotEqual(view("stuck59").decide(PLAY, m).kind, "box")

    def test_weapon_box_single_free_choice(self):
        a = view("basic_box")
        step = a.decide(PLAY)
        self.assertEqual(
            (step.kind, step.x, step.key), ("boxChoice", 817, ("luckystar",))
        )
        self.assertIsNone(a.decide(WeeklyPlan()))
        for x, y, r, b in [
            (580, 12, 811, 48),
            (612, 47, 784, 80),
            (280, 298, 389, 319),
            (788, 130, 860, 206),
        ]:
            image = a.rgb.copy()
            image[y:b, x:r] = 0
            self.assertIsNone(WeeklyView(image).decide(PLAY))

    def test_inventory_expands_left(self):
        v = view("expanded")
        self.assertLess(v.tray_right, 990)
        self.assertFalse(v.drops)
        a = view("field55")
        a.__dict__["tray_right"] = v.tray_right
        self.assertTrue(a.drops)
        self.assertTrue(all(x < v.tray_right for x, _ in a.drops))
        self.assertLess(a.collect_drops(Match()).end[0], v.tray_right)

    def test_jitter_never_reuses_sweep(self):
        a = view("field55")
        a.__dict__["drops"] = [(850, 166)]
        m = Match()
        m.moves.update(
            (a.field.stage, "loot", (845, y), (1048, y)) for y in (144, 152, 160, 168)
        )
        move = a.collect_drops(m)
        self.assertTrue(move is None or move.y not in (144, 152, 160, 168))
