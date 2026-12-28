"""Bounded USB routine. No coordinate scripts, general-purpose confirm or spending actions."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime

from bridge import m7
from consent import accept_notice
from routes import GUIDE_TABS, LINKS, next_link
from screens import (
    ACH,
    ACH_RESULTS,
    ASSIGN,
    CALENDAR,
    DAILY,
    EVENTS,
    GUIDE,
    INDEX,
    JADE,
    MAIL,
    MENU,
    PASS,
    PROFILE,
    RECEIPT,
    SERVER,
    START,
    SUPPLY,
    SUPPORT_REWARD,
    TAP,
    TERMS,
    WORLD,
    XP,
    View,
    power,
    read_text,
    receipt_text,
)

TASKS = {
    "achievements": "Achievements",
    "mail": "Mail",
    "assign": "Assignments",
    "support": "Support",
    "calendar": "Login calendar",
    "daily": "Daily Training",
    "pass": "Nameless Honor",
    "energy": "Power",
}
DEFAULT = tuple(TASKS)
EMPTY = "Nothing to claim"
READY = "Ready to claim"
UNKNOWN_RESULT = "Unverified"


@dataclass(frozen=True)
class Plan:
    collect: bool = False
    tasks: tuple[str, ...] = DEFAULT
    monthly: bool = True
    close: bool = False


class Halt(RuntimeError):
    pass


class TargetChanged(Halt):
    """The last visual check failed. No input was dispatched."""


def save_report(report, directory=None):
    if directory is None:
        from planner import HOME

        directory = HOME / "Reports"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = directory / (datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f") + ".txt")
    with os.fdopen(
        os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
        encoding="utf-8",
    ) as out:
        out.write(report + "\n")
    return file


class Routine:
    view_type = View
    tap_limit = 64

    def __init__(self, session, plan, stop=None, pause=None, note=print, preview=None):
        self.s, self.plan = session, plan
        self.stop = stop or threading.Event()
        self.pause = pause or threading.Event()
        self.note = note
        self.preview = preview
        self.started = datetime.now()
        self.active = "Login"
        self.results = {"Login": "Not checked", "Express Supply Pass": "Not checked"}
        self.results.update(
            (v, "Not checked") for k, v in TASKS.items() if k in plan.tasks
        )
        self.receipts = []
        self.problem = ""
        self.pending = ""
        self.last_seq = -1
        self.paused_seconds = 0
        self.count = 0

    def summary(self):
        title = "Collect rewards" if self.plan.collect else "Check only"
        rows = [f"HSR Worker 0.8.0   ·   {self.started:%d.%m.%Y %H:%M}   ·   {title}"]
        rows.extend(f"{k}  —  {v}" for k, v in self.results.items())
        if self.receipts:
            rows += [
                "",
                "Items read from reward screens · the list may be incomplete",
                *self.receipts,
            ]
        if self.pending:
            rows += ["", "Result not confirmed · " + self.pending]
        if self.problem:
            rows += ["", "Stopped · " + self.problem]
            if self.active == TASKS["pass"]:
                rows += ["Claim selectable rewards manually."]
            rows += [
                "To continue, return to the world manually and select the remaining sections."
            ]
        return "\n".join(rows)

    def set(self, text, key=None):
        key = key or self.active
        self.results[key] = text
        self.note(key + " · " + text)

    def check(self):
        if self.stop.is_set():
            raise Halt("Stopped by user")

    def clock(self):
        return time.monotonic() - self.paused_seconds

    def frame(self):
        self.check()
        try:
            a = self.view_type(self.s.read())
        except m7.DeviceError as e:
            if e.code == "timeout":
                return None
            raise
        if self.preview:
            self.preview(a)
        if not 0 <= self.s.age < 420 or self.s.seq <= self.last_seq:
            return None
        self.last_seq = self.s.seq
        return a

    def hold(self):
        self.check()
        if not self.pause.is_set():
            return False
        t = time.monotonic()
        self.note("Paused · input suspended")
        while self.pause.is_set():
            self.frame()
            self.stop.wait(0.14)
        self.paused_seconds += time.monotonic() - t
        self.note("Resumed · verifying screen")
        return True

    def wait(self, *expected, timeout=9, when=None):
        end = self.clock() + timeout
        accepted = False
        prev = None
        last = "no fresh frame"
        while self.clock() < end:
            if self.hold():
                prev = None
            a = self.frame()
            if a is not None:
                last = a.page
                if last == TERMS:
                    if accepted or START not in expected:
                        raise Halt("Review the Terms of Service on the phone")
                    accept_notice(self)
                    accepted = True
                    prev = None
                    continue
                if last == SERVER and prev == SERVER:
                    raise Halt("Could not verify the Europe server")
                if last in expected and (when is None or when(a)):
                    if last == prev and not self.pause.is_set():
                        self.check()
                        return a
                    prev = last
                else:
                    prev = last if last == SERVER else None
            else:
                prev = None
            self.stop.wait(0.09)
        if last in expected:
            raise Halt("Unconfirmed status of buttons · " + last)
        raise Halt("Expected “" + " / ".join(expected) + "”. On screen · " + last)

    def tap(self, a, target, label, *, reward=False, before_input=None, hold_ms=0):
        if reward and not self.plan.collect:
            raise Halt("Claiming rewards is disabled in check mode")
        if self.count >= self.tap_limit:
            raise Halt("Action limit reached")
        self.check()
        pt = target(a)
        if not pt:
            raise Halt("Button not confirmed · " + label)
        # Re-evaluate the exact target on a separate fresh frame, including after a pause.
        while True:
            self.hold()
            b = self.wait(a.page, timeout=4)
            t = time.monotonic()
            xy = target(b)
            if self.pause.is_set():
                continue
            if not xy or max(abs(x - y) for x, y in zip(pt, xy)) > 5:
                raise TargetChanged("The button has changed · " + label)
            if (time.monotonic() - t) * 1000 + self.s.age > 750:
                raise TargetChanged("Footage is outdated · " + label)
            break
        self.check()
        if reward:
            self.pending = self.active + " · " + label
        self.note(label)
        self.check()
        if self.pause.is_set():
            self.pending = ""
            raise Halt("Paused before tap · action cancelled")
        if before_input is not None:
            before_input()
            self.check()
            if self.pause.is_set() or (time.monotonic() - t) * 1000 + self.s.age > 750:
                raise Halt("Stale frame before battle")
        if hold_ms:
            self.s.drag(xy, xy, hold_ms / 1000, self.stop)
        else:
            self.s.input("tap", *xy)
        self.count += 1
        self.stop.wait(0.93)
        self.check()

    def login(self):
        self.verified_europe = False
        started = False
        tapped = False
        supplied = False
        self.note("Waiting to enter Europe")
        for _ in range(6):
            a = self.wait(START, TAP, WORLD, SUPPLY, JADE, timeout=95)
            if a.page == START and not started and not tapped:
                self.tap(a, lambda v: v.point("START_EN"), "Start Game · Europe")
                started = True
                self.verified_europe = True
                self.s.europe_verified = True
            elif a.page == TAP and started and not tapped:
                self.tap(a, lambda v: v.point("TAP_EN", 0.8), "Tap to Start")
                tapped = True
            elif a.page == SUPPLY and not supplied:
                self.set("The window is shown", "Express Supply Pass")
                if not self.plan.collect or not self.plan.monthly:
                    raise Halt(
                        "Express Supply Pass is blocking login. Enable collection or claim it manually"
                    )
                self.tap(
                    a,
                    lambda v: (895, 570) if v.page == SUPPLY else None,
                    "Claiming Express Supply Pass",
                    reward=True,
                )
                supplied = True
                b = self.wait(JADE, RECEIPT, WORLD, timeout=14)
                if b.page == WORLD:
                    raise Halt("Could not verify the Express Supply Pass reward")
                self.set("Claimed", "Express Supply Pass")
                self.pending = ""
                if b.page == RECEIPT:
                    self.close_receipt(b, "Express Supply Pass")
                else:
                    self.tap(
                        b,
                        lambda v: (895, 570) if v.page == JADE else None,
                        "Closing Express Supply Pass",
                    )
            elif a.page == WORLD:
                if not supplied:
                    self.results["Express Supply Pass"] = "No pop-up"
                self.set("In game")
                return
            elif a.page == TAP and not started:
                raise Halt("I couldn’t check the server. Manually enter the open world")
            else:
                # The start screen can persist during the connection animation.
                self.wait(
                    *[p for p in (START, TAP, WORLD, SUPPLY, JADE) if p != a.page],
                    timeout=85,
                )
        raise Halt("Login not confirmed")

    def navigate(self, *goals, optional_pass=False):
        a = self.wait(*LINKS)
        visited = set()
        while a.page not in goals:
            if a.page in visited or len(visited) >= 7:
                raise Halt("The transition is looping · " + a.page)
            visited.add(a.page)
            unavailable = ()
            if a.page == MENU:
                # The two large tiles scroll off screen on some menu layouts.
                unavailable = tuple(
                    k for k in ("MENU_EVENTS_EN", "MENU_PASS_EN") if not a.hit(k, 0.94)
                )
            link = next_link(a.page, goals, unavailable=unavailable)
            if (
                optional_pass
                and link.key == "MAIN_GOTO_BATTLE_PASS"
                and not a.hit(link.key)
            ):
                return None
            label = (
                "Back · " + a.page
                if link.key == "CLOSE"
                else "Opening · " + link.destination
            )
            self.tap(a, lambda v, edge=link: v.point(edge.key, edge.cut), label)
            a = self.wait(
                link.destination,
                *link.alternatives,
                timeout=18 if link.destination == PASS else 9,
            )
        return a

    def home(self):
        return self.navigate(WORLD)

    def guide(self):
        return self.navigate(*GUIDE_TABS)

    def guide_tab(self, current, page):
        """A guide title may load before its tab strip. Never retry a sent tap."""
        if current.page == page:
            return current
        link = next_link(current.page, (page,))
        key = link.key

        def ready(view):
            if view.page == page:
                return True
            return view.hit(key, link.cut) and (
                view.page != GUIDE
                or (view.hit("TO_TRAIN", 0.83) and view.hit("TO_INDEX", 0.83))
            )

        for attempt in range(2):
            a = self.wait(DAILY, INDEX, GUIDE, when=ready, timeout=6)
            if a.page == page:
                return a
            try:
                self.tap(
                    a,
                    lambda v: v.point(key, link.cut) if ready(v) else None,
                    "Opening · " + page,
                )
            except TargetChanged:
                if attempt:
                    raise
                continue
            return self.wait(page)
        raise Halt("Failed to open the tab · " + page)

    def close_receipt(self, a, key=None):
        items = receipt_text(a.rgb)
        if items:
            self.receipts.append((key or self.active) + " · " + items)
        self.tap(a, lambda v: v.point("BLANK", 0.80), "Closing confirmation")

    def claim(self, a, button, page):
        self.tap(a, button, "Get it · " + self.active, reward=True)
        b = self.wait(
            *((RECEIPT, SUPPORT_REWARD) if page == PROFILE else (RECEIPT,)), timeout=12
        )
        self.pending = ""
        self.set("Reward confirmed")
        if b.page == SUPPORT_REWARD:
            amount = read_text(b.rgb, (926, 541, 1016, 588)).replace(",", "")
            if amount.isdecimal():
                self.receipts.append(f"Support · {amount} loan")
            self.tap(
                b, lambda v: v.point("SUP_NEXT", 0.90), "Closing the support award"
            )
            return self.wait(PROFILE)
        self.close_receipt(b)
        return self.wait(page)

    def simple(self, page, button):
        self.navigate(page)
        a = self.wait(page, when=lambda v: button(v) is not None, timeout=5)
        if not button(a):
            self.set(
                "At work · There’s nothing to pick up" if page == ASSIGN else EMPTY
            )
        elif not self.plan.collect:
            self.set(READY)
        else:
            b = self.claim(a, button, page)
            if button(b) is not False:
                b = self.wait(page, when=lambda v: button(v) is False)
            self.set("Claimed · orders continue" if page == ASSIGN else "Claimed")

    def achievements(self):
        self.navigate(ACH)
        # Claim All is absent when the list is empty. Let the carousel settle.
        self.stop.wait(0.8)

        def claim_all(v):
            pt = v.point("ACH_ALL", 0.91)
            return pt if pt and v.yellow(pt) else None

        a = self.wait(ACH)
        if not claim_all(a):
            if a.hit("ACH_ALL", 0.72):
                raise Halt("Achievement button not verified")
            self.set(EMPTY)
            return
        if not self.plan.collect:
            self.set(READY)
            return
        self.tap(a, claim_all, "Claim All Rewards", reward=True)
        b = self.wait(ACH_RESULTS, timeout=18)
        self.tap(
            b,
            lambda v: v.point("ACH_OK", 0.92),
            "Confirm achievement rewards",
            reward=True,
        )
        self.close_receipt(self.wait(RECEIPT, timeout=14))
        self.wait(ACH, when=lambda v: not v.hit("ACH_ALL", 0.75))
        self.pending = ""
        self.set("Claimed")

    def mail(self):
        self.simple(MAIL, View.mail)

    def assign(self):
        self.simple(ASSIGN, View.assignments)

    def support(self):
        a = self.navigate(PROFILE)
        if not a.gift():
            self.set("No gift badge found")
        elif not self.plan.collect:
            self.set(READY)
        else:
            b = self.claim(a, View.gift, PROFILE)
            self.set(
                "Claimed" if not b.gift() else "Reward confirmed · check the remainder"
            )

    def calendar(self):
        a = self.navigate(EVENTS, CALENDAR)
        if a.page == EVENTS:
            if a.hit("OD_BANNER", 0.88):
                self.tap(
                    a, lambda v: v.point("OD_BANNER", 0.88), "Open it Gift of Odyssey"
                )
                a = self.wait(CALENDAR)
            elif a.hit("GIFTS", 0.84):
                a = self.navigate(CALENDAR)
            else:
                self.set("Not checked · no familiar banner")
                return
        done = a.days()
        if len(done) == 7:
            self.set("Already claimed · 7/7")
        elif not a.calendar_claim():
            self.set(f"Noted {len(done)}/7 · button not confirmed")
        elif not self.plan.collect:
            self.set(READY)
        else:
            b = self.claim(a, View.calendar_claim, CALENDAR)
            self.set(
                f"Claimed · noted {len(b.days())}/7"
                if len(b.days()) > len(done)
                else "Reward confirmed · counter-update"
            )

    def daily(self):
        self.guide_tab(self.guide(), DAILY)
        a = self.wait(DAILY, when=lambda v: v.stages is not None)
        before = a.activity
        if not self.plan.collect or not getattr(self, "claim_training", True):
            text = (
                READY
                if a.card() or a.milestone()
                else (
                    "Open stages have already been received"
                    if "CHECKED" in a.stages
                    else EMPTY
                )
            )
            self.set(f"{before}/500 · {text}")
            return a
        for _ in range(5):
            if a.activity >= 500 or not a.card():
                break
            old = a.activity
            self.tap(
                a,
                lambda v, old=old: v.card() if v.activity == old else None,
                "Claiming Daily Training points",
                reward=True,
            )
            a = self.wait(
                DAILY,
                when=lambda v, old=old: v.activity is not None and v.activity > old,
            )
            self.pending = ""
            self.set(f"{before} → {a.activity}/500")
        claimed = []
        for _ in range(5):
            if not a.milestone():
                break
            stages = a.stages
            a = self.claim(
                a,
                lambda v, stages=stages: v.milestone() if v.stages == stages else None,
                DAILY,
            )
            a = self.wait(
                DAILY,
                when=lambda v, stages=stages: (
                    v.stages and v.stages.count("CHECKED") > stages.count("CHECKED")
                ),
            )
            claimed.extend(
                str(100 * i)
                for i, (u, v) in enumerate(zip(stages, a.stages), 1)
                if u == "UNLOCK" and v == "CHECKED"
            )
        progress = (
            f"{before} → {a.activity}" if before != a.activity else str(a.activity)
        )
        text = (
            "Stages received " + ", ".join(claimed)
            if claimed
            else ("Already claimed" if "CHECKED" in a.stages else EMPTY)
        )
        self.set(f"{progress}/500 · {text}")
        return a

    def energy(self):
        self.guide_tab(self.guide(), INDEX)
        a = self.wait(INDEX, when=lambda v: v.hit("ENERGY", 0.78))
        value = power(a.rgb, a.s["ENERGY"][1][0]) if a.hit("ENERGY", 0.78) else None
        self.set(f"{value}/300" if value is not None else "Number not confirmed")

    def pass_section(self, page, title):
        # Re-read a flickering button, never retry an input once sent.
        for _ in range(3):
            a = self.wait(page)
            btn = a.pass_claim()
            if btn is None:
                continue
            b = self.wait(page)
            if b.pass_claim() != btn:
                continue
            if btn is False:
                return b, EMPTY
            if not self.plan.collect:
                return b, READY
            try:
                self.tap(b, View.pass_claim, "Claiming · " + title, reward=True)
            except TargetChanged:
                continue
            self.stop.wait(1.3)
            result = self.wait(RECEIPT, page, timeout=12)
            if result.page == RECEIPT:
                self.pending = ""
                self.close_receipt(result)
                back = self.wait(page)
                if back.pass_claim() is False:
                    return back, "Claimed"
                return back, "Reward confirmed · check the balance manually"
            if result.pass_claim() is False:
                self.pending = ""
                return result, "The button’s gone · extradition not confirmed"
            raise Halt("Could not verify the Nameless Honor screen")
        return self.wait(page), "Missed · button not confirmed"

    def battle_pass(self):
        if self.navigate(PASS, XP, optional_pass=True) is None:
            self.set("No pass badge found")
            return
        parts = []
        for page, title in [(XP, "Experience"), (PASS, "Levels")]:
            self.navigate(page)
            self.stop.wait(0.55)
            _, state = self.pass_section(page, title)
            parts.append(title + " · " + state.lower())
            self.set(" / ".join(parts))

    def run_tasks(self):
        # Keep pass last when training can grant experience.
        order = [
            "mail",
            "assign",
            "support",
            "achievements",
            "calendar",
            "daily",
            "energy",
            "pass",
        ]
        if "daily" not in self.plan.tasks:
            order[-2:] = ["pass", "energy"]
        for k in order:
            title = TASKS[k]
            if k not in self.plan.tasks:
                continue
            self.active = title
            self.note("Checking · " + title)
            getattr(self, "battle_pass" if k == "pass" else k)()
        self.home()
        self.note("Done · returned to overworld")

    def run(self):
        try:
            self.login()
            self.run_tasks()
            return True
        except Halt as e:
            self.problem = str(e)
            self.note("Stopped · " + self.problem)
            return False
        except Exception:
            self.problem = "Session interrupted · " + self.active
            raise
