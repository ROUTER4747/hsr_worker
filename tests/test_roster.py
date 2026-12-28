"""Deterministic S2 lineup selection on English mobile frames."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
from test_currency import view

from currency import Match, Offer
from match_state import Monitor
from roster import Roster, match_face
from routine import Halt
from weekly import WeeklyPlan, WeeklyRoutine, WeeklyView


class RosterTests(unittest.TestCase):
    def test_full_field_and_boxes(self):
        a = view("placed63")
        self.assertEqual(
            a.roster.names[:8],
            (
                "TheHerta",
                "Fugue",
                "Boothill",
                "Robin",
                "Rappa",
                "BlackSwan",
                "Sparxie",
                "AventurineWaveflair",
            ),
        )
        self.assertEqual(
            a.roster.names[10:],
            ("", "", "", "Anaxa", "Boothill", "Sparkle", "Sparxie", "", "Firefly"),
        )
        self.assertEqual(a.roster.focus, "Firefly")
        self.assertIn("в запасе", a.observation.line())
        self.assertTrue(a.roster.protected(a.field.slots[-1]))
        self.assertIsNone(a.decide(WeeklyPlan()))
        self.assertEqual(
            match_face("bench", np.zeros((62, 62), np.uint8).tobytes()), ""
        )

    def test_no_guess_when_occluded(self):
        rgb = view("placed63").rgb.copy()
        rgb[548:645, 470:561] = 0
        rgb[548:645, 990:1080] = 0
        self.assertEqual(WeeklyView(rgb).roster.focus, "")
        self.assertEqual(view("shop2").store_team.focus, "")

    def test_shop_text_and_no_double_purchase(self):
        a = view("shop2")
        self.assertEqual(
            [o.name for o in a.offers],
            ["Sunday", "Sparkle", "Robin", "Pearl", "Guinaifen"],
        )
        m = Match()
        buy = a.market(m)
        self.assertIn("Pearl", buy.label)
        m.commit(buy)
        self.assertNotEqual(a.market(m), buy)

    def test_synergy_and_economy(self):
        a = view("free54")
        r = a.store_team
        self.assertEqual(r.focus, "Anaxa")
        card = Offer("Cerydra", 1, (247, 121), 0, False, True)
        self.assertEqual(r.buy((card,))[0], card)
        self.assertIsNone(r.buy((replace(card, cost=20),)))
        self.assertIsNone(r.buy((replace(card, name=""),)))
        self.assertIsNone(r.buy((replace(card, back=False),)))
        self.assertIsNone(replace(r, board=replace(r.board, gold=10)).buy((card,)))
        a.__dict__["offers"] = [card]
        self.assertIn("команда Anaxa", a.market(Match()).label)

    def test_role_and_focus(self):
        r = view("field55").roster
        self.assertEqual(r.focus_position, "на поле")
        self.assertTrue(r.protected(r.board.slots[1]))
        self.assertTrue(r.protected(r.board.slots[2]))
        self.assertGreater(r.gear_rank(r.board.slots[1]), r.gear_rank(r.board.slots[2]))
        names = ("Serval", "Jiaoqiu", "Hysilens") + ("",) * 16
        self.assertEqual(Roster(r.board, names).focus, "Serval")

    def test_sustain_when_free(self):
        r = view("shop62").store_team
        card = Offer("Bailu", 2, (247, 121), 0, False, True)
        self.assertIsNone(r.buy([card]))
        funded = replace(r, board=replace(r.board, gold=8))
        self.assertEqual(funded.buy([card]), (card, "защита отряда"))

    def test_position_and_no_duplicate(self):
        r = view("placed63").roster
        slots = list(r.board.slots)
        slots[2] = replace(slots[2], occupied=False, unit=None)
        vacancy = Roster(
            replace(r.board, used=7, slots=tuple(slots)),
            r.names[:2] + ("",) + r.names[3:],
        )
        a, b = vacancy.placement({}, set())
        self.assertEqual((vacancy.name(a), b.zone, b.index), ("Firefly", "front", 2))
        self.assertNotEqual(vacancy.placement({a: slots[0]}, set()), (a, b))
        self.assertNotEqual(vacancy.placement({}, {(a.point, "front")}), (a, b))
        self.assertIsNone(r.placement({}, set()))

    def test_lead_swap_no_equipped_victim(self):
        r = view("placed63").roster
        src, dest = r.lead_swap(set())
        self.assertEqual((r.name(src), r.name(dest)), ("Firefly", "Boothill"))
        self.assertIsNone(r.lead_swap({(src.point, dest.point)}))
        slots = list(r.board.slots)
        slots[2] = replace(dest, unit=replace(dest.unit, equipment=1))
        self.assertIsNone(
            replace(r, board=replace(r.board, slots=tuple(slots))).lead_swap(set())
        )

    def test_unconfirmed_swap_does_not_repeat(self):
        a = view("placed63")
        m = Match()
        move = a.board(m)
        self.assertEqual(move.key, ("Firefly",))
        job = WeeklyRoutine(
            Mock(age=0), WeeklyPlan(action="resume"), note=lambda _: None
        )
        job.match = m
        job.clock = Mock(side_effect=range(20))
        job.frame = Mock(return_value=a)
        job.stop.wait = Mock()
        with self.assertRaises(Halt):
            job.verify_lead(move)
        job.s.drag.assert_not_called()

    def test_ui_and_report(self):
        monitor = Monitor()
        events = []
        monitor.roster_signal = events.append
        m = Match(stage="2-3")
        v = view("placed63")
        for _ in range(2):
            monitor.observe(v, v.board(m))
        self.assertEqual(len(events), 1)
        self.assertIn("Firefly", events[0]["bench"])
        self.assertNotIn("Firefly", events[0]["front"])
        m.record_team(v.roster)
        self.assertIn("Firefly (в запасе)", " ".join(m.report()))
