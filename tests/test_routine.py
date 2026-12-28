"""Regression tests. Synthetic frames and simulated input only."""

import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np

from routes import LINKS, next_link
from routine import Halt, Plan, Routine, save_report
from screens import (
    ASSIGN,
    DAILY,
    EVENTS,
    INDEX,
    MAIL,
    MENU,
    PASS,
    RECEIPT,
    SERVER,
    START,
    SUPPLY,
    UNKNOWN,
    WORLD,
    View,
    power,
)
from vision import TEMPLATES


def fixture(*names):
    rgb = np.zeros((720, 1280, 3), np.uint8)
    for name in names:
        pic, _, (x, y, r, b) = TEMPLATES[name]
        rgb[y:b, x:r] = pic[:, :, None]
    return rgb


def paint_gold(rgb, key):
    _, _, (x, y, r, b) = TEMPLATES[key]
    line = rgb[y:b, x:r, 0].astype(float) / 255
    rgb[y:b, x:r] = np.clip(line[:, :, None] * [303, 234, 116], 0, 255).astype(np.uint8)


def daily():
    return fixture(
        "GUIDE_CHECK",
        "CLOSE",
        "DAILY_EN",
        "TRAIN_TAB",
        "CARD",
        *(f"ACTIVE_POINTS_{n}_LOCKED" for n in range(1, 6)),
    )


class Device:
    def __init__(self, *frames):
        self.frames = list(frames)
        self.seq = 0
        self.age = 0
        self.actions = []

    def read(self):
        self.seq += 1
        return self.frames[0]

    def input(self, action, x, y):
        self.actions.append((action, x, y))
        if len(self.frames) > 1:
            self.frames.pop(0)


def job(s, collect=False, tasks=()):
    stop = threading.Event()
    stop.wait = Mock(return_value=False)
    return Routine(s, Plan(collect, tasks), stop=stop, note=lambda m: None)


class TestGuideTabs(unittest.TestCase):
    def setUp(self):
        self.partial = fixture("GUIDE_CHECK", "CLOSE", "INDEX_EN")
        self.index = fixture("GUIDE_CHECK", "CLOSE", "INDEX_EN", "TO_TRAIN")
        self.day = daily()

    def playback(self, frames):
        # Keep Device.read's increasing frame sequence, including identical images.
        r = job(Device(self.day))
        stream = iter(frames)

        def read():
            r.s.seq += 1
            return next(stream)

        r.s.read = read
        return r

    def test_title_precedes_tab_then_recovers(self):
        old = View(self.partial)
        self.assertEqual(old.page, INDEX)
        self.assertFalse(old.point("TO_TRAIN", 0.83))
        frames = [self.partial, self.index, self.partial] + [self.index] * 4
        r = self.playback(frames + [self.day] * 4)
        r.guide = Mock(return_value=old)
        r.active = DAILY
        r.daily()
        self.assertEqual(r.s.actions, [("tap", 187, 114)])
        self.assertIn("0/500", r.summary())

    def test_auto_switch_during_loading_no_tap(self):
        r = job(Device(self.day))
        self.assertEqual(r.guide_tab(View(self.partial), DAILY).page, DAILY)
        self.assertFalse(r.s.actions)

    def test_missing_tab_never_taps(self):
        r = job(Device(self.partial))
        r.clock = Mock(side_effect=[0, 0, 1, 7])
        with self.assertRaises(Halt):
            r.guide_tab(View(self.partial), DAILY)
        self.assertFalse(r.s.actions)

    def test_flicker_on_final_check(self):
        r = self.playback(
            [self.index] * 2 + [self.partial] * 2 + [self.index] * 4 + [self.day] * 2
        )
        self.assertEqual(r.guide_tab(View(self.partial), DAILY).page, DAILY)
        self.assertEqual(r.s.actions, [("tap", 187, 114)])

    def test_missing_result_does_not_repeat_tap(self):
        r = job(Device(self.index))
        r.clock = Mock(side_effect=[0, 0, 1, 1, 1, 2, 2, 2, 3, 14])
        with self.assertRaises(Halt):
            r.guide_tab(View(self.index), DAILY)
        self.assertEqual(r.s.actions, [("tap", 187, 114)])

    def test_return_to_index(self):
        ready = fixture("GUIDE_CHECK", "CLOSE", "DAILY_EN", "TRAIN_TAB", "TO_INDEX")
        r = job(Device(ready, self.index))
        self.assertEqual(r.guide_tab(View(self.day), INDEX).page, INDEX)
        self.assertEqual(r.s.actions, [("tap", 278, 118)])


class TestScreens(unittest.TestCase):
    def test_server(self):
        a = fixture("LOGIN_CONFIRM.2", "START_EN", "EUROPE")
        self.assertEqual(View(a).page, START)
        a[560:610, 510:760] = 0
        self.assertEqual(View(a).page, SERVER)
        r = job(Device(a), True)
        self.assertFalse(r.run())
        self.assertIn("Europe", r.problem)
        self.assertEqual(r.s.actions, [])

    def test_terms(self):
        r = job(Device(fixture("TOS_AGREE_CHECKBOX")), True)
        self.assertFalse(r.run())
        self.assertEqual(r.s.actions, [])
        self.assertIn("Terms", r.problem)

    def test_items_need_footer(self):
        self.assertNotEqual(View(fixture("ITEMS_EN", "GET_REWARD")).page, RECEIPT)
        self.assertEqual(View(fixture("ITEMS_EN", "GET_REWARD", "BLANK")).page, RECEIPT)

    def test_daily_stages_and_dark_overlay(self):
        im = daily()
        a = View(im)
        self.assertEqual(a.page, DAILY)
        self.assertEqual(a.activity, 0)
        self.assertIsNone(a.milestone())
        self.assertIsNone(a.card())
        paint_gold(im, "CARD")
        self.assertIsNotNone(View(im).card())
        self.assertEqual(View(im // 2).page, UNKNOWN)
        self.assertIsNone(View(im // 2).card())

    def test_partial_daily_is_unknown(self):
        a = View(
            fixture(
                "GUIDE_CHECK",
                "CLOSE",
                "DAILY_EN",
                "TRAIN_TAB",
                "ACTIVE_POINTS_1_LOCKED",
            )
        )
        self.assertIsNone(a.activity)

    def test_mail_button(self):
        im = fixture("MAIL_CHECK", "MAIL_EN", "CLOSE", "MAIL_ACTION", "MAIL_ALL")
        self.assertEqual(View(im).page, MAIL)
        self.assertIsNone(View(im).mail())
        paint_gold(im, "MAIL_ACTION")
        self.assertTrue(View(im).mail())
        self.assertIs(
            View(fixture("MAIL_CHECK", "MAIL_EN", "CLOSE", "CLAIM_ALL_DONE")).mail(),
            False,
        )

    def test_no_paid_pass(self):
        a = View(
            fixture(
                "BATTLE_PASS_CHECK",
                "PASS_TITLE",
                "PASS_REWARDS",
                "REWARDS_CHECK",
                "CLOSE",
                "REWARDS_CLAIM_ALL",
            )
        )
        self.assertEqual(a.page, PASS)
        self.assertIsNone(a.pass_claim())

    def test_energy_requires_two_reads(self):
        for x, y, expected in [
            ("300/300", "300 / 300", 300),
            ("300/300", "30/300", None),
            ("10/300", "10/300", 10),
            ("301/300", "301/300", None),
            ("602", "602", None),
        ]:
            with patch("screens.read_text", side_effect=[x, y]):
                self.assertEqual(power(None), expected)


class TestRoutine(unittest.TestCase):
    def test_login(self):
        d = Device(
            fixture("LOGIN_CONFIRM.2", "START_EN", "EUROPE"),
            fixture("LOGIN_CONFIRM", "TAP_EN"),
            fixture("MAIN_GOTO_MENU", "MAIN_GOTO_GUIDE", "MAIN_GOTO_ITEM"),
        )
        r = job(d)
        self.assertTrue(r.run())
        self.assertEqual(d.actions, [("tap", 645, 519), ("tap", 640, 663)])

    def test_subscription_blocks_review(self):
        d = Device(fixture("MONTHLY_CARD_REWARD"))
        self.assertEqual(View(d.read()).page, SUPPLY)
        r = job(d)
        self.assertFalse(r.run())
        self.assertEqual(d.actions, [])
        self.assertNotIn("Claimed", r.summary())

    def test_denies_review_claim(self):
        d = Device(daily())
        with self.assertRaises(Halt):
            job(d).tap(View(d.read()), lambda a: (225, 580), "Claim", reward=True)
        self.assertEqual(d.actions, [])

    def test_stop_prevents_tap(self):
        r = job(Device(daily()), True)
        r.note = lambda _: r.stop.set()
        with self.assertRaises(Halt):
            r.tap(View(daily()), lambda a: (225, 580), "Claim", reward=True)
        self.assertEqual(r.s.actions, [])

    def test_pause_until_stop(self):
        r = job(Device(daily()), True)
        r.pause.set()
        r.preview = lambda _: r.stop.set()
        with self.assertRaises(Halt):
            r.tap(View(daily()), lambda a: (225, 580), "Claim", reward=True)
        self.assertEqual(r.s.actions, [])

    def test_moved_target_cancels(self):
        r = job(Device(daily()), True)
        targets = Mock(side_effect=[(225, 580), (480, 580)])
        with self.assertRaises(Halt):
            r.tap(View(daily()), targets, "Claim", reward=True)
        self.assertEqual(r.s.actions, [])

    def test_dry_and_repeat(self):
        im = daily()
        paint_gold(im, "CARD")
        r = job(Device(im))
        r.guide = Mock(return_value=View(im))
        r.active = DAILY
        r.daily()
        self.assertEqual(r.s.actions, [])
        self.assertIn("Ready to claim", r.summary())
        d = Device(daily())
        r = job(d, True)
        r.guide = Mock(return_value=View(d.read()))
        r.active = DAILY
        r.daily()
        self.assertEqual(d.actions, [])
        self.assertNotIn("Stages received", r.summary())

    def test_lost_confirmation_no_retry(self):
        im = daily()
        paint_gold(im, "CARD")
        r = job(Device(im), True)
        r.guide = Mock(return_value=View(im))
        r.active = DAILY
        r.clock = Mock(side_effect=(0, 0, 0, 0, 0, 0, 0, 10, 20, 30, 40))
        with self.assertRaises(Halt):
            r.daily()
        self.assertEqual(len(r.s.actions), 1)
        self.assertIn("not confirmed", r.summary())

    def test_stale_and_duplicate_frames(self):
        s = Device(daily())
        r = job(s)
        s.age = 501
        self.assertIsNone(r.frame())
        s.age = 10
        self.assertEqual(r.frame().page, DAILY)
        s.seq -= 1
        self.assertIsNone(r.frame())

    def test_transport_failure(self):
        s = Device(daily())
        s.read = Mock(side_effect=ConnectionError())
        r = job(s)
        with self.assertRaises(ConnectionError):
            r.run()
        self.assertIn("Session interrupted", r.summary())
        self.assertEqual(s.actions, [])

    def test_report(self):
        with TemporaryDirectory() as dirname:
            file = save_report("Mail · no investment", Path(dirname))
            self.assertEqual(file.read_text(), "Mail · no investment\n")
            if os.name != "nt":
                self.assertEqual(file.stat().st_mode & 0o777, 0o600)


class TestRoutes(unittest.TestCase):
    def setUp(self):
        self.world = fixture("MAIN_GOTO_MENU", "MAIN_GOTO_GUIDE", "MAIN_GOTO_ITEM")
        self.menu = fixture(
            "MENU_CHECK",
            "MENU_TO_PROFILE",
            "MENU_GOTO_MAIL",
            "MENU_GOTO_ASSIGNMENT",
            "CLOSE",
        )
        self.receipt = fixture("GET_REWARD", "ITEMS_EN", "BLANK")
        self.mail = fixture("MAIL_CHECK", "MAIL_EN", "CLOSE", "MAIL_ACTION", "MAIL_ALL")
        paint_gold(self.mail, "MAIL_ACTION")
        self.empty = fixture("MAIL_CHECK", "MAIL_EN", "CLOSE", "CLAIM_ALL_DONE")

    def test_menu_shortcuts_and_fallback(self):
        for goal, key in [(EVENTS, "MENU_EVENTS_EN"), (PASS, "MENU_PASS_EN")]:
            self.assertEqual(next_link(MENU, (goal,)).key, key)
            self.assertEqual(
                next_link(MENU, (goal,), unavailable=(key,)).destination, WORLD
            )
        self.assertEqual(next_link(DAILY, (INDEX,)).key, "TO_INDEX")
        self.assertEqual(next_link(ASSIGN, (MAIL,)).destination, MENU)
        self.assertIsNone(next_link(INDEX, (INDEX,)))
        for start in LINKS:
            for goal in LINKS:
                seen = set()
                page = start
                while page != goal:
                    self.assertNotIn(page, seen)
                    seen.add(page)
                    page = next_link(page, (goal,)).destination

    def test_mail_to_assignment_without_world(self):
        assign = fixture(
            "ASSIGNMENT_CHECK",
            "ASSIGN_EN",
            "HOURLY",
            "ASSIGN_RUNNING",
            "CLOSE",
            "ASSIGN_EMPTY",
        )
        d = Device(
            self.world, self.menu, self.empty, self.menu, assign, self.menu, self.world
        )
        r = job(d, False, ("mail", "assign"))
        self.assertTrue(r.run(), r.summary())
        self.assertEqual(len(d.actions), 6)
        self.assertEqual(
            d.actions[3], ("tap", *View(self.menu).point("MENU_GOTO_ASSIGNMENT", 0.88))
        )

    def test_replan_if_game_closed_menu(self):
        d = Device(self.empty, self.world, self.menu)
        self.assertEqual(job(d).navigate(MENU).page, MENU)
        self.assertEqual(len(d.actions), 2)

    def test_direct_events_and_return_to_menu(self):
        menu = fixture(
            "MENU_CHECK", "MENU_TO_PROFILE", "MENU_GOTO_MAIL", "CLOSE", "MENU_EVENTS_EN"
        )
        events = fixture("EVENT_CHECK", "EVENTS_EN", "CLOSE")
        d = Device(menu, events, menu, self.world)
        r = job(d)
        self.assertEqual(r.navigate(EVENTS).page, EVENTS)
        self.assertEqual(r.home().page, WORLD)
        self.assertEqual(len(d.actions), 3)
        self.assertEqual(d.actions[0], ("tap", 849, 424))

    def test_daily_then_index_without_detour(self):
        day = daily()
        button, _, (x, y, right, bottom) = TEMPLATES["TO_INDEX"]
        day[y:bottom, x:right] = button[:, :, None]
        index = fixture("GUIDE_CHECK", "CLOSE", "INDEX_EN", "ENERGY", "TO_TRAIN")
        d = Device(self.world, day, index, self.world)
        r = job(d, False, ("daily", "energy"))
        self.assertTrue(r.run(), r.summary())
        self.assertEqual(len(d.actions), 3)
        self.assertEqual(d.actions[1], ("tap", 278, 118))

    def test_mail_claim_and_return(self):
        d = Device(
            self.world,
            self.menu,
            self.mail,
            self.receipt,
            self.empty,
            self.menu,
            self.world,
        )
        r = job(d, True, ("mail",))
        with patch("routine.receipt_text", return_value="Credit × 20"):
            self.assertTrue(r.run(), r.summary())
        self.assertEqual(len(d.actions), 6)
        self.assertEqual(r.receipts, ["Mail · Credit × 20"])
        self.assertEqual(r.results["Mail"], "Claimed")
        self.assertFalse(r.pending)

    def test_mail_no_repeat(self):
        for take, frame in ((False, self.mail), (True, self.empty)):
            d = Device(self.world, self.menu, frame, self.menu, self.world)
            r = job(d, take, ("mail",))
            self.assertTrue(r.run(), r.summary())
            self.assertEqual(len(d.actions), 4)
            self.assertFalse(r.receipts)
            self.assertNotIn("Claimed", r.summary())

    def test_assign_auto_continues(self):
        base = ("ASSIGNMENT_CHECK", "ASSIGN_EN", "HOURLY", "ASSIGN_RUNNING", "CLOSE")
        claim = fixture(*base, "ASSIGN_CLAIM")
        paint_gold(claim, "ASSIGN_CLAIM")
        d = Device(
            self.world,
            self.menu,
            claim,
            self.receipt,
            fixture(*base, "ASSIGN_EMPTY"),
            self.menu,
            self.world,
        )
        r = job(d, True, ("assign",))
        with patch("routine.receipt_text", return_value=""):
            self.assertTrue(r.run(), r.summary())
        self.assertIn("continue", r.summary())
        self.assertEqual(len(d.actions), 6)
        self.assertEqual(d.actions[2], ("tap", 1017, 633))

    def test_seven_days(self):
        im = fixture("CALENDAR", "AHA", "DAYS", "CLOSE")
        patch_img, _, (x, y, r, b) = TEMPLATES["CLAIMED"]
        for day in range(7):
            dx = round(day * 142.2)
            im[y:b, x + dx : r + dx] = patch_img[:, :, None]
        view = View(im)
        self.assertEqual(view.days(), tuple(range(1, 8)))
        self.assertIsNone(view.calendar_claim())

    def test_local_ocr(self):
        from ocr import recognize

        im = fixture("MAIL_ACTION")
        label, score = recognize(im[646:671, 333:423])
        self.assertGreater(score, 0.88)
        self.assertEqual(label.replace(" ", ""), "ClaimAll")


def bp_frame(name):
    if not (Path(__file__).parent / "frames").is_dir():
        raise unittest.SkipTest("Optional local game captures")
    import cv2

    return cv2.cvtColor(
        cv2.imread(str(Path(__file__).parent / "frames" / ("bp" + name + ".png"))),
        cv2.COLOR_BGR2RGB,
    )


class TestPassRewards(unittest.TestCase):
    def test_animation(self):
        for name in ("Ready", "Glow"):
            self.assertEqual(View(bp_frame(name)).pass_claim(), (871, 670))
        self.assertIs(View(bp_frame("Empty")).pass_claim(), False)

    def test_exclude_upgrade_and_unloaded(self):
        for area in [(1010, 640, 1238, 707), (152, 232, 248, 303)]:
            x, y, r, b = area
            im = bp_frame("Ready")
            im[y:b, x:r] = 0
            self.assertIsNone(View(im).pass_claim())
        with patch("screens.read_text", return_value="PurchaseLevel"):
            self.assertIsNone(View(bp_frame("Ready")).pass_claim())

    def test_collect_real_receipt_once(self):
        frames = [bp_frame(k) for k in ("Ready", "XP", "Glow", "Receipt", "Empty")]
        world = fixture(
            "MAIN_GOTO_MENU",
            "MAIN_GOTO_GUIDE",
            "MAIN_GOTO_ITEM",
            "MAIN_GOTO_BATTLE_PASS",
        )
        d = Device(world, *frames, world)
        r = job(d, True, ("pass", "energy"))
        r.energy = Mock()
        self.assertTrue(r.run(), r.summary())
        r.energy.assert_called_once()
        self.assertEqual(
            d.actions,
            [
                ("tap", 874, 46),
                ("tap", 59, 220),
                ("tap", 57, 125),
                ("tap", 871, 670),
                ("tap", 635, 569),
                ("tap", 1232, 37),
            ],
        )
        self.assertIn("Levels · claimed", r.summary())
        self.assertIn("Traveler's Guide × 6, Credit × 50000", r.summary())

    def test_read_only(self):
        d = Device(bp_frame("Glow"))
        _, state = job(d).pass_section(PASS, "Levels")
        self.assertEqual(state, "Ready to claim")
        self.assertFalse(d.actions)

    def test_retry_only_before_input(self):
        ready = bp_frame("Glow")
        blank = bp_frame("Empty")
        d = Device(ready, bp_frame("Receipt"), blank)
        r = job(d, True)
        frames = iter([ready] * 4 + [blank] * 2)

        def read():
            d.seq += 1
            return next(frames, d.frames[0])

        d.read = read
        _, state = r.pass_section(PASS, "Levels")
        self.assertEqual(state, "Claimed")
        self.assertEqual(d.actions, [("tap", 871, 670), ("tap", 635, 569)])

    def test_skip_missing_free_tier_and_continue(self):
        ready = bp_frame("Glow")
        ready[640:, 1000:] = 0
        world = fixture(
            "MAIN_GOTO_MENU",
            "MAIN_GOTO_GUIDE",
            "MAIN_GOTO_ITEM",
            "MAIN_GOTO_BATTLE_PASS",
        )
        d = Device(world, ready, bp_frame("XP"), ready, world)
        r = job(d, True, ("pass", "energy"))
        r.energy = Mock()
        self.assertTrue(r.run(), r.summary())
        r.energy.assert_called_once()
        self.assertIn("Levels · missed", r.summary())
        self.assertEqual(
            d.actions,
            [("tap", 874, 46), ("tap", 59, 220), ("tap", 57, 125), ("tap", 1232, 37)],
        )

    def test_one_claim_only_on_unknown_result(self):
        d = Device(bp_frame("Glow"))
        r = job(d, True)
        with self.assertRaises(Halt):
            r.pass_section(PASS, "Levels")
        self.assertEqual(d.actions, [("tap", 871, 670)])
        self.assertTrue(r.pending)


class TestDecemberRewards(unittest.TestCase):
    @staticmethod
    def frame(key):
        import cv2

        if not (Path(__file__).parent / "frames").is_dir():
            raise unittest.SkipTest("Optional local game captures")
        path = Path(__file__).parent / "frames" / (key + ".png")
        return cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)

    def test_odyssey_direct_and_already_claimed(self):
        d = Device(*(self.frame(k) for k in ("events52", "receipt52", "after52")))
        j = job(d, True)
        j.calendar()
        j.calendar()
        self.assertEqual(d.actions[0], ("tap", 822, 409))
        self.assertEqual(len(d.actions), 2)
        self.assertEqual(View(d.read()).days(), (1, 2))

    def test_support_summary(self):
        d = Device(*(self.frame(k) for k in ("prof52", "credit52", "creditb52")))
        j = job(d, True)
        j.support()
        j.support()
        self.assertEqual(len(d.actions), 2)
        self.assertIn("Support · 4000 loan", j.receipts)

    def test_reserve_and_challenge(self):
        from dungeons import FarmView
        from planner import Target

        v = FarmView(self.frame("prep1881"))
        self.assertEqual((v.balance, v.reserve_balance), (300, 1881))
        self.assertTrue(v.prepared(Target(1209, 7, 6), 6))
        self.assertTrue(v.point("challenge", 0.91))
