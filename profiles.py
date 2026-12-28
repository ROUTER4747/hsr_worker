"""Saved Europe profiles and profile-specific jobs. No credentials or raw UIDs."""

import json
from dataclasses import dataclass, replace

from accounts import AccountRoutine
from combat import NAMES
from dungeons import FarmView
from farm import FarmPlan, FarmRoutine
from ledger import Ledger, exclusive, game_day
from planner import Settings, Target, integer
from routine import TASKS, Halt, Plan, Routine
from screens import WORLD


class Profiles(Ledger):
    def __init__(self, home):
        super().__init__(home)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS profiles(identity TEXT PRIMARY KEY, suffix TEXT, settings TEXT);
        CREATE TABLE IF NOT EXISTS preferences(name TEXT PRIMARY KEY, value INTEGER);
        """)

        with self.transaction():
            if not self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='roster'"
            ).fetchone():
                self.db.execute("CREATE TABLE roster(identity TEXT PRIMARY KEY)")
                self.db.execute("INSERT INTO roster SELECT identity FROM profiles")

    def consent(self):
        return self.db.execute(
            "SELECT value FROM preferences WHERE name='acceptTerms'"
        ).fetchone() == (1,)

    def accept(self, value):
        self.db.execute(
            "INSERT OR REPLACE INTO preferences VALUES('acceptTerms',?)",
            (int(value is True),),
        )

    def rows(self):
        return self.db.execute(
            "SELECT identity,suffix,settings FROM profiles WHERE identity IN (SELECT identity FROM roster) ORDER BY rowid"
        ).fetchall()

    def register(self, found):
        if not found or len({k for k, _ in found}) != len(found):
            raise Halt("Each account must have a distinct UID.")
        with self.transaction():
            # Retain plans for absent accounts, but exclude them from the active roster.
            self.db.execute("DELETE FROM roster")
            self.db.executemany(
                "INSERT INTO roster VALUES(?)", [(k,) for k, _ in found]
            )
            for key, suffix in found:
                self.db.execute(
                    "INSERT OR IGNORE INTO profiles VALUES(?,?,NULL)", (key, suffix)
                )

    def public(self):
        return [
            {
                "key": key,
                "suffix": suffix,
                "linked": key == self.bound(),
                "spent": self.usage(key, game_day()).spent,
                "settings": json.loads(raw) if raw else None,
            }
            for key, suffix, raw in self.rows()
        ]

    def save_profile(self, key, value):
        if not self.db.execute(
            "UPDATE profiles SET settings=? WHERE identity=?", (json.dumps(value), key)
        ).rowcount:
            raise Halt("Unknown account. Scan accounts first.")

    def jobs(self, collect, keys=None):
        rows = self.rows()
        if keys is not None:
            rows = [r for r in rows if r[0] in keys]
            if len(rows) != len(keys):
                raise Halt("Account selection changed")
        if not rows or not all(raw for _, _, raw in rows):
            raise Halt("Save a plan for each account first.")
        return {k: profile_plan(json.loads(raw), collect) for k, _, raw in rows}


def config(data):
    mode = data["mode"]
    if mode in ("all", "runs"):
        return Settings.single(
            integer(data["id"], 1, 9999),
            data["team"],
            None if mode == "all" else integer(data["count"], 1, 30),
        )
    if mode not in ("queue", "daily"):
        raise ValueError("Unknown mode")
    targets = tuple(Target(**row) for row in data["targets"])
    if any(t.support and t.support not in NAMES for t in targets):
        raise ValueError("Unknown support character")
    return Settings(targets, data["session"], data["day"], data["keep"], mode)


def profile_plan(data, collect=True):
    tasks = data["tasks"]
    if not isinstance(tasks, list) or not all(t in (*TASKS, "monthly") for t in tasks):
        raise ValueError("Unknown reward source")
    opts = (collect, tuple(k for k in TASKS if k in tasks), "monthly" in tasks, False)
    if data.get("config") is None:
        if not tasks:
            raise ValueError("Select rewards or a farming target")
        return Plan(*opts)
    cfg = config(data["config"])
    if not any(t.enabled for t in cfg.targets):
        raise ValueError("Choose an active target")
    if cfg.mode == "daily" and "daily" not in tasks:
        raise ValueError("Up to 500 requires Daily Training")
    return FarmPlan(*opts, cfg)


@dataclass(frozen=True)
class GroupPlan(Plan):
    tasks: tuple = ()
    monthly: bool = False
    discover: bool = False
    count: int = 1
    keys: tuple | None = None
    shared: bool = False


class GroupRoutine(AccountRoutine):
    def __init__(self, *args, folder, after_batch, **kwargs):
        super().__init__(*args, **kwargs)
        self.folder = folder
        self.after_batch = after_batch
        self.parts = []
        self.seen_labels = []

    def identify(self):
        a = self.wait(WORLD, when=lambda v: bool(FarmView(v.rgb).account), timeout=18)
        v = FarmView(a.rgb)
        key = v.account
        self.wait(
            WORLD, when=lambda frame: FarmView(frame.rgb).account == key, timeout=10
        )
        return key, v.uid[-4:]

    def execute(self, key, plan):
        args = (self.s, plan, self.stop, self.pause, self.note, self.preview)
        if isinstance(plan, FarmPlan):
            child = FarmRoutine(*args, folder=self.folder, after_batch=self.after_batch)
            child.expected_profile = key
            child.claim_training = "daily" in plan.tasks
        else:
            child = Routine(*args)
        child.accept_terms = getattr(self, "accept_terms", False)
        try:
            return child.run()
        finally:
            child.results["Express Supply Pass"] = self.results["Express Supply Pass"]
            self.parts.append(child.summary())

    def run(self):
        found = []
        try:
            with exclusive(self.folder), Profiles(self.folder) as store:
                roster = {r[0] for r in store.rows()}
                count = self.plan.count if self.plan.discover else len(roster)
                if not count:
                    raise Halt("Scan accounts first")
                self.tap_limit = 80 * count
                if self.plan.shared:
                    jobs = dict.fromkeys(
                        roster,
                        Plan(self.plan.collect, self.plan.tasks, self.plan.monthly),
                    )
                else:
                    jobs = (
                        {}
                        if self.plan.discover
                        else store.jobs(self.plan.collect, self.plan.keys)
                    )
                if (
                    self.plan.collect
                    and store.pending()
                    and any(isinstance(p, FarmPlan) for p in jobs.values())
                ):
                    raise Halt("Review the pending battle before farming")
                # A pass pop-up can precede the UID. Only collect if every profile allows it.
                if jobs:
                    self.plan = replace(
                        self.plan,
                        monthly=len(jobs) == count
                        and all(p.monthly for p in jobs.values()),
                    )
                for i in range(count):
                    self.check()
                    if self.after_batch.is_set():
                        raise Halt("Stopped after batch")
                    self.note(f"Account {i + 1} of {count}")
                    if i:
                        self.switch()
                    self.active = "Login"
                    self.login()
                    if not getattr(self.s, "europe_verified", False):
                        raise Halt("Restart HSR to verify Europe")
                    key, suffix = self.identify()
                    if key in dict(found):
                        raise Halt("Same account twice. No repeat.")
                    found.append((key, suffix))
                    self.parts.append(f"Account {i + 1} · Europe · …{suffix}")
                    if jobs:
                        if key not in roster:
                            raise Halt("Unknown account. No plan started.")
                        if key not in jobs:
                            self.parts.append("Skipped")
                            continue
                        if not self.execute(key, jobs[key]):
                            raise Halt("Account plan interrupted")
                        if jobs.keys() <= dict(found).keys():
                            break
                if self.plan.discover:
                    store.register(found)
                    self.parts.append(
                        f"{count} verified. Open Accounts to configure plans."
                    )
            return True
        except Exception as e:
            self.problem = str(e) if isinstance(e, Halt) else "Session interrupted"
            self.parts.append("Stopped · " + self.problem)
            self.note(self.parts[-1])
            if not isinstance(e, Halt):
                raise
            return False
        finally:
            self.seen_labels.clear()
