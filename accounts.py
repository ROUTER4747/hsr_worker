"""Two saved Europe profiles. Never enter credentials or change the farming ledger."""

from dataclasses import dataclass

import cv2

from bridge import PACKAGE
from dungeons import FarmView
from routine import Halt, Plan, Routine
from screens import MENU, START, WORLD, View

CONFIRM = PACKAGE + "/com.mihoyo.combo.ConfirmActivity"
PICKER = PACKAGE + "/com.mihoyoos.sdk.platform.SdkActivity"


@dataclass(frozen=True)
class PairPlan(Plan):
    pass


def selected_label(rgb):
    return rgb[284:320, 467:812].copy()


def matches(rgb, cy, patch):
    target = rgb[cy - 40 : cy + 40, 445:843]
    if patch.std() < 10:
        return 0
    return float(
        cv2.minMaxLoc(cv2.matchTemplate(target, patch, cv2.TM_CCOEFF_NORMED))[1]
    )


def other_row(rgb):
    # Match the selected masked label to exactly one of the two list entries.
    # Only the image in RAM is compared. Do not OCR, log or persist account text.
    patch = selected_label(rgb)
    scores = [matches(rgb, y, patch) for y in (400, 497)]
    if max(scores) < 0.89 or min(scores) > 0.84:
        return None
    return 497 if scores[0] > scores[1] else 400


def sdk_status(session, expected):
    status = session.ask("status")
    dog = status.get("watchdog", {})
    task = dog.get("task") or {}
    power = status.get("power", {})
    return (
        session.display
        and session.display > 0
        and dog.get("package") == PACKAGE
        and dog.get("target_display_id") == task.get("display_id") == session.display
        and power.get("interactive")
        and power.get("keyguard_locked") is False
        and task.get("visible")
        and dog.get("sdk_window") == task.get("top_activity") == expected
    )


class PairRoutine(Routine):
    tap_limit = 145

    def account_id(self):
        a = self.wait(WORLD, when=lambda v: bool(FarmView(v.rgb).account), timeout=15)
        value = FarmView(a.rgb).account
        self.wait(WORLD, when=lambda v: value == FarmView(v.rgb).account, timeout=7)
        return value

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
            if keys[-1] == "AC_ROW":
                y = other_row(rgb)
                if not y or not v.hit("AC_UP", 0.93) or not v.hit("AC_LOGO", 0.9):
                    raise Halt(
                        "Could not distinguish two saved accounts. Select a profile manually."
                    )
                x = 580  # middle of the account row, away from the remove icon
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
            if keys[-1] == "AC_ROW":
                return rgb[y - 18 : y + 18, 467:812].copy()
            return None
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
        label = self.prompt(["AC_UP", "AC_ROW"], PICKER)
        self.prompt(["AC_LOGO", "AC_DOWN", "AC_LOGIN"], PICKER, label)
        self.wait(START, timeout=100)

    def run(self):
        self.parts = []
        seen = set()
        for number in (1, 2):
            self.note(f"Profile {number} of 2")
            try:
                if number == 2:
                    self.switch()
                self.login()
                identity = self.account_id()
                if identity in seen:
                    raise Halt(
                        "Same profile detected twice. No repeated reward actions."
                    )
                seen.add(identity)
                self.run_tasks()
                self.parts.append(f"Profile {number}\n" + super().summary())
                if number == 1:
                    self.results = dict.fromkeys(self.results, "Not checked")
                    self.receipts = []
                    self.active = "Login"
            except Exception as e:
                self.problem = str(e) if isinstance(e, Halt) else "Session interrupted"
                self.parts.append(f"Profile {number}\n" + super().summary())
                self.note("Stopped · " + self.problem)
                if isinstance(e, Halt):
                    return False
                raise
        return True

    def summary(self):
        return "\n\n".join(self.parts)
