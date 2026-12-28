"""Replays of cropped English mobile frames. No device or account required."""

import unittest
from pathlib import Path

import cv2

from currency import Match, result_action
from weekly import WeeklyPlan, WeeklyView


def view(name):
    if not (Path(__file__).parent / "frames").is_dir():
        raise unittest.SkipTest("Optional local game captures")
    path = Path(__file__).parent / "frames" / f"cw_{name}.png"
    return WeeklyView(cv2.imread(str(path))[:, :, ::-1].copy())


def step(name, m=None):
    return view(name).decide(WeeklyPlan(action="play"), m)


class TestCurrency(unittest.TestCase):
    def test_no_actions_when_open(self):
        for name in (
            "bossauto",
            "str2",
            "loss",
            "shop2",
            "field2",
            "replace",
            "resumegame",
        ):
            with self.subTest(name=name):
                self.assertIsNone(view(name).decide(WeeklyPlan()))

    def test_resume_only_once(self):
        m = Match()
        begin = step("resumegame", m)
        self.assertEqual(begin.kind, "resume")
        m.commit(begin)
        self.assertIsNone(step("resumegame", m))
        self.assertEqual(step("plane2", m).x, 637)

    def test_shop_merge_and_recheck(self):
        m = Match()
        v = view("shop2")
        self.assertEqual([o.cost for o in v.offers], [2, 2, 2, 1, 1])
        buy = step("shop2", m)
        self.assertEqual(buy.key, (74, 3, 1))
        m.commit(buy)
        self.assertNotEqual(step("shop2", m), buy)
        self.assertEqual(step("bought", m).key, (73, 1, 2))
        self.assertEqual(m.purchases, 1)

    def test_shop_no_gold(self):
        v = view("shop2")
        v.rgb[580:620, 1195:1242] = 0
        self.assertEqual(v.market(Match()).kind, "hide")

    def test_level(self):
        for k, key in (
            ("xp26", (6, 57, (26, 36))),
            ("field2", (6, 73, (10, 36))),
            ("c037-step", (7, 36, (26, 48))),
        ):
            with self.subTest(k=k):
                cmd = step(k)
                self.assertEqual(cmd.kind, "xp")
                self.assertEqual(cmd.key, key)

    def test_duplicates(self):
        v = view("c013-step")
        b = v.field
        self.assertEqual(b.slots[11].unit.name, b.slots[4].unit.name)
        self.assertEqual(v.board(Match(visited={b.stage})).kind, "gear")

    def test_avoid_layoffs(self):
        self.assertEqual(step("str2").x, 268)
        self.assertEqual(step("str2sel").y, 654)

    def test_pair(self):
        self.assertEqual([step("pair" + str(i)).x for i in range(3)], [612, 810, 1082])

    def test_keep_existing_armor(self):
        m = Match()
        cancel = step("replace", m)
        self.assertEqual(cancel.x, 468)
        m.commit(cancel)
        assign = step("cancelarmor", m)
        self.assertEqual(assign.x, 674)
        m.commit(assign)
        self.assertEqual(step("armnew", m).x, 637)

    def test_auto(self):
        self.assertEqual(step("bossauto").x, 1148)
        self.assertIsNone(step("c027-step"))

    def test_node_is_not_final(self):
        m = Match()
        for k, stage, kind in (("cf3", "1-2", "victory"), ("loss", "2-1", "loss")):
            cmd = step(k, m)
            self.assertEqual((cmd.stage, cmd.kind), (stage, kind))
            m.commit(cmd)
        self.assertFalse(m.outcome)
        self.assertIn("victory 1 · defeat 1", " ".join(m.report()))

    def test_limit_refresh(self):
        m = Match()
        cmd = step("c064-step", m)
        self.assertEqual(cmd.kind, "refresh")
        m.refreshes[cmd.stage] = 4
        self.assertEqual(step("c064-step", m).kind, "hide")
        self.assertEqual(step("c065-step", m).key, (44, 0, 5))

    def test_dim_and_deploy(self):
        self.assertIsNone(step("c059-step"))
        m = Match(visited={"3-3"})
        cmd = step("c084-step", m)
        self.assertEqual(cmd.kind, "upgrade")
        self.assertEqual(cmd.end, (789, 265))
        m.commit(cmd)
        gear = step("c085-step", m)
        self.assertEqual(gear.kind, "gear")
        self.assertEqual(gear.end, (789, 265))
        m.commit(gear)
        self.assertEqual(step("c085-step", m).kind, "fight")

    def test_boss(self):
        self.assertEqual(step("c057-step").stage, "2-5")
        self.assertEqual(step("str3").x, 640)

    def test_supply_rarity(self):
        for k in ("cf5", "prep2", "c077-step"):
            self.assertEqual(step(k).x, 1131)
        v = view("c077-step")
        v.rgb[367:390, 1030:1240] = 0
        self.assertNotEqual(v.decide(WeeklyPlan(action="play")).x, 1131)

    def test_play_and_resume(self):
        m = Match()
        self.assertEqual(step("cwready", m).x, 1004)
        self.assertEqual(view("cwready").decide(WeeklyPlan(action="resume")).x, 0)
        self.assertEqual(step("cwmodes", m).x, 214)
        begin = step("low", m)
        self.assertEqual(begin.kind, "begin")
        m.commit(begin)
        self.assertFalse(step("cwready", m).x)
        self.assertFalse(step("cwmodes", m).x)
        self.assertFalse(step("low", m).x)
        self.assertEqual(step("cwd", m).x, 1024)
        self.assertEqual(step("cwe", m).x, 775)
        self.assertEqual(step("cwl", m).x, 640)

    def test_event_over_dim_field(self):
        self.assertEqual(step("cwg").y, 496)

    def test_post_match_priority(self):
        m = Match(stage="3-5")
        again = ("continuechallenge", 810, 640)
        back = ("returntocurrencywars", 440, 640)
        nxt = ("nextpage", 640, 620)
        self.assertIsNone(result_action("victory", [again], m))
        self.assertIsNone(result_action("", [nxt], m))
        self.assertIsNone(result_action("defeat", [nxt, nxt], m))
        a = result_action("matchvictory", [back, nxt, again], m)
        self.assertEqual(a.x, 640)
        m.commit(a)
        b = result_action("", [back, again], m)
        self.assertEqual(b.x, 440)
        m.commit(b)
        self.assertIn("Match won", m.outcome)
        self.assertEqual(step("cwready", m).x, 0)
        self.assertIsNone(step("field2", m))
        self.assertIsNone(step("cf3", m))
        self.assertIsNone(step("low", m))

    def test_boss_resume(self):
        m = Match()
        resume = step("mode35", m)
        self.assertEqual((resume.kind, resume.stage), ("resume", "3-5"))
        m.commit(resume)
        move = step("reloaded", m)
        self.assertEqual((move.kind, move.stage), ("fight", "3-5"))
        self.assertEqual((move.x, move.y), (1193, 479))

    def test_routine_replay(self):
        # Simulate two agreeing frames per action. No adb or real delays.
        from unittest.mock import Mock

        from weekly import WeeklyRoutine

        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = False
        s = Mock(age=0)
        frames = iter([view(k) for k in ("mode35", "reloaded", "loss")])

        class Replay(WeeklyRoutine):
            def frame(self):
                self.same = next(frames, lobby)
                return self.same

            def wait(self, *args, **kwargs):
                return self.same

        lobby = view("cwready")
        job = Replay(s, WeeklyPlan(action="resume"), stop=stop, note=lambda _: None)
        self.assertFalse(job.run())
        self.assertEqual(s.input.call_count, 3)
        self.assertIn("Repeat is off", job.problem)
        self.assertFalse(job.match.outcome)

    def test_saved_boss_through_results(self):
        from unittest.mock import Mock

        from weekly import WeeklyRoutine

        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = False
        s = Mock(age=0)
        screens = (
            "mode35",
            "c122-step",
            "reloaded",
            "bosswon",
            "rating",
            "victory",
            "c132-step",
            "end134",
        )
        frames = [view(k) for k in screens]

        class Replay(WeeklyRoutine):
            def frame(self):
                return frames[self.count]

            def wait(self, *args, **kwargs):
                return self.frame()

        job = Replay(s, WeeklyPlan(action="resume"), stop=stop, note=lambda _: None)
        self.assertTrue(job.run(), job.problem)
        self.assertEqual(s.input.call_count, len(screens) - 1)
        self.assertEqual(job.match.battles, ["victory"])
        self.assertEqual(job.match.stage, "3-5")
        self.assertEqual(job.match.grade, "B")
        self.assertEqual(job.match.points, "18000")
        self.assertIn("Match won · 17 HP", job.summary())
        self.assertIn("Returning to Currency Wars", job.summary())
        for v in frames[:-1]:
            self.assertIsNone(v.decide(WeeklyPlan()))


class TestShopLayout(unittest.TestCase):
    def test_free_refresh(self):
        v = view("free54")
        m = Match()
        p = WeeklyPlan(action="resume")
        self.assertIsNone(v.decide(WeeklyPlan(), m))
        self.assertFalse(v.has("shop"))
        action = v.decide(p, m)
        self.assertEqual(
            (action.kind, action.stage, action.key), ("recruit", "2-1", (19, 1, 3))
        )
        m.visited.add("2-1")
        self.assertEqual(v.decide(p, m).kind, "hide")

    def test_refresh_label_independent(self):
        p = WeeklyPlan(action="play")
        frame = view("free54").rgb
        frame[340:448, 1110:1260] = 0
        self.assertEqual(WeeklyView(frame).decide(p).kind, "recruit")
        self.assertIsNone(WeeklyView(frame // 2).decide(p))
        frame[:90, :150] = 0
        self.assertIsNone(WeeklyView(frame).decide(p))


class TestGardenAndLoot(unittest.TestCase):
    def test_gold_only(self):
        self.assertEqual(step("stuck55").x, 1051)
        self.assertEqual(step("coin55").x, 1081)
        v = view("coin55")
        v.rgb[130:138, 900:1200] = 0
        self.assertIsNone(WeeklyView(v.rgb).decide(WeeklyPlan(action="resume")))
        self.assertIsNone(view("stuck55").decide(WeeklyPlan()))

    def test_collect_before_exp(self):
        m = Match()
        v = view("field55")
        p = WeeklyPlan(action="resume")
        self.assertIsNone(v.decide(WeeklyPlan()))
        s = v.decide(p, m)
        self.assertEqual(s.kind, "loot")
        m.commit(s)
        self.assertNotEqual(v.decide(p, m), s)
        empty = view("empty55")
        self.assertFalse(empty.drops)
        self.assertEqual(empty.decide(p, m).kind, "xp")


class TestBossPrompt(unittest.TestCase):
    def test_translucent_prompt(self):
        v = view("argenti56")
        p = WeeklyPlan(action="resume")
        m = Match()
        s = v.decide(p, m)
        self.assertEqual(s.anchor, "foe")
        self.assertEqual(v.target(s, p, m), (640, 574))
        self.assertIsNone(v.decide(WeeklyPlan()))
        for y, b in ((540, 604), (210, 270)):
            a = v.rgb.copy()
            a[y:b] = 0
            self.assertIsNone(WeeklyView(a).target(s, p, m))
        self.assertIsNone(WeeklyView(v.rgb // 2).target(s, p, m))

    def test_collect_before_protagonist(self):
        v = view("board56")
        p = WeeklyPlan(action="resume")
        self.assertEqual(v.decide(p, Match()).kind, "loot")
        a = v.rgb.copy()
        a[68:306, 834:1102] = 0
        self.assertEqual(WeeklyView(a).decide(p, Match()).label, "The choice of the protagonist")

    def test_full_bench_after_sweeps(self):
        v = view("full56")
        self.assertFalse(v.field.has_bench_space)
        m = Match()
        for _ in range(7):
            step = v.decide(WeeklyPlan(action="resume"), m)
            if step.kind != "loot":
                break
            m.commit(step)
        self.assertEqual(step.kind, "box")
        m.commit(step)
        self.assertEqual(
            v.decide(WeeklyPlan(action="resume"), m).label, "The choice of the protagonist"
        )


class TestApprenticeship(unittest.TestCase):
    def test_pick_and_confirm(self):
        p = WeeklyPlan(action="resume")
        m = Match()
        a, b = view("stuck57"), view("pick57")
        pick = a.decide(p, m)
        self.assertEqual(a.target(pick, p, m), (995, 190))
        self.assertIsNone(b.target(pick, p, m))
        confirm = b.decide(p, m)
        self.assertEqual(confirm.key, (995,))
        self.assertEqual(b.target(confirm, p, m), (1082, 428))
        self.assertIsNone(a.target(confirm, p, m))
        self.assertIsNone(b.decide(WeeklyPlan(), m))
        self.assertIsNone(a.decide(WeeklyPlan(), m))

    def test_no_blind_confirmation(self):
        a = view("pick57")
        for x, y, r, b in [
            (625, 10, 803, 49),
            (901, 296, 1090, 310),
            (500, 79, 770, 96),
            (1018, 405, 1141, 450),
        ]:
            im = a.rgb.copy()
            im[y:b, x:r] = 0
            self.assertIsNone(WeeklyView(im).decide(WeeklyPlan(action="resume")))
        self.assertIsNone(WeeklyView(a.rgb // 2).decide(WeeklyPlan(action="play")))


class TestGardenVariants(unittest.TestCase):
    def test_speed_without_gold(self):
        p = WeeklyPlan(action="resume")
        a, b = view("stuck58"), view("pick58")
        choice = a.decide(p)
        self.assertEqual((choice.kind, choice.x), ("chimera", 1051))
        self.assertIn("speed", choice.label)
        self.assertIsNone(b.target(choice, p, Match()))
        self.assertEqual(b.decide(p).key, (1051,))
        self.assertIsNone(a.decide(WeeklyPlan()))
        self.assertIsNone(WeeklyView(b.rgb // 2).decide(p))

    def test_other_columns_and_wrong_selection(self):
        for x in (371, 711):
            for frame in ("stuck58", "pick58"):
                a = view(frame).rgb
                a[112:345, x - 163 : x + 163], a[112:345, 888:1214] = (
                    a[112:345, 888:1214].copy(),
                    a[112:345, x - 163 : x + 163].copy(),
                )
                choice = WeeklyView(a).decide(WeeklyPlan(action="play"))
                if frame == "stuck58":
                    self.assertEqual(choice.x, x)
                else:
                    self.assertEqual(choice.key, (x,))
        a = view("pick58").rgb
        a[334:342] = 0
        self.assertIsNone(WeeklyView(a).decide(WeeklyPlan(action="resume")))

    def test_deployment_reopens_loot_in_current_stage(self):
        from currency import Move

        m = Match()
        a = Move("loot", 845, 170, (1048, 170), kind="loot", stage="3-1")
        m.commit(a)
        m.commit(Move("deploy", 205, 598, (490, 265), kind="deploy", stage="3-1"))
        self.assertEqual({move[1] for move in m.moves}, {"deploy"})


class TestOverflow(unittest.TestCase):
    def test_one_sale(self):
        p = WeeklyPlan(action="resume")
        m = Match()
        a, b, c = [view(k) for k in ("stuck59", "detail59", "after59")]
        self.assertIsNone(a.decide(WeeklyPlan(), m))
        self.assertIsNone(b.decide(p, m))
        inspect = a.decide(p, m)
        self.assertEqual((inspect.kind, inspect.x), ("inspectReserve", 933))
        m.commit(inspect)
        sale = b.decide(p, m)
        self.assertEqual(sale.key, ("3-3", 933, 2))
        for x, y, r, t in [
            (846, 49, 922, 130),
            (1021, 547, 1220, 603),
            (979, 27, 1091, 46),
            (1206, 46, 1236, 87),
            (1053, 641, 1093, 672),
            (345, 343, 812, 366),
        ]:
            rgb = b.rgb.copy()
            rgb[y:t, x:r] = 0
            self.assertIsNone(WeeklyView(rgb).decide(p, m))
        m.commit(sale)
        self.assertIsNone(a.decide(p, m))
        self.assertIsNone(b.decide(p, m))
        self.assertFalse(c.overflowing)
        self.assertEqual(c.decide(p, m).kind, "upgrade")

    def test_expand_before_sale(self):
        v = view("xp60")
        s = v.decide(WeeklyPlan(action="resume"), Match())
        self.assertEqual(s.kind, "xp")
        self.assertEqual(s.key, (9, 62, (42, 72)))
        self.assertIsNone(v.decide(WeeklyPlan()))
        a = v.rgb.copy()
        a[611:644, 40:132] = 0
        self.assertIsNone(WeeklyView(a).decide(WeeklyPlan(action="resume")))

    def test_trial_portrait(self):
        a, b = view("xp60"), view("stuck60")
        for x in (309, 413, 517, 621, 933):
            m = Match(sale_check=("3-5", x, a.rgb[552:640, x - 41 : x + 41].tobytes()))
            s = b.decide(WeeklyPlan(action="resume"), m)
            if x == 309:
                self.assertEqual(s.kind, "sellReserve")
            else:
                self.assertIsNone(s)

    def test_max_level_pending_unit(self):
        m = Match()
        s = step("max60", m)
        self.assertEqual((s.kind, s.end), ("deploy", (890, 449)))
        m.commit(s)
        box = step("placed60", m)
        self.assertEqual(box.kind, "box")
        m.commit(box)
        self.assertEqual(step("placed60", m).kind, "fight")


class TestAscensionResults(unittest.TestCase):
    def test_boss_loss_can_still_win_match(self):
        from currency import Move

        m = Match(stage="3-5")
        m.commit(
            Move("Match over · outcome expected", kind="finish", key=("boss", "loss"))
        )
        m.grade = "A"
        s = step("stuck61", m)
        self.assertEqual(s.key, ("rewards", "A", "100", "1000"))
        m.commit(s)
        self.assertEqual(m.outcome, "Match won · 61 HP")
        self.assertEqual(m.battles, ["loss"])
        self.assertIn("Elevation points · 1000", m.report())
        self.assertIsNone(step("stuck61", m))
        self.assertEqual(step("after61", m).key[-1], "returntocurrencywars")
        self.assertFalse(step("cwready", m).x)

    def test_resume_and_guard(self):
        a = view("stuck61")
        self.assertIsNone(a.decide(WeeklyPlan()))
        self.assertEqual(a.decide(WeeklyPlan(action="resume")).stage, "3-5")
        a.rgb[640:677, 600:680] = 0
        self.assertIsNone(WeeklyView(a.rgb).decide(WeeklyPlan(action="resume")))


class TestShortTeam(unittest.TestCase):
    def test_fill_after_warning(self):
        m = Match(stage="1-2", visited={"1-2"})
        for name, kind in [
            ("stuck62", "reviewTeam"),
            ("board62", "shop"),
            ("shop62", "recruit"),
            ("deploy62", "deploy"),
            ("full62", "fight"),
        ]:
            action = step(name, m)
            self.assertEqual(action.kind, kind)
            if kind == "deploy":
                self.assertEqual(action.x, 413)
            m.commit(action)
        self.assertEqual(view("full62").field.used, 6)
        self.assertEqual(step("stuck62", m).kind, "reviewTeam")

    def test_warning_only_after_recheck(self):
        m = Match(stage="1-2", visited={"1-2"})
        v = view("stuck62")
        self.assertIsNone(v.decide(WeeklyPlan()))
        self.assertIsNone(view("board62").field.slots[-1].unit)
        m.commit(step("stuck62", m))
        m.visited.add("1-2")
        m.commit(step("board62", m))
        self.assertEqual(step("stuck62", m).kind, "shortConfirm")
        a = v.rgb.copy()
        a[300:365] = 0
        self.assertIsNone(WeeklyView(a).decide(WeeklyPlan(action="resume"), m))


class TestOverflowPlacement(unittest.TestCase):
    def test_all_capacities_and_slots(self):
        from dataclasses import replace

        v = view("stuck63")
        original = v.field
        for capacity in range(2, 11):
            for vacancy in range(capacity):
                slots = tuple(
                    replace(
                        s,
                        occupied=i < capacity and i != vacancy,
                        unit=(s.unit or original.slots[4].unit)
                        if i < capacity and i != vacancy
                        else None,
                    )
                    if i < 10
                    else s
                    for i, s in enumerate(original.slots)
                )
                v.__dict__["field"] = replace(
                    original,
                    used=capacity - 1,
                    capacity=capacity,
                    level=capacity,
                    slots=slots,
                )
                move = v.reserve_action(Match(sold_stages={"2-3"}))
                self.assertEqual(move.kind, "deploy")
                self.assertIn(move.end, {s.point for s in slots[:10] if not s.occupied})
                self.assertEqual(move.key, (capacity - 1, capacity))

    def test_live_transition(self):
        a, b = view("stuck63"), view("placed63")
        m = Match()
        p = WeeklyPlan(action="resume")
        move = a.decide(p, m)
        self.assertEqual((move.x, move.y, move.end), (1003, 471, (690, 449)))
        m.commit(move)
        self.assertEqual((b.field.used, b.field.capacity), (8, 8))
        self.assertFalse(b.overflowing)
        for x in (205, 309, 413, 933):
            box = b.decide(p, m)
            self.assertEqual((box.kind, box.x), ("box", x))
            m.commit(box)
        lead = b.decide(p, m)
        self.assertEqual((lead.kind, lead.key), ("upgrade", ("Firefly",)))
        m.commit(lead)
        self.assertEqual(b.decide(p, m).kind, "fight")
        self.assertFalse(m.sold_stages)

    def test_no_unsafe_drag(self):
        a = view("stuck63")
        self.assertIsNone(a.decide(WeeklyPlan()))
        a.rgb[433:510, 967:1040] = 0
        self.assertIsNone(WeeklyView(a.rgb).decide(WeeklyPlan(action="resume")))
        self.assertEqual(step("placed63").kind, "box")

    def test_retry_only_if_unchanged(self):
        from unittest.mock import Mock

        from weekly import WeeklyRoutine

        a, b = view("stuck63"), view("placed63")
        for frames, count in [([b], 0), ([a, a, b], 0), ([a, a, a, b], 1)]:
            job = WeeklyRoutine(
                Mock(age=0), WeeklyPlan(action="resume"), note=lambda _: None
            )
            job.match = Match()
            job.stop.wait = Mock(return_value=False)
            job.frame = Mock(side_effect=frames)
            job.verify_deployment(a.decide(job.plan, job.match))
            self.assertEqual(job.s.drag.call_count, count)
