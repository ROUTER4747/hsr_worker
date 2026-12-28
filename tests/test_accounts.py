"""Profile, agreement and achievement regressions without live account data."""

import unittest
from unittest.mock import Mock

import numpy as np
from test_routine import Device, fixture, job

from accounts import PairPlan, PairRoutine, other_row
from bridge import PACKAGE
from consent import PROTOCOL, accept_notice, consent_target, sdk_status
from desktop import make_plan
from routine import READY, Halt
from screens import ACH, ACH_RESULTS, View


class TestAccountSelection(unittest.TestCase):
    def test_other_row_requires_unique_match(self):
        rng = np.random.default_rng(12)
        rgb = rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8)
        patch = rgb[284:320, 467:812]
        self.assertIsNone(other_row(rgb))
        for y, other in ((400, 497), (497, 400)):
            frame = rgb.copy()
            frame[y - 18 : y + 18, 467:812] = patch
            self.assertEqual(other_row(frame), other)
            frame[other - 18 : other + 18, 467:812] = patch
            self.assertIsNone(other_row(frame))

    def test_pair_is_rewards_only(self):
        data = {
            "action": "collect",
            "tasks": ["achievements"],
            "monthly": False,
            "close": False,
            "pair": True,
        }
        self.assertIsInstance(make_plan(data), PairPlan)
        with self.assertRaises(Halt):
            make_plan(data, object())

    def test_reports_and_duplicate_guard(self):
        for second, ok in (("one", False), ("two", True)):
            worker = PairRoutine(Mock(), PairPlan(), note=Mock())
            worker.login = lambda worker=worker: worker.set("In game")
            worker.switch = lambda worker=worker: setattr(
                worker, "active", "Switch account"
            )
            worker.account_id = Mock(side_effect=["one", second])
            worker.run_tasks = Mock()
            self.assertEqual(worker.run(), ok)
            self.assertEqual(worker.run_tasks.call_count, 2 if ok else 1)
            self.assertEqual(worker.summary().count("Login  —  In game"), 2)
            self.assertIn("Profile 2", worker.summary())


def notice(checked=False):
    a = fixture("HSR_TERMS", "HSR_BOTH", "HSR_TOS", "HSR_PRIVACY", "HSR_ACCEPT")
    if checked:
        for y in (313, 358, 403):
            a[y - 8 : y + 8, 222:238] = [250, 190, 96]
    a[475, 965] = [250, 190, 96] if checked else [210] * 3
    return a


class TestAgreement(unittest.TestCase):
    def setUp(self):
        self.s = Mock(display=5)
        self.s.ask.return_value = {
            "power": {"interactive": True, "keyguard_locked": False},
            "watchdog": {
                "package": PACKAGE,
                "target_display_id": 5,
                "sdk_window": PROTOCOL,
                "task": {"display_id": 5, "top_activity": PROTOCOL, "visible": True},
            },
        }

    def test_never_implicit_or_on_primary_display(self):
        with self.assertRaises(Halt):
            accept_notice(job(self.s, True))
        self.s.adb.shell.assert_not_called()
        self.assertTrue(sdk_status(self.s, PROTOCOL))
        self.assertFalse(sdk_status(self.s, "other"))
        self.s.display = 0
        self.assertFalse(sdk_status(self.s, PROTOCOL))

    def test_checked_unchecked_and_ambiguous(self):
        self.assertEqual(consent_target(View(notice())), ("select", 230, 313))
        self.assertEqual(consent_target(View(notice(True))), ("accept", 855, 475))
        partial = notice(True)
        partial[395:411, 222:238] = 0
        self.assertIsNone(consent_target(View(partial)))
        self.assertIsNone(consent_target(View(fixture("HSR_TERMS"))))

    def test_explicit_once_and_no_taps_if_changed(self):
        r = job(self.s)
        r.accept_terms = True
        self.s.read.side_effect = [notice(), notice(True)]
        with self.assertRaises(Halt):
            accept_notice(r)
        self.s.adb.shell.assert_not_called()
        self.s.read.side_effect = [notice(), notice(), notice(True), notice(True)]
        accept_notice(r)
        self.assertEqual(
            [c.args[0] for c in self.s.adb.shell.call_args_list],
            ["input -d 5 tap 230 313", "input -d 5 tap 855 475"],
        )


class TestAchievements(unittest.TestCase):
    def test_claim_and_check(self):
        for collect in (True, False):
            r = job(Device(), collect, ("achievements",))
            r.active = "Achievements"
            view = View(fixture("CLOSE", "ACH_TITLE", "ACH_FOOT", "ACH_ALL"))
            self.assertEqual(view.page, ACH)
            view.yellow = Mock(return_value=True)
            results = View(fixture("ACH_RESULTS", "ACH_TOTAL", "ACH_OK"))
            self.assertEqual(results.page, ACH_RESULTS)
            r.navigate = Mock()
            r.tap = Mock()
            r.close_receipt = Mock()
            r.wait = Mock(side_effect=[view, results, Mock(), Mock()])
            r.achievements()
            self.assertEqual(r.results[r.active], "Claimed" if collect else READY)
            self.assertEqual(r.tap.call_count, 2 if collect else 0)
            self.assertEqual(r.close_receipt.call_count, int(collect))
