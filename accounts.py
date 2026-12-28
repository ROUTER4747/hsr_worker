"""Saved Europe profiles. Never enter credentials or change the farming ledger."""

import cv2

from bridge import PACKAGE
from consent import sdk_status
from routine import Halt, Routine
from screens import MENU, START, View
from vision import TEMPLATES

CONFIRM = PACKAGE + "/com.mihoyo.combo.ConfirmActivity"
PICKER = PACKAGE + "/com.mihoyoos.sdk.platform.SdkActivity"


def selected_label(rgb):
    return rgb[284:320, 467:812].copy()


def matches(rgb, cy, patch):
    target = rgb[cy - 40 : cy + 40, 445:843]
    if patch.std() < 10:
        return 0
    return float(
        cv2.minMaxLoc(cv2.matchTemplate(target, patch, cv2.TM_CCOEFF_NORMED))[1]
    )


def visible_rows(rgb):
    # Locate the saved-login icon, including rows revealed by scrolling.
    icon = TEMPLATES["AC_ROW"][0]
    area = cv2.cvtColor(rgb[350:700, 355:455], cv2.COLOR_RGB2GRAY)
    heat = cv2.matchTemplate(area, icon, cv2.TM_CCOEFF_NORMED)
    rows = []
    for y, score in enumerate(heat.max(axis=1)):
        if score >= 0.88 and (not rows or y + 350 + icon.shape[0] // 2 - rows[-1] > 65):
            rows.append(y + 350 + icon.shape[0] // 2)
    return rows


def next_row(rgb, seen):
    for y in visible_rows(rgb):
        if all(matches(rgb, y, label) < 0.84 for label in seen):
            candidate = rgb[y - 18 : y + 18, 467:812].copy()
            if candidate.std() >= 10:
                return y, candidate
    return None


class AccountRoutine(Routine):
    def pick(self):
        # Hidden labels live only in this run. Login order may change after each switch.
        previous = None
        pages = []
        for _ in range(len(self.seen_labels) + 3):
            self.hold()
            a = self.s.read()
            self.stop.wait(0.28)
            b = self.s.read()
            for frame in (a, b):
                view = View(frame)
                if not (
                    view.hit("AC_LOGO", 0.90)
                    and view.hit("AC_UP", 0.93)
                    and visible_rows(frame)
                ):
                    raise Halt("Saved account list not recognized")
            if not sdk_status(self.s, PICKER):
                raise Halt("Login window changed")
            label = selected_label(a)
            if matches(b, 302, label) < 0.89:
                raise Halt("Current login changed")
            if previous is None:
                self.seen_labels.append(label)
            elif matches(b, 302, previous) < 0.89:
                raise Halt("Current login changed while scrolling")
            previous = label
            target = next_row(a, self.seen_labels)
            again = next_row(b, self.seen_labels)
            self.check()
            if self.pause.is_set() or not sdk_status(self.s, PICKER):
                raise Halt("Account selection interrupted")
            if (
                target
                and again
                and abs(target[0] - again[0]) <= 2
                and matches(b, again[0], target[1]) >= 0.89
            ):
                y, patch = again
                self.s.adb.shell(
                    f"input -d {int(self.s.display)} tap 580 {y}", timeout=4
                )
                self.stop.wait(1.15)
                return patch
            if target or again:
                raise Halt("Account list changed during selection")
            rows = visible_rows(b)
            if any(
                len(page) == len(rows)
                and all(matches(b, y, p) >= 0.89 for y, p in zip(rows, page))
                for page in pages
            ):
                break
            pages.append([b[y - 18 : y + 18, 467:812].copy() for y in rows])
            if len(rows) < 2:
                break
            self.s.adb.shell(
                f"input -d {int(self.s.display)} swipe 580 {rows[-1]} 580 {rows[0]} 580",
                timeout=4,
            )
            self.stop.wait(1)
        raise Halt(
            "No distinct saved login found. Check the account count and masked labels."
        )

    def prompt(self, keys, activity=None, expected_label=None, timeout=20):
        deadline = self.clock() + timeout
        last = None
        while self.clock() < deadline:
            self.check()
            if self.pause.is_set():
                self.stop.wait(0.15)
                last = None
                continue
            rgb = self.s.read()
            v = View(rgb)
            if not all(v.hit(k, 0.88) for k in keys) or (
                activity and not sdk_status(self.s, activity)
            ):
                last = None
                self.stop.wait(0.22)
                continue
            x, y = v.point(keys[-1])
            if expected_label is not None and matches(rgb, 302, expected_label) < 0.89:
                raise Halt("Selected profile was not confirmed. Login cancelled.")
            if last != (x, y):
                last = x, y
                self.stop.wait(0.25)
                continue
            self.check()
            if self.pause.is_set():
                continue
            if activity:
                # SDK dialogs are static. Verify their exact foreground activity,
                # virtual display, content and task again just before selection.
                if not sdk_status(self.s, activity):
                    raise Halt("Login window changed")
                self.check()
                self.s.adb.shell(
                    f"input -d {int(self.s.display)} tap {int(x)} {int(y)}", timeout=4
                )
            else:
                self.s.input("tap", x, y)
            self.stop.wait(1.15)
            return
        raise Halt(
            "Saved account picker unavailable at "
            + keys[-1]
            + ". Complete sign-in on the phone."
        )

    def switch(self):
        self.active = "Switch account"
        self.note("Returning to the title screen")
        self.navigate(MENU)
        self.tap(
            self.wait(MENU, when=lambda v: v.hit("AC_EXIT", 0.72)),
            lambda v: v.point("AC_EXIT", 0.72),
            "Return to login",
        )
        self.prompt(["AC_RETURN", "AC_YES"])
        self.s.europe_verified = False
        self.tap(
            self.wait(START, timeout=100),
            lambda v: v.point("AC_OUT", 0.89),
            "Switch saved account",
        )
        self.prompt(["AC_SWITCH", "AC_OK"], CONFIRM)
        self.prompt(["AC_LOGO", "AC_LOGIN", "AC_DOWN"], PICKER)
        label = self.pick()
        self.prompt(["AC_LOGO", "AC_DOWN", "AC_LOGIN"], PICKER, label)
        self.wait(START, timeout=100)

    def summary(self):
        return "\n\n".join(self.parts)
