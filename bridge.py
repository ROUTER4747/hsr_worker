"""One USB device, one M7A session. Never send input to display 0."""

import hashlib
import os
import re
import secrets
import sys
import time
from collections import deque
from contextlib import suppress
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor/m7a/Android/device-service/scripts"))
import device_client as m7

if getattr(sys, "frozen", False):
    os.environ["PATH"] = (
        str(ROOT) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")
    )
PACKAGE = "com.HoYoverse.hkrpgoversea"
SIZE = (1280, 720)


def usb():
    lines = [
        s.split() for s in m7.Adb().run("devices", "-l").splitlines()[1:] if s.strip()
    ]
    ready = [
        s[0]
        for s in lines
        if len(s) > 1
        and s[1] == "device"
        and (
            any(v.startswith("usb:") for v in s)
            or (
                sys.platform == "win32"
                and re.fullmatch(r"[a-zA-Z0-9_-]+", s[0])
                and not s[0].startswith("emulator-")
            )
        )
    ]
    if not ready:
        raise RuntimeError(
            "Unlock the phone and authorize debugging over USB."
            if lines
            else "Connect your phone via USB and enable debugging."
        )
    if len(ready) != 1:
        raise RuntimeError("Connect only one phone via USB.")
    adb = m7.Adb(ready[0])
    info = (
        adb.shell(
            "getprop ro.product.model; getprop ro.build.version.release; getprop ro.build.version.sdk"
        )
        .strip()
        .splitlines()
    )
    if int(info[2]) < 29:
        raise RuntimeError("Requires Android 10 or newer.")
    resolved = adb.shell(
        f"cmd package resolve-activity --brief --user current -a android.intent.action.MAIN -c android.intent.category.LAUNCHER {PACKAGE}"
    )
    component = resolved.strip().splitlines()[-1] if resolved.strip() else ""
    if not re.fullmatch(re.escape(PACKAGE) + r"/[\w.$]+", component):
        raise RuntimeError(
            "The international HSR client was not found in the current profile."
        )
    return adb, component, {"model": info[0], "android": info[1], "api": int(info[2])}


def playable(status, display):
    dog = status.get("watchdog", {})
    power = status.get("power", {})
    task = dog.get("task") or {}
    return bool(
        display
        and display > 0
        and power.get("interactive")
        and power.get("keyguard_locked") is False
        and dog.get("package") == PACKAGE
        and dog.get("target_display_id") == display
        and task.get("display_id") == display
        and task.get("visible")
        and not dog.get("sdk_window")
    )


class Session:
    def __init__(self):
        self.adb = None
        self.client = None
        self.handle = None
        self.display = None
        self.held = set()
        self.remote = "/data/local/tmp/hsr-worker-" + secrets.token_hex(6)
        self.recent_inputs = deque(maxlen=40)
        self.seq = 0
        self.launched = False

    def open(self, launch=True, stop=None):
        def check_stopped():
            if stop and stop.is_set():
                raise RuntimeError("Stopped by user")

        check_stopped()
        self.adb, component, self.info = usb()
        jar = ROOT / "service.jar"
        if (
            hashlib.sha256(jar.read_bytes()).hexdigest()
            != (ROOT / "service.sha256").read_text(encoding="utf-8").split()[0]
        ):
            raise RuntimeError("Incorrect service checksum.")
        # Keep adjacent runs independent. Do not replace an existing M7A instance.
        m7.REMOTE_JAR = self.remote + ".jar"
        m7.REMOTE_LOG = self.remote + ".log"
        m7.MAIN_CLASS = "org.march7th.deviceservice.Main --no-replace"
        check_stopped()
        self.handle = m7.start_service(self.adb, jar, idle_timeout=12)
        self.client = self.handle.connect(timeout=4)
        state = self.ask("status")["power"]
        if not state.get("interactive") or state.get("keyguard_locked") is not False:
            raise RuntimeError("Unlock the phone and try again.")
        self.ask("keep_awake", on=True)
        disp = self.ask(
            "create_display", width=1280, height=720, dpi=240, name="HSR Worker"
        )
        if disp["display_id"] <= 0 or (disp["width"], disp["height"]) != SIZE:
            raise RuntimeError("Isolated screen not created.")
        self.display = disp["display_id"]
        if launch:
            check_stopped()
            self.ask(
                "watchdog",
                package=PACKAGE,
                main_activity=component.split("/")[1],
                display_id=self.display,
                auto_focus=False,
                auto_move_back=True,
                relaunch=False,
            )
            check_stopped()
            self.ask("stop_app", package=PACKAGE, timeout=8)
            check_stopped()
            self.ask(
                "launch",
                component=component,
                display_id=self.display,
                wait=False,
                timeout=12,
            )
            self.launched = True
        return self

    def ask(self, cmd, **kw):
        return self.client.request(cmd, **kw)[0]

    def read(self):
        try:
            h, p = self.client.frame(encoding="rgb", timeout_ms=900)
        except (ConnectionError, TimeoutError):
            # Only retry reads. Never replay a touch or launch a new service.
            if not self.handle or self.held or not self.display:
                raise
            self.client.close()
            self.client = self.handle.connect(timeout=4)
            status = self.ask("status")
            dog = status.get("watchdog", {})
            if (
                dog.get("package") != PACKAGE
                or dog.get("target_display_id") != self.display
            ):
                raise ConnectionError(
                    "The original game display is no longer available"
                ) from None
            h, p = self.client.frame(encoding="rgb", timeout_ms=900)
        if (
            h["display_id"] != self.display
            or (h["width"], h["height"]) != SIZE
            or len(p) != 1280 * 720 * 3
        ):
            raise RuntimeError("The frame does not match the game’s display.")
        self.seq = h["seq"]
        self.age = h["age_ms"]
        return np.frombuffer(p, dtype=np.uint8).reshape((720, 1280, 3))

    def input(self, action, x, y, finger=0):
        if (
            not self.display
            or self.display <= 0
            or finger not in (0, 1)
            or not (0 <= x < 1280 and 0 <= y < 720)
        ):
            raise ValueError("Inadmissible display or coordinates")
        if action not in ("tap", "down", "move", "up"):
            raise ValueError(action)
        if action in ("tap", "down"):
            st = self.ask("status")
            if (
                not playable(st, self.display)
                or not 0 <= st["frame"].get("age_ms", -1) <= 1250
            ):
                raise RuntimeError("No fresh shot, play off-display or phone locked.")
        if action in ("move", "up") and finger not in self.held:
            raise ValueError("No active touch")
        if action in ("tap", "down") and finger in self.held:
            raise ValueError("Touching is active")
        args = {
            "display_id": self.display,
            "x": int(x),
            "y": int(y),
            "pointer_id": finger,
        }
        if action == "tap":
            out = self.ask("tap", **args)
        else:
            if action == "down":
                self.held.add(finger)
            out = self.ask("touch", action=action, **args)
            if action == "up":
                self.held.discard(finger)
        if not out.get("delivered") or out["display_id"] != self.display:
            raise RuntimeError("Android failed to confirm the touch.")
        if action != "move":
            self.recent_inputs.append(
                {
                    "time": time.strftime("%H:%M:%S"),
                    "action": action,
                    "x": int(x),
                    "y": int(y),
                    "seq": out["seq"],
                }
            )
        return out["seq"]

    def drag(self, start, end, duration, stop):
        # Pace both holds and swipes with an upper bound and cancellation.
        length = max(0.10, min(1.5, duration))
        count = max(5, int(length * 40))
        try:
            self.input("down", *start)
            for i in range(1, count + 1):
                if stop.wait(length / count):
                    return
                point = [round(a + (b - a) * i / count) for a, b in zip(start, end)]
                self.input("move", *point)
            self.input("up", *end)
        finally:
            self.release()

    def release(self):
        for f in tuple(self.held):
            with suppress(Exception):
                self.ask(
                    "touch",
                    display_id=self.display,
                    action="up",
                    pointer_id=f,
                    timeout=1,
                )
            self.held.discard(f)

    def close(self):
        if self.client:
            self.release()
            if self.launched:
                with suppress(Exception):
                    state = self.ask("status", timeout=1)
                    task = state.get("watchdog", {}).get("task") or {}
                    if task.get("display_id") == self.display:
                        self.ask("stop_app", package=PACKAGE, timeout=3)
                self.launched = False
            for cmd, kw in [("keep_awake", {"on": False}), ("shutdown", {})]:
                with suppress(Exception):
                    self.ask(cmd, timeout=1, **kw)
            self.client.close()
            self.client = None
        if self.handle:
            with suppress(Exception):
                self.handle.remove_forward()
            self.handle = None
        if self.adb:
            with suppress(Exception):
                self.adb.shell(f"rm -f {self.remote}.jar {self.remote}.log", timeout=3)
            self.adb = None
        self.display = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
