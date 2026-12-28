"""Profile, agreement and achievement regressions without live account data."""

import unittest
from unittest.mock import Mock

import numpy as np
from test_routine import Device, fixture, job

from accounts import next_row, visible_rows
from bridge import PACKAGE
from consent import PROTOCOL, accept_notice, consent_target, sdk_status
from desktop import make_plan
from profiles import GroupPlan
from routine import READY, Halt
from screens import ACH, ACH_RESULTS, View
from vision import TEMPLATES


class TestAccountSelection(unittest.TestCase):
    def test_variable_and_scrolled_rows(self):
        rgb = np.zeros((720, 1280, 3), np.uint8)
        rng = np.random.default_rng(15)
        seen = []
        for y in [400, 497, 594]:
            icon = TEMPLATES["AC_ROW"][0]
            rgb[y - 22 : y - 22 + icon.shape[0], 378:433] = icon[:, :, None]
            label = rng.integers(0, 255, (36, 345, 3), dtype=np.uint8)
            rgb[y - 18 : y + 18, 467:812] = label
            self.assertEqual(next_row(rgb, seen)[0], y)
            seen.append(label)
        self.assertEqual(len(visible_rows(rgb)), 3)
        self.assertIsNone(next_row(rgb, seen))
        rgb[576:612, 467:812] = rng.integers(0, 255, (36, 345, 3), dtype=np.uint8)
        self.assertEqual(next_row(rgb, seen)[0], 594)

    def test_pair_is_rewards_only(self):
        data = {
            "action": "collect",
            "tasks": ["achievements"],
            "monthly": False,
            "close": False,
            "allAccounts": True,
        }
        self.assertIsInstance(make_plan(data), GroupPlan)
        with self.assertRaises(Halt):
            make_plan(data, object())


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
