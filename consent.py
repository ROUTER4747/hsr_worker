"""Explicit, single-run consent for the two required HSR documents only."""

from bridge import PACKAGE
from screens import View

PROTOCOL = PACKAGE + "/com.combosdk.module.ua.OverseaProtocolActivity"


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


def consent_target(v):
    if not all(
        v.hit("HSR_" + k, 0.90) for k in ("TERMS", "BOTH", "TOS", "PRIVACY", "ACCEPT")
    ):
        return None
    x, y = v.point("HSR_BOTH")
    x -= 150
    checked = []
    for dy in (0, 45, 90):
        patch = v.rgb[y + dy - 8 : y + dy + 8, x - 8 : x + 8]
        checked.append(
            float(
                (
                    (patch[:, :, 0] > 228)
                    & (patch[:, :, 1] > 160)
                    & (patch[:, :, 2] < 162)
                ).mean()
            )
            > 0.5
        )
    ax, ay = v.point("HSR_ACCEPT")
    red, green, blue = v.rgb[ay, ax + 110]
    if all(checked) and red > 235 and green > 170 and blue < 165:
        return "accept", ax, ay
    if not any(checked) and abs(int(red) - int(blue)) < 15 and 185 < red < 232:
        return "select", x, y
    return None


def accept_notice(job):
    from routine import Halt

    if getattr(job, "accept_terms", False) is not True:
        raise Halt("Review the Terms of Service and Privacy Policy on your phone")
    for phase in ("select", "accept"):
        job.check()
        first = consent_target(View(job.s.read()))
        job.stop.wait(0.25)
        target = consent_target(View(job.s.read()))
        if not first or first != target or not sdk_status(job.s, PROTOCOL):
            raise Halt("Unrecognized agreement. Review it on the phone.")
        action, x, y = target
        if phase == "select" and action == "accept":
            continue
        if action != phase or job.pause.is_set():
            raise Halt("Could not verify both required documents")
        job.check()
        job.s.adb.shell(f"input -d {int(job.s.display)} tap {x} {y}", timeout=4)
        job.stop.wait(0.9)
    job.note("Accepted the HSR Terms of Service and Privacy Policy for this login")
