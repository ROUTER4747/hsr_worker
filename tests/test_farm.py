"""No device or real account. Partial EN screen recordings plus upstream battle fixtures."""

import sqlite3
import tempfile
import threading
import unittest
from copy import copy
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np

from combat import difficulty_point, support_point
from dungeons import FIGHT, PREP, TEAM, VICTORY, FarmView
from farm import FarmPlan, FarmRoutine, server_minutes
from farm_ui import FarmEditor
from ledger import Ledger, exclusive, game_day
from planner import CATALOG, Batch, Settings, Target, Usage, schedule
from routine import Halt
from screens import INDEX, View, power
from vision import FARM_TEMPLATES, UNKNOWN

ROOT = Path(__file__).parent
M7A = ROOT.parent / "vendor/m7a/tests/fixtures"
GOLD = Target(1030, 12, 5, 2)
CAVE = Target(1217, 3, 6, 2)
SHADE = Target(1129, 3, 4, 2)
CFG = Settings((GOLD, CAVE), 120, 120)


def image(name, folder=ROOT / "frames"):
    if not (Path(__file__).parent / "frames").is_dir():
        raise unittest.SkipTest("Optional local game captures")
    return cv2.cvtColor(cv2.imread(str(folder / (name + ".png"))), cv2.COLOR_BGR2RGB)


def no_refill(name):
    rgb = image(name)
    target = FARM_TEMPLATES["quick_refill_off"][0]
    rgb[508:531, 1191:1242] = target[:, :, None]
    return rgb


def result():
    rgb = np.zeros((720, 1280, 3), np.uint8)
    for key in ["COMBAT_EXIT", "COMBAT_AGAIN"]:
        patch, _, (x, y, r, b) = FARM_TEMPLATES[key]
        rgb[y:b, x:r] = patch[:, :, None]
    cv2.putText(
        rgb,
        "Victory",
        (534, 173),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.8,
        (245, 207, 144),
        3,
        cv2.LINE_AA,
    )
    return rgb


class Planning(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(CATALOG), 96)
        self.assertEqual(
            {d.kind for d in CATALOG.values()},
            {"gold", "red", "shade", "cave", "ornament"},
        )
        self.assertEqual(len({(d.name, d.place) for d in CATALOG.values()}), 96)

    def test_empty(self):
        for cfg in [
            Settings(),
            replace(CFG, session=0),
            replace(CFG, day=0),
            replace(CFG, keep=300),
        ]:
            self.assertFalse(schedule(cfg, Usage(), 300, 0))

    def test_bad_values(self):
        for params in [
            {"session": True},
            {"keep": -1},
            {"mode": "other"},
            {"day": 999},
            {"targets": (GOLD, GOLD)},
        ]:
            with self.assertRaises(ValueError):
                replace(CFG, **params)
        for params in [
            {"id": 123456},
            {"difficulty": 0},
            {"team": 0},
            {"count": 0},
            {"count": False},
            {"count": 99},
        ]:
            with self.assertRaises(ValueError):
                replace(GOLD, **params)

    def test_short_batches_stop_at_500(self):
        self.assertEqual([b.cost for b in schedule(CFG, Usage(), 190, 0)], [30] * 4)
        self.assertEqual(schedule(CFG, Usage(), 190, 500), ())
        self.assertEqual(
            [b.cost for b in schedule(replace(CFG, mode="queue"), Usage(), 190, 500)],
            [120],
        )

    def test_partial_and_disabled(self):
        cfg = Settings(
            (replace(GOLD, enabled=False), SHADE, CAVE), 200, 210, 25, "queue"
        )
        result = schedule(cfg, Usage(40, ((1129, 1),)), 170, 300)
        self.assertEqual(result, (Batch(SHADE, 2), Batch(CAVE, 2)))

    def test_limits(self):
        cfg = Settings((replace(GOLD, count=29),), 300, 400, 0, "queue")
        self.assertEqual([b.count for b in schedule(cfg, Usage(), 299, 0)], [24, 5])
        self.assertEqual(sum(b.cost for b in schedule(cfg, Usage(340), 300, 0)), 60)

    def test_budget_invariants(self):
        for target in [GOLD, CAVE, SHADE]:
            for balance in range(0, 301, 7):
                for spent in range(0, 180, 13):
                    for mode in ("daily", "queue"):
                        cfg = Settings((target,), 150, 143, 22, mode)
                        batches = schedule(cfg, Usage(spent), balance, 200)
                        self.assertLessEqual(
                            sum(b.cost for b in batches),
                            max(0, min(143 - spent, 150, balance - 22)),
                        )
                        self.assertLessEqual(
                            sum(b.count for b in batches), target.count
                        )

    def test_config_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "farm.json"
            self.assertEqual(Settings.load(path), Settings())
            CFG.save(path)
            self.assertEqual(Settings.load(path), CFG)
            path.write_text("{")
            with self.assertRaises(ValueError):
                Settings.load(path)

    def test_boundary(self):
        dt = datetime(2026, 12, 13, 2, 59, tzinfo=UTC)
        self.assertEqual(game_day(dt), "2026-12-12")
        self.assertEqual(server_minutes(dt), 1)
        self.assertEqual(game_day(dt.replace(hour=3, minute=0)), "2026-12-13")


class Journal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.book = Ledger(self.path)
        self.addCleanup(self.book.db.close)
        self.q = self.book.quote(CFG, "user", 190, 100)
        self.b = self.q.batches[0]

    def test_restart_review(self):
        key = self.book.reserve(self.q, self.b, 190, 100)
        with Ledger(self.path) as other:
            self.assertEqual(other.usage("user", game_day()).spent, 30)
            with self.assertRaises(Halt):
                other.reserve(self.q, self.b, 190, 100)
            with self.assertRaises(Halt):
                other.unbind()
            other.acknowledge(key)
            self.assertEqual(other.quote(CFG, "user", 190, 100).total, 90)
            other.unbind()
            self.assertEqual(other.quote(CFG, "user", 190, 100).total, 90)

    def test_partial_or_mismatch(self):
        key = self.book.reserve(self.q, self.b, 190, 100)
        for end in (170, 190, 0, 159, 165):
            with self.assertRaises(Halt):
                self.book.settle(key, end)
        self.assertTrue(self.book.pending())
        self.book.settle(key, 161)
        self.assertFalse(self.book.pending())
        with self.assertRaises(Halt):
            self.book.settle(key, 161)

    def test_floor_limit_and_reordering(self):
        for amount, score, batch in [
            (29, 100, self.b),
            (190, 500, self.b),
            (190, 100, Batch(CAVE, 1)),
        ]:
            with self.assertRaises(Halt):
                self.book.reserve(self.q, batch, amount, score)
        self.assertFalse(self.book.pending())

    def test_new_day_or_account_blocked(self):
        with self.assertRaises(Halt):
            self.book.verify(self.q, "other")
        with self.assertRaises(Halt):
            self.book.reserve(replace(self.q, day="1999-12-31"), self.b, 190, 0)
        self.assertFalse(self.book.pending())

    def test_two_launches(self):
        with exclusive(self.path), self.assertRaises(Halt), exclusive(self.path):
            pass

    def test_run_total(self):
        for i, b in enumerate(self.q.batches):
            self.book.settle(
                self.book.reserve(self.q, b, 190 - 30 * i, 100), 160 - 30 * i
            )
        self.assertEqual(self.book.usage("user", game_day()).spent, 120)
        with self.assertRaises(Halt):
            self.book.reserve(self.q, self.b, 190, 100)
        self.assertFalse(self.book.quote(CFG, "user", 300, 0).batches)


class Frames(unittest.TestCase):
    def test_four_activities(self):
        for key, t in [
            ("gold", GOLD),
            ("red", Target(1031, 1, 6, 2)),
            ("shade", SHADE),
            ("cave", CAVE),
        ]:
            with self.subTest(key=key):
                v = FarmView(image(key + "03"))
                self.assertTrue(v.entry(t.dungeon))
                self.assertEqual(v.balance, 186)
                self.assertEqual(v.reserve_balance, 606)
                prep = FarmView(image(key + "prep03"))
                self.assertTrue(prep.prepared(t, 1, False))
                self.assertTrue(prep.refill)
                self.assertFalse(prep.prepared(t, 1))
                self.assertTrue(
                    difficulty_point(prep, replace(t, difficulty=t.difficulty - 1))
                )

    def test_golden_last_row(self):
        page = FarmView(image("gpage4"))
        self.assertEqual(page.entry(CATALOG[1003]), (1072, 572))
        self.assertIsNone(page.entry(CATALOG[1030]))

    def test_golden_wrapped_location(self):
        page = FarmView(image("gpage1"))
        self.assertEqual(page.entry(CATALOG[1027]), (1072, 458))
        self.assertIsNone(page.entry(CATALOG[1003]))

    def test_wrong_place_and_cost(self):
        raw = image("gold03")
        v = FarmView(raw)
        self.assertIsNone(v.entry(replace(GOLD.dungeon, place="Other")))
        raw[440:493, 862:943] = 0
        self.assertIsNone(FarmView(raw).entry(GOLD.dungeon))

    def test_index_meter_translation(self):
        v = FarmView(image("idx03"))
        self.assertEqual((v.balance, v.reserve_balance), (186, 606))

    def test_low_energy_after_cavern(self):
        # Actual Samsung counter strips before returning to the world and in the index.
        for name, strip, left, page, icon in (
            ("caveprep03", "power10", 852, PREP, 1037),
            ("idx03", "index10", 714, INDEX, 897),
        ):
            raw = image(name)
            raw[12:62, left:1168] = image(strip)
            v = FarmView(raw)
            self.assertEqual((v.page, v.balance, v.reserve_balance), (page, 10, 606))
            if page == INDEX:
                self.assertEqual(power(raw, icon), 10)
            else:
                self.assertFalse(v.prepared(CAVE, 1, False))
            # Remove the leading 1 and move both icons one more digit right.
            x = icon + 18
            raw[12:62, x - 184 : x + 12] = raw[12:62, x - 196 : x].copy()
            v = FarmView(raw)
            self.assertEqual((v.page, v.balance, v.reserve_balance), (page, 0, 606))
            if page == INDEX:
                self.assertEqual(power(raw, icon + 12), 0)
            raw[12:62, icon - 20 : icon + 32] = 0
            v = FarmView(raw)
            self.assertIsNone(v.balance)
            self.assertIsNone(v.reserve_balance)
            if page == PREP:
                self.assertNotEqual(v.page, PREP)

    def test_assignment_wrap(self):
        self.assertEqual(View(image("assign03")).assignments(), (1017, 633))

    def test_training(self):
        v = FarmView(image("training03"))
        self.assertEqual(v.reset_minutes, 970)
        self.assertEqual(v.activity, 0)

    def test_prices(self):
        for f, n, t in [
            ("price12_03", 12, GOLD),
            ("gold2_03", 2, GOLD),
            ("cave2_03", 2, CAVE),
        ]:
            v = FarmView(no_refill(f))
            self.assertTrue(v.prepared(t, n))
            self.assertFalse(v.prepared(t, 1))
            self.assertFalse(v.prepared(replace(t, difficulty=2), n))

    def test_unrecognized_toggle(self):
        a = image("goldprep03")
        a[504:535, 1190:1245] = 0
        v = FarmView(a)
        self.assertIsNone(v.refill)
        self.assertFalse(v.prepared(GOLD, 1, False))

    def test_team_and_support(self):
        v = FarmView(image("caveteam03"))
        self.assertEqual(v.page, TEAM)
        self.assertEqual(v.team, 2)
        self.assertIs(v.borrowed, False)
        v = FarmView(image("borrowfull03"))
        self.assertIsNotNone(support_point(v, "Phainon"))
        self.assertIsNone(support_point(v, "../guess"))

    def test_samsung_power_and_training_after_victory(self):
        v = FarmView(image("refilloff03"))
        self.assertTrue(v.prepared(GOLD, 1))
        self.assertEqual((v.balance, v.reserve_balance), (227, 606))
        self.assertIs(v.refill, False)
        training = FarmView(image("daily03"))
        self.assertEqual(training.activity, 200)
        self.assertEqual(
            training.training_counts,
            {"Расход энергии": (10, 120), "Побеждено противников": (5, 20)},
        )
        swapped = training.rgb.copy()
        swapped[258:380, 123:355], swapped[258:380, 376:608] = (
            training.rgb[258:380, 376:608],
            training.rgb[258:380, 123:355],
        )
        self.assertEqual(FarmView(swapped).training_counts, training.training_counts)
        swapped[258:300] = 0
        self.assertEqual(FarmView(swapped).training_counts, {})

    def test_cave_victory_count(self):
        v = FarmView(image("cave3won"))
        self.assertEqual(v.page, VICTORY)
        self.assertEqual(v.completed, 3)
        self.assertEqual(v.clear_time, "02:03")

    def test_samsung_win_count_and_time(self):
        raw = image("win03")
        win = FarmView(raw)
        self.assertEqual(win.page, VICTORY)
        self.assertEqual(win.completed, 1)
        self.assertEqual(win.clear_time, "00:17")
        raw[565:603] = 0
        self.assertIsNone(FarmView(raw).completed)

    def test_result(self):
        rgb = result()
        v = FarmView(rgb)
        self.assertEqual(v.page, VICTORY)
        rgb[72:245] = 0
        self.assertEqual(FarmView(rgb).page, UNKNOWN)

    def test_battle_hud(self):
        for kind in (
            "auto",
            "auto-animation",
            "manual",
            "off-action",
            "manual-special",
            "manual-special-pulse",
            "manual-support",
        ):
            v = FarmView(image(kind, M7A / "touch_auto_battle"))
            self.assertEqual(v.page, FIGHT)
            self.assertIs(v.auto, kind.startswith("auto"))

    def test_no_refill_screens(self):
        for path in (M7A / "touch_power").glob("*.png"):
            rgb = image(path.stem, path.parent)
            canvas = np.zeros((720, 1280, 3), np.uint8)
            h, w = rgb.shape[:2]
            canvas[: min(h, 720), : min(w, 1280)] = rgb[:720, :1280]
            self.assertNotIn(FarmView(canvas).page, (PREP, TEAM, VICTORY, FIGHT))


class Runner(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.session = SimpleNamespace(input=Mock(), age=2, seq=0)
        self.job = job = FarmRoutine(
            self.session,
            FarmPlan(True, ("assign", "daily", "energy"), config=CFG),
            folder=self.path,
            note=lambda m: None,
        )
        job.stop.wait = Mock(return_value=False)
        job.login = Mock()
        job.verified_europe = True
        job.profile = Mock(return_value="anon")
        job.assign = Mock()
        job.home = Mock()
        job.back_from_prep = Mock()
        job.verify_clock = Mock()
        job.observe = Mock()
        job.initial_reserve = 606

        def train():
            job.activity = 500 if job.actual else 100
            job.progress.append(job.activity)

        job.training = train
        job.read_balance = Mock(side_effect=[186, 156, 126, 96, 66])
        job.locate = Mock(return_value=FarmView(no_refill("goldprep03")))

        def start(q, b):
            job.key = job.book.reserve(q, b, 186 - job.actual, job.activity)

        job.start_batch = Mock(side_effect=start)

    def test_all_power_after_500_two_batches(self):
        job = self.job
        job.plan = replace(job.plan, config=Settings.single(1217, 1))
        job.read_balance = Mock(side_effect=[300, 60, 20])

        def start(q, b):
            job.key = job.book.reserve(q, b, 300 - job.actual, job.activity)

        job.start_batch = Mock(side_effect=start)
        self.assertTrue(job.run())
        self.assertEqual(
            [c.args[1].count for c in job.start_batch.call_args_list], [6, 1]
        )
        self.assertEqual(job.actual, 280)
        self.assertIn("Вся энергия", job.summary())

    def test_reduce_previous_count_to_one(self):
        cfg = Settings.single(1217, 1)
        job = self.job
        job.plan = replace(job.plan, config=cfg)
        old, final = FarmView(no_refill("cave2_03")), FarmView(no_refill("caveprep03"))
        old.balance = final.balance = 60
        batch = schedule(cfg, Usage(), 60, 500)[0]
        self.assertFalse(old.prepared(batch.target, 2))

        def tap(view, target, _):
            self.assertEqual(target(view), (847, 578))

        def wait(page, when, timeout):
            self.assertTrue(when(final))
            return final

        job.tap = Mock(side_effect=tap)
        job.wait = wait
        self.assertIs(job.configure(old, batch), final)
        job.tap.assert_called_once()
        job.tap.reset_mock()
        old.balance = 39
        with self.assertRaises(Halt):
            job.configure(old, batch)
        job.tap.assert_not_called()

    def test_maximum_required_for_battle(self):
        view = FarmView(no_refill("caveprep03"))
        view.difficulty = 5
        low = replace(CAVE, difficulty=5)
        self.assertFalse(view.prepared(low, 1))
        with self.assertRaises(Halt):
            self.job.configure(view, Batch(low, 1))
        self.session.input.assert_not_called()

    def test_stops_once_at_500(self):
        self.assertTrue(self.job.run())
        self.job.assign.assert_called_once()
        self.job.start_batch.assert_called_once()
        self.assertEqual(self.job.actual, 30)
        self.assertIn("500/500", self.job.summary())
        self.assertNotIn("anon", self.job.summary())

    def test_assignments_complete_training_without_battle(self):
        def finish_training():
            self.job.assign.assert_called_once()
            self.job.activity = 500
            self.job.progress.append(500)

        self.job.training = finish_training
        self.assertTrue(self.job.run())
        self.assertIsNone(self.job.approved)
        self.job.start_batch.assert_not_called()
        self.assertIn("Уже 500/500", self.job.summary())

    def test_full_inventory_does_not_repeat_or_advance(self):
        del self.job.observe
        unknown = FarmView(np.zeros((720, 1280, 3), np.uint8))
        self.job.frame = Mock(return_value=unknown)
        with (
            patch("combat.read_text", return_value="Relic inventory full"),
            patch.object(self.job, "clock", side_effect=range(200)),
        ):
            self.assertFalse(self.job.run())
        self.job.start_batch.assert_called_once()
        self.session.input.assert_not_called()
        self.assertIn("Инвентарь реликвий заполнен", self.job.problem)
        with Ledger(self.path) as book:
            self.assertTrue(book.pending())

    def test_shortfall_report_when_budget_exhausted(self):
        self.job.plan = replace(self.job.plan, config=replace(CFG, session=30))

        def train():
            self.job.activity = 100 if self.job.actual == 0 else 200
            self.job.progress.append(self.job.activity)

        self.job.training = train
        self.assertTrue(self.job.run())
        self.job.start_batch.assert_called_once()
        self.assertIn("До 500 осталось 300", self.job.summary())
        self.assertEqual(self.job.actual, 30)

    def test_gui_launch_has_no_dialog_even_from_idle(self):
        from main import App

        for live in (True, False):
            app = Mock(live=live, busy=False, closing=False, in_tools=False)
            app.flags = {}
            app.start = lambda plan, app=app: App.start(app, plan)
            with (
                patch("main.messagebox.askokcancel", side_effect=AssertionError),
                patch("main.threading.Thread"),
            ):
                App.farm_dispatch(app, CFG, True)
            app.queue_plan.assert_called_once()
            plan = app.queue_plan.call_args.args[0]
            self.assertTrue(plan.collect)
            self.assertEqual(plan.config, CFG)

    def test_preview_keeps_no_spending_on_both_launch_routes(self):
        from main import App

        for live in (True, False):
            app = Mock(live=live, busy=False, closing=False, in_tools=False)
            app.flags = {}
            app.start = lambda plan, app=app: App.start(app, plan)
            with (
                patch("main.messagebox.askokcancel", return_value=True),
                patch("main.threading.Thread"),
            ):
                App.farm_dispatch(app, CFG, False)
            self.assertFalse(app.queue_plan.call_args.args[0].collect)
            self.assertIsInstance(app.queue_plan.call_args.args[0], FarmPlan)

    def test_launch_uses_exact_queue_and_no_extra_dialog(self):
        j = self.job
        j.plan = replace(
            j.plan, config=Settings((replace(CAVE, team=1),), 120, 240, 0, "queue")
        )
        j.read_balance = Mock(side_effect=[186, 66])
        with patch("tkinter.messagebox.askokcancel", side_effect=AssertionError):
            self.assertTrue(j.run())
        self.assertEqual(j.actual, 120)
        j.start_batch.assert_called_once_with(
            j.approved, Batch(replace(CAVE, team=1), 3)
        )

    def test_cave_plan_team_one_reserves_full_series_once(self):
        j = self.job
        del j.start_batch
        j.book = Ledger(self.path)
        self.addCleanup(j.book.db.close)
        cfg = Settings((replace(CAVE, team=1),), 120, 240, 0, "queue")
        j.plan = replace(j.plan, config=cfg)
        j.approved = q = j.book.quote(cfg, "anon", 236, 200)
        j.account = "anon"
        j.identified = True
        j.activity = 200
        prep = FarmView(image("cave3x40"))
        team = FarmView(image("team01sword"))
        # Replay the last step after the attempt selector has reached 3.
        j.configure = Mock(return_value=prep)
        j.wait = Mock(side_effect=[prep, team, team])
        j.start_batch(q, q.batches[0])
        self.assertEqual(self.session.input.call_count, 2)
        self.assertEqual(self.session.input.call_args.args, ("tap", 1075, 657))
        self.assertEqual(j.book.pending()[0][2:], (1217, 3, 120, 236))
        with self.assertRaises(Halt):
            j.start_batch(q, q.batches[0])
        self.assertEqual(self.session.input.call_count, 2)

    def test_team_one_at_first_slot(self):
        v = FarmView(image("team01sword"))
        self.assertLess(v.s["TEAM_PREV"][0], 0.85)
        self.assertEqual(v.page, TEAM)
        self.assertEqual(v.team, 1)
        self.assertIs(v.borrowed, False)
        self.assertIs(self.job.select_team(v, replace(CAVE, team=1)), v)
        self.session.input.assert_not_called()

    def test_hidden_arrows_no_wrong_team(self):
        raw = image("team01sword")
        raw[286:400] = 0
        self.assertEqual(FarmView(raw).team_step(2), (510, 38))
        self.assertIsNone(FarmView(raw).team_step(3))
        raw[14:61, 480:540] = 0
        v = FarmView(raw)
        self.assertEqual(v.team, 1)
        with self.assertRaises(Halt):
            self.job.select_team(v, CAVE)
        self.session.input.assert_not_called()
        raw[5:78, 340:955] = 0
        self.assertNotEqual(FarmView(raw).page, TEAM)

    def test_team_number_fallback_requires_confirmed_switch(self):
        raw = image("team01sword")
        raw[286:400] = 0
        first = FarmView(raw)
        second = FarmView(image("caveteam03"))
        self.job.wait = Mock(side_effect=[first, second])
        self.assertEqual(self.job.select_team(first, CAVE).team, 2)
        self.session.input.assert_called_once_with("tap", 510, 38)

    def test_preview_has_no_combat_authority(self):
        self.job.plan = replace(self.job.plan, collect=False)
        self.job.inspect_targets = Mock()
        self.assertTrue(self.job.run())
        self.assertIsNone(self.job.approved)
        self.job.start_batch.assert_not_called()

    def test_after_series(self):
        j = self.job
        j.plan = replace(j.plan, config=Settings((GOLD, CAVE), 200, 200, 0, "queue"))
        j.after_batch = threading.Event()
        j.observe.side_effect = lambda _: j.after_batch.set()
        j.read_balance = Mock(side_effect=[186, 66])
        self.assertTrue(j.run())
        self.assertEqual(j.actual, 120)

    def test_no_start_if_reservation_fails(self):
        self.start_with_frames()
        self.job.book.reserve = Mock(side_effect=sqlite3.OperationalError("disk"))
        with self.assertRaises(sqlite3.OperationalError):
            self.job.start_batch(self.q, self.q.batches[0])
        self.assertEqual(self.session.input.call_count, 1)
        self.assertFalse(self.job.book.pending())

    def start_with_frames(self):
        j = self.job
        del j.start_batch
        j.book = Ledger(self.path)
        self.addCleanup(j.book.db.close)
        j.plan = replace(j.plan, config=replace(CFG, session=10))
        self.q = j.book.quote(j.plan.config, "anon", 186, 0)
        j.approved = self.q
        j.account = "anon"
        j.identified = True
        j.activity = 0
        prep = j.locate.return_value
        team = FarmView(image("caveteam03"))
        j.wait = Mock(side_effect=lambda page, **kw: prep if page == PREP else team)

    def test_energy_tick_during_team_check_updates_only_before_balance(self):
        self.start_with_frames()
        j = self.job
        j.verify_guide_identity()
        prep = j.locate.return_value
        fresh = copy(prep)
        fresh.balance = prep.balance + 1
        team = FarmView(image("caveteam03"))
        j.wait.side_effect = [fresh, fresh, fresh, team, team]
        j.start_batch(self.q, self.q.batches[0])
        self.assertEqual(j.book.pending()[0][4:], (10, fresh.balance))
        self.assertEqual(self.session.input.call_count, 2)
        j.profile.assert_called_once()
        self.assertIsNone(j.guide_identity)

    def test_pause_invalidates_verified_guide(self):
        self.start_with_frames()
        j = self.job
        j.verify_guide_identity()
        j.paused_seconds += 1
        with self.assertRaisesRegex(Halt, "паузы"):
            j.start_batch(self.q, self.q.batches[0])
        self.session.input.assert_not_called()
        self.assertFalse(j.book.pending())

    def test_changes_cannot_authorize_team(self):
        self.start_with_frames()
        j = self.job
        prep = j.locate.return_value
        for key, value in [
            ("balance", prep.balance + 2),
            ("balance", prep.balance - 1),
            ("reserve_balance", 605),
            ("attempts", 2),
            ("refill", True),
            ("price", 20),
        ]:
            bad = copy(prep)
            setattr(bad, key, value)

            def wait(page, when=None, timeout=None, bad=bad):
                if when:
                    self.assertFalse(when(bad))
                    raise Halt("Нестабильный экран")
                return bad

            j.wait.side_effect = wait
            with self.assertRaises(Halt):
                j.open_team(prep, self.q.batches[0])
            self.session.input.assert_not_called()
            self.assertFalse(j.book.pending())

    def test_never_retry_when_team_input_sent(self):
        self.start_with_frames()
        self.job.wait.side_effect = [self.job.locate.return_value, Halt("нет отряда")]
        with self.assertRaisesRegex(Halt, "нет отряда"):
            self.job.start_batch(self.q, self.q.batches[0])
        self.assertEqual(self.session.input.call_count, 1)
        self.assertFalse(self.job.book.pending())

    def test_plan_cannot_change_after_approval(self):
        self.start_with_frames()
        self.job.plan = replace(self.job.plan, config=CFG)
        with self.assertRaises(Halt):
            self.job.start_batch(self.q, self.q.batches[0])
        self.session.input.assert_not_called()
        self.assertFalse(self.job.book.pending())

    def test_no_stale_dispatch(self):
        editor = FarmEditor.__new__(FarmEditor)
        editor.index = Mock(return_value=0)
        editor.targets = [GOLD]
        editor.win = Mock()
        editor.dispatch = Mock()
        editor.candidate = Mock(return_value=replace(GOLD, count=1))
        with (
            patch("farm_ui.messagebox.showerror") as error,
            patch.object(Settings, "save") as save,
        ):
            editor.start(True)
            error.assert_called_once()
            save.assert_not_called()
        editor.dispatch.assert_not_called()
        editor.win.destroy.assert_not_called()

    def test_disconnect_after_start(self):
        self.start_with_frames()
        job = self.job

        def action(kind, x, y):
            if self.session.input.call_count == 2:
                self.assertEqual(job.book.pending()[0][4], 10)
                raise ConnectionError("USB")

        self.session.input.side_effect = action
        with self.assertRaises(ConnectionError):
            job.start_batch(self.q, self.q.batches[0])
        self.assertEqual(self.session.input.call_count, 2)
        self.assertTrue(job.book.pending())

    def test_no_execution_in_preview(self):
        self.start_with_frames()
        self.job.plan = replace(self.job.plan, collect=False)
        with self.assertRaises(Halt):
            self.job.start_batch(self.q, self.q.batches[0])
        self.session.input.assert_not_called()

    def test_changed_team_after_check(self):
        self.start_with_frames()
        original = self.job.wait.side_effect
        wrong = FarmView(image("caveteam03"))
        wrong.team = 4
        answers = iter([original(PREP), original(TEAM), wrong])
        self.job.wait.side_effect = lambda *a, **kw: next(answers)
        with self.assertRaises(Halt):
            self.job.start_batch(self.q, self.q.batches[0])
        self.assertFalse(self.job.book.pending())
        self.assertEqual(self.session.input.call_count, 1)

    def test_rejects_stale_schedule(self):
        del self.job.verify_clock
        for minutes in (None, 15, 1441):
            self.job.clock_sample = (minutes, 0) if minutes else None
            with self.assertRaises(Halt):
                self.job.verify_clock()

    def test_result_count_mismatch_halts_without_tap(self):
        j = self.job
        del j.observe
        auto = FarmView(image("battleTrue03"))
        win = FarmView(image("win03"))
        j.frame = Mock(side_effect=[auto] * 2 + [win] * 20)
        with (
            patch.object(j, "clock", side_effect=range(100)),
            self.assertRaisesRegex(Halt, "Число прохождений"),
        ):
            j.observe(3)
        self.session.input.assert_not_called()

    def test_samsung_end_to_end_from_fight(self):
        j = self.job
        del j.observe
        j.plan = replace(j.plan, config=Settings((replace(GOLD, count=1),), 10, 10))
        auto = FarmView(image("battleTrue03"))
        win = FarmView(image("win03"))
        prep = FarmView(image("refilloff03"))
        j.read_balance = Mock(side_effect=[236, 227])
        j.frame = Mock(side_effect=[auto] * 2 + [win] * 2)
        j.wait = Mock(side_effect=[win, prep])

        def reserve(q, b):
            j.key = j.book.reserve(q, b, 236, 100)

        j.start_batch.side_effect = reserve
        self.assertTrue(j.run())
        self.session.input.assert_called_once()
        self.assertLess(self.session.input.call_args.args[1], 570)
        self.assertIn("время 00:17", j.summary())
        self.assertIn("+1 энергии", j.summary())
        self.assertEqual(j.actual, 10)
        with Ledger(self.path) as book:
            self.assertFalse(book.pending())
            self.assertEqual(book.quote(j.plan.config, "anon", 227, 200).total, 0)

    def test_no_toggle_when_running(self):
        j = self.job
        del j.observe
        auto = FarmView(image("auto", M7A / "touch_auto_battle"))
        win = FarmView(image("win03"))
        j.frame = Mock(side_effect=[auto] * 4 + [win] * 2)
        j.wait = Mock(side_effect=[win, j.locate.return_value])
        self.assertEqual(j.observe(1).page, PREP)
        self.session.input.assert_called_once()
        self.assertLess(self.session.input.call_args.args[1], 570)

    def test_battle_to_result(self):
        j = self.job
        del j.observe
        manual = FarmView(image("manual", M7A / "touch_auto_battle"))
        auto = FarmView(image("auto", M7A / "touch_auto_battle"))
        win = FarmView(image("win03"))
        j.frame = Mock(side_effect=[manual] * 3 + [auto] * 3 + [win] * 2)
        j.wait = Mock(side_effect=[manual, win, j.locate.return_value])
        self.assertEqual(j.observe(1).page, PREP)
        self.assertEqual(self.session.input.call_count, 2)
        self.assertEqual(self.session.input.call_args_list[0].args, ("tap", 1148, 40))
        self.assertLess(self.session.input.call_args_list[1].args[1], 570)
