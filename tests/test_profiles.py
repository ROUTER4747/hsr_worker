from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from desktop import Desktop, info
from farm import FarmRoutine
from ledger import Ledger, game_day
from profiles import GroupPlan, GroupRoutine, Profiles, profile_plan
from routine import Halt


class TestProfiles(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.rows = [("A", "1111"), ("B", "2222")]
        with Profiles(self.home) as store:
            store.register(self.rows)
            for i, (key, _) in enumerate(self.rows):
                store.save_profile(
                    key,
                    {
                        "tasks": [("daily", "achievements")[i]],
                        "config": {
                            "mode": "runs",
                            "team": i + 1,
                            "id": 1217,
                            "count": i + 1,
                        },
                    },
                )

    def group(self, rows):
        r = GroupRoutine(
            Mock(europe_verified=True),
            GroupPlan(collect=True),
            folder=self.home,
            after_batch=Event(),
            note=Mock(),
        )
        r.switch = Mock()
        r.login = Mock()
        r.identify = Mock(side_effect=rows)
        return r

    def test_reverse_start_separate_budgets_and_binding(self):
        with Ledger(self.home) as db:
            db.db.execute("INSERT INTO binding VALUES ('A')")
        r = self.group(self.rows[::-1])
        calls = []

        def farm(child):
            key = child.expected_profile
            calls.append(
                (
                    key,
                    child.plan.tasks,
                    child.plan.config.targets[0].team,
                    child.claim_training,
                )
            )
            q = child.book.quote(child.plan.config, key, 200, 0)
            child.book.verify(q, key)
            with self.assertRaises(Halt):
                child.book.verify(q, "other")
            power = 200
            for batch in q.batches:
                op = child.book.reserve(q, batch, power, 0)
                power -= batch.cost
                child.book.settle(op, power)

        with patch.object(FarmRoutine, "run_farm", farm):
            self.assertTrue(r.run())
        self.assertEqual(
            calls, [("B", ("achievements",), 2, False), ("A", ("daily",), 1, True)]
        )
        with Ledger(self.home) as db:
            self.assertEqual(db.bound(), "A")
            self.assertEqual(
                [db.usage(k, game_day()).spent for k, _ in self.rows], [40, 80]
            )
        self.assertIn("…2222", r.summary())
        self.assertIn("…1111", r.summary())

    def test_unknown_duplicate_and_stop(self):
        for rows, n in [([("X", "0000")], 0), ([self.rows[0]] * 2, 1)]:
            r = self.group(rows)
            r.execute = Mock(return_value=True)
            self.assertFalse(r.run())
            self.assertEqual(r.execute.call_count, n)
        r = self.group(self.rows)
        r.execute = Mock(side_effect=lambda *args: r.after_batch.set() or True)
        self.assertFalse(r.run())
        r.switch.assert_not_called()

    def test_changed_identity_before_spending(self):
        with Profiles(self.home) as store:
            plan = store.jobs(True)["A"]
        child = FarmRoutine(
            Mock(europe_verified=True), plan, folder=self.home, note=Mock()
        )
        child.expected_profile = "A"
        child.login = Mock()
        child.verified_europe = True
        child.profile = Mock(return_value="B")
        child.training = Mock()
        self.assertFalse(child.run())
        child.training.assert_not_called()

    def test_preferences_and_rewards(self):
        with patch("desktop.emit"):
            Desktop(self.home).command({"op": "consent", "enabled": True})
            self.assertTrue(info(self.home)["acceptTerms"])
            Desktop(self.home).command({"op": "consent", "enabled": False})
            self.assertFalse(info(self.home)["acceptTerms"])
            Desktop(self.home).command(
                {"op": "saveProfile", "key": "B", "tasks": ["mail"]}
            )
        with Profiles(self.home) as store:
            self.assertEqual(store.jobs(True)["B"].tasks, ("mail",))
            self.assertFalse(store.jobs(False)["A"].collect)
            store.register([("A", "1111"), ("C", "3333")])
            self.assertEqual(len(store.rows()), 2)
            store.register(self.rows)
            self.assertEqual(store.jobs(True)["B"].tasks, ("mail",))
        with self.assertRaises(ValueError):
            profile_plan({"tasks": []})

    def test_dynamic_roster_and_subset(self):
        for n in (1, 3, 12, 50):
            rows = [(str(i), str(i)) for i in range(n)]
            with Profiles(self.home) as store:
                store.register(rows)
                for key, _ in rows:
                    store.save_profile(key, {"tasks": ["mail"]})
            r = self.group(rows)
            r.plan = GroupPlan(keys=(str(n - 1),))
            r.execute = Mock(return_value=True)
            self.assertTrue(r.run())
            self.assertEqual(r.switch.call_count, n - 1)
            r.execute.assert_called_once()
            r = self.group(rows[::-1])
            r.execute = Mock(return_value=True)
            self.assertTrue(r.run())
            self.assertEqual(r.execute.call_count, n)

    def test_discovery_cannot_spend(self):
        r = self.group(self.rows)
        r.plan = GroupPlan(discover=True, count=len(self.rows))
        r.execute = Mock()
        self.assertTrue(r.run())
        r.execute.assert_not_called()


class ReconnectionTests(TestCase):
    def test_only_reconnect_to_original_display(self):
        from bridge import PACKAGE, Session

        for target in (4, 5):
            s = Session()
            s.display = 4
            s.client = Mock()
            s.client.frame.side_effect = ConnectionError()
            s.handle = Mock()
            client = s.handle.connect.return_value
            client.request.return_value = (
                {"watchdog": {"package": PACKAGE, "target_display_id": target}},
                b"",
            )
            client.frame.return_value = (
                {"display_id": 4, "width": 1280, "height": 720, "seq": 10, "age_ms": 1},
                bytes(1280 * 720 * 3),
            )
            if target == 4:
                self.assertEqual(s.read().shape, (720, 1280, 3))
            else:
                with self.assertRaises(ConnectionError):
                    s.read()
                client.frame.assert_not_called()
            client.request.assert_called_once_with("status")

    def test_no_reconnect_mid_drag(self):
        from bridge import Session

        s = Session()
        s.display = 4
        s.client = Mock()
        s.client.frame.side_effect = ConnectionError()
        s.handle = Mock()
        s.held.add(0)
        with self.assertRaises(ConnectionError):
            s.read()
        s.handle.connect.assert_not_called()
