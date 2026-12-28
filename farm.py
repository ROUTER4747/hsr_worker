"""Farm orchestration. Preview and free modes cannot authorize combat."""

import time
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime

from combat import Combat
from dungeons import TEAM, FarmView
from ledger import Ledger, exclusive, game_day
from planner import HOME, MODES, ROMAN, Settings
from routes import GUIDE_TABS
from routine import TASKS, Halt, Plan, Routine
from screens import DAILY, WORLD


@dataclass(frozen=True)
class FarmPlan(Plan):
    config: Settings = field(default_factory=Settings)


def server_minutes(now=None):
    now = (now or datetime.now(UTC)).astimezone(UTC)
    return (3 * 60 - now.hour * 60 - now.minute) % 1440


class FarmRoutine(Combat, Routine):
    view_type = FarmView
    tap_limit = 530
    expected_profile = None

    def __init__(self, *args, after_batch=None, folder=HOME, **kwargs):
        super().__init__(*args, **kwargs)
        self.folder = folder
        self.approved = None
        self.after_batch = after_batch
        self.activity = None
        self.progress = []
        self.details = []
        self.key = None
        self.initial_reserve = None
        self.identified = False
        self.clock_sample = None
        self.actual = 0
        self.quoted = None
        self.first_balance = None
        self.last_balance = None
        self.day = game_day()
        self.account = None
        self.guide_identity = None
        self.inside_guide = False
        self.results[TASKS["daily"]] = "Not checked"
        self.results[TASKS["energy"]] = "Not checked"

    def summary(self):
        text = super().summary().splitlines()
        cfg = self.plan.config
        text[0] = f"HSR Worker 0.8.0   ·   {self.started:%d.%m.%Y %H:%M}   ·   " + (
            "Plan preview" if not self.plan.collect else MODES[cfg.mode]
        )
        text.extend(
            [
                "",
                f"Europe server day · {self.day}",
                (
                    "Available Trailblaze Power · maximum difficulty"
                    if cfg.quick
                    else f"Session limit {cfg.session} · daily {cfg.day} · keep {cfg.keep}"
                ),
            ]
        )
        if self.quoted:
            text.extend(["", "Planned spending", self.quoted.description()])
        text.extend(
            [
                "",
                "Results",
                *self.details,
                f"Power spent · {self.actual} regular power",
            ]
        )
        if self.key:
            text.append("Review the reservation before restarting.")
        if self.progress:
            text.extend(
                [
                    "",
                    "Daily Training · "
                    + " → ".join(map(str, self.progress))
                    + " / 500",
                ]
            )
            if self.progress[-1] < 500:
                text.append(
                    f"{500 - self.progress[-1]} points short of 500. Complete additional tasks manually."
                )
        return "\n".join(text)

    def profile(self):
        a = self.wait(WORLD, when=lambda v: bool(v.account))
        uid = a.account
        self.wait(WORLD, when=lambda v: v.account == uid, timeout=5)
        if self.account and uid != self.account:
            raise Halt("The game profile has changed")
        return uid

    def verify_guide_identity(self):
        before = self.paused_seconds
        uid = self.profile()
        if before != self.paused_seconds or uid != self.account:
            raise Halt("Failed to confirm profile before entering guidebook")
        self.guide_identity = (uid, before)
        self.inside_guide = False

    def guide(self):
        # Never silently re-enter from the world with an old UID check.
        if self.plan.collect and self.inside_guide:
            return self.wait(*GUIDE_TABS)
        a = super().guide()
        self.inside_guide = True
        return a

    def verify_clock(self):
        if not self.clock_sample:
            raise Halt("Could not verify the daily reset timer for Europe")
        left, then = self.clock_sample
        remaining = left - (time.monotonic() - then) / 60
        if (
            game_day() != self.day
            or abs(server_minutes() - remaining) > 3
            or remaining < 36
        ):
            raise Halt(
                "Daily reset is near or the timer does not match Europe. No new battle will start."
            )

    def training(self):
        self.active = TASKS["daily"]
        a = self.daily()
        a = self.wait(
            DAILY, when=lambda v: v.activity == a.activity and v.stages == a.stages
        )
        if self.activity is not None and a.activity < self.activity:
            raise Halt("Daily Training points decreased. Check the server reset time.")
        self.activity = a.activity
        if not self.progress or self.progress[-1] != self.activity:
            self.progress.append(self.activity)
        self.details.append("Daily Training · " + self.results[self.active])
        for title, (current, total) in a.training_counts.items():
            self.details.append(f"  {title} · {current}/{total}")
        left = a.reset_minutes
        if left is not None:
            self.clock_sample = (left, time.monotonic())

    def read_balance(self):
        self.active = TASKS["energy"]
        a = self.index()
        b = self.wait(
            a.page,
            when=lambda v: (
                v.balance == a.balance and v.reserve_balance == a.reserve_balance
            ),
        )
        if self.first_balance is None:
            self.first_balance = b.balance
            self.initial_reserve = b.reserve_balance
        self.last_balance = b.balance
        if self.book.bound() in (None, self.account):
            self.book.remember_balance(self.account, b.balance)
        self.set(
            f"{self.first_balance} → {b.balance}/300 · reserve {self.initial_reserve} → {b.reserve_balance}"
        )
        if self.plan.collect and (
            b.reserve_balance is None or b.reserve_balance != self.initial_reserve
        ):
            raise Halt("Reserved Trailblaze Power changed or could not be verified")
        return b.balance

    def inspect_targets(self):
        for t in self.plan.config.targets:
            if not t.enabled:
                continue
            self.active = t.dungeon.name
            a = self.locate(t)
            if t.dungeon.kind == "ornament":
                text = f"{t.dungeon.label} · V · 40 per run · Immersifiers {a.immersifiers} · preset {t.team:02d}"
                self.details.append(text)
                self.note(text)
                self.back_from_prep(a)
                continue
            result = (
                f"{t.dungeon.label} · difficulty {ROMAN[a.difficulty]} · price {a.price} · Quick Refill "
                + {True: "on", False: "off", None: "unknown"}[a.refill]
            )
            if a.difficulty != t.difficulty:
                result += f" · planned difficulty {ROMAN[t.difficulty]}"
            if (
                a.attempts == 1
                and a.price == t.dungeon.price
                and a.balance is not None
                and a.balance >= a.price
                and a.refill is not None
            ):
                self.tap(
                    a,
                    lambda v, t=t: (
                        v.point("challenge", 0.91)
                        if v.matches(t.dungeon)
                        and v.attempts == 1
                        and v.price == t.dungeon.price
                        and v.balance is not None
                        and v.balance >= v.price
                        else None
                    ),
                    "Checking team without starting combat",
                )
                a = self.wait(TEAM, when=lambda v: bool(v.team))
                result += f" · team {a.team:02d}"
                if a.team != t.team:
                    result += f" · ornaments {t.team:02d}"
            else:
                result += " · squad untested"
            self.details.append(result)
            self.note(result)
            self.back_from_prep(a)

    def run_farm(self):
        cfg = self.plan.config
        self.active = "Login"
        self.login()
        if self.plan.collect and not (
            self.verified_europe or getattr(self.s, "europe_verified", False)
        ):
            raise Halt(
                "Sign in again and verify Europe. End the session and open the plan again"
            )
        if self.verified_europe:
            self.s.europe_verified = True
        self.account = self.profile()
        if self.expected_profile and self.account != self.expected_profile:
            raise Halt("Profile changed before farming")
        self.identified = True
        if self.plan.collect:
            if self.book.bound() not in (None, self.account):
                raise Halt(
                    "This account differs from the linked farming profile. Check Settings."
                )
            if self.book.pending():
                raise Halt("Review the pending battle in Settings before farming again")
        self.details.append(
            "Spent before session · "
            + str(self.book.usage(self.account, self.day).spent)
            + " power"
        )
        for k in ("assign", "mail", "support", "achievements", "calendar"):
            if k in self.plan.tasks:
                self.active = TASKS[k]
                getattr(self, k)()
        # UID is readable in the world. Check it at the entrance to the
        # uninterrupted training → index → dungeon chain instead of reopening it.
        self.home()
        self.verify_guide_identity()
        self.training()
        balance = self.read_balance()
        q = self.quoted = self.book.quote(cfg, self.account, balance, self.activity)
        self.active = "Farming plan"
        if not self.plan.collect:
            if self.book.pending():
                self.details.append(
                    "There’s an unfinished battle. New launch is blocked."
                )
            if self.book.bound() not in (None, self.account):
                self.details.append(
                    "The current account differs from the linked profile"
                )
            self.inspect_targets()
            self.home()
            self.set("Checked without a fight", "Farming plan")
            return
        if not q.batches:
            self.set(
                "Already 500/500"
                if cfg.mode == "daily" and self.activity == 500
                else f"One run costs {cfg.targets[0].dungeon.price} power. Available power · {balance}"
                if cfg.quick
                else "No runs fit the current budget and balance"
            )
        else:
            self.verify_clock()
            self.book.verify(q, self.account)
            if q.config != cfg or q.total > min(
                cfg.session, cfg.day, balance - cfg.keep
            ):
                raise Halt("The calculation differs from the running plan")
            self.note(f"Running plan · up to {q.total} regular power")
            self.approved = q
            for i, batch in enumerate(q.batches, 1):
                if self.after_batch and self.after_batch.is_set():
                    self.details.append("Stopped after the current batch as requested")
                    break
                if cfg.mode == "daily" and self.activity == 500:
                    self.details.append("500/500 · skipped the remaining targets")
                    break
                self.verify_clock()
                self.active = f"Batch {i}"
                t = batch.target
                self.note(
                    f"Batch {i}/{len(q.batches)} · {t.dungeon.label} · {batch.cost} power"
                )
                self.start_batch(q, batch)
                a = self.observe(batch.count)
                self.back_from_prep(a)
                self.verify_guide_identity()
                balance = self.read_balance()
                recovered = self.book.settle(self.key, balance)
                self.key = None
                self.pending = ""
                self.actual += batch.cost
                self.details.append(
                    f"Confirmed · {t.label} · × {batch.count} · {batch.cost} power · remainder {balance}"
                )
                if recovered:
                    self.details.append(
                        f"Power regenerated · +{recovered} power during this batch"
                    )
                self.training()
            self.set(f"Spent {self.actual} of {q.total} planned power", "Farming plan")
        if "pass" in self.plan.tasks:
            self.active = TASKS["pass"]
            self.battle_pass()
        self.home()

    def run(self):
        try:
            # The group owns the lock across both accounts and the switch.
            lock = nullcontext() if self.expected_profile else exclusive(self.folder)
            with (
                lock,
                Ledger(self.folder, expected_profile=self.expected_profile) as book,
            ):
                self.book = book
                self.run_farm()
            self.note("Session complete · returned to overworld")
            return True
        except Halt as e:
            self.problem = str(e)
            self.note("Stopped · " + self.problem)
            return False
        except Exception:
            self.problem = "Session interrupted · " + self.active
            raise
