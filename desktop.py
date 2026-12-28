"""Private newline JSON pipes to Flutter. Only the worker opens a game session."""

import base64
import io
import json
import queue
import sqlite3
import sys
import threading
import time
from collections import deque
from dataclasses import asdict, replace
from datetime import datetime

import diagnostics
from bridge import usb
from combat import NAMES
from farm import FarmPlan
from ledger import Ledger, exclusive, game_day
from planner import (
    HOME,
    QUICK_CONFIG,
    Settings,
    Usage,
    integer,
    schedule,
)
from profiles import GroupPlan, Profiles, config, profile_plan
from reveal import reveal
from routine import TASKS, Halt, Plan
from session_worker import SessionWorker, message, snapshot
from vision import GUIDE, WORLD
from weekly import WeeklyPlan


def make_plan(data, cfg=None):
    action = data["action"]
    if action not in ("check", "collect"):
        raise ValueError("Unknown command")
    collect = action == "collect"
    tasks = tuple(k for k in TASKS if k in data["tasks"])
    opts = (data["monthly"] is True, data["close"] is True)
    if data.get("allAccounts") is True:
        if cfg is not None:
            raise Halt("Use a single linked profile for farming")
        return GroupPlan(collect, tasks, *opts, shared=True)
    if cfg is None:
        return Plan(collect, tasks, *opts)
    if data.get("only") is not None:
        cfg = replace(
            cfg, targets=tuple(t for t in cfg.targets if t.id == data["only"])
        )
    if not any(t.enabled for t in cfg.targets):
        raise ValueError("Add an active target")
    tasks = tuple(
        k
        for k in TASKS
        if (k in tasks and (collect or k == "assign")) or k in ("daily", "energy")
    )
    return FarmPlan(collect, tasks, *opts, cfg)


def info(home, initial=False):
    data = {}
    with Profiles(home) as book:
        data.update(profiles=book.public(), acceptTerms=book.consent())
        profile = book.bound()
        used = book.usage(profile, game_day()) if profile else Usage()
        data.update(
            pending=book.pending(),
            bound=bool(profile),
            spent=used.spent,
            counts=dict(used.counts),
        )
    if initial:
        data["supports"] = NAMES
        cfg = Settings.load(home / "farm.json")
        if cfg.quick:
            raise ValueError("Invalid queue")
        data["queue"] = asdict(cfg)
        quick = home / QUICK_CONFIG.name
        choice = Settings.load(quick) if quick.exists() else cfg
        t = next((t for t in choice.targets if t.enabled), None)
        if t:
            data["quick"] = {
                "id": t.id,
                "team": t.team,
                "mode": "runs" if choice.mode == "runs" else "all",
                "count": t.count if choice.mode == "runs" else 1,
            }
    return data


def emit(event, **values):
    print(
        json.dumps(
            dict(event=event, **values), ensure_ascii=False, separators=(",", ":")
        ),
        flush=True,
    )


class Desktop(SessionWorker):
    def __init__(self, home=HOME):
        self.home = home
        self.events = queue.SimpleQueue()
        self.pending = queue.Queue()
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.after_batch = threading.Event()
        self.live = self.busy = self.auto = self.farming = self.probing = False
        self.latest = None
        self.thread = None
        self.history = []
        self.last_job = self.last_plan = self.final_frame = None
        self.transitions = deque(maxlen=60)
        self.device_info = {}
        self.paths = {}
        self.last_sent = None
        self.last_scene = None

    def state(self):
        emit(
            "state",
            live=self.live,
            busy=self.busy,
            auto=self.auto,
            farm=self.farming,
            stopping=self.live and self.stop.is_set(),
            paused=self.pause.is_set(),
            after=self.after_batch.is_set(),
        )

    def log(self, text, level="note"):
        self.history.append(time.strftime("%H:%M:%S") + "   " + text)
        del self.history[:-300]
        emit(level, text=text)

    def reports(self):
        folder = self.home / "Reports"
        self.paths = {
            p.name: p
            for p in sorted(folder.glob("*.txt"), reverse=True)
            if not p.is_symlink() and p.is_file()
        }
        emit("reports", items=list(self.paths))

    def probe(self):
        try:
            self.events.put(("usb", usb()[2]))
        except Exception as e:  # noqa: BLE001 - USB errors are sanitized below
            self.events.put(("usb", {"error": message(e)}))

    def sync(self, initial=False):
        self.reports()
        emit("data", **info(self.home, initial))

    def event(self, key, val):
        if key == "connected" or (
            key == "usb" and not self.live and not self.last_plan
        ):
            self.device_info = {
                k: val[k] for k in ("model", "android", "api", "error") if k in val
            }
        if key == "usb":
            self.probing = False
            if not self.live:
                emit("usb", **val)
        elif key == "connected":
            emit("usb", **val)
            self.log("Virtual screen connected")
        elif key == "roster":
            emit("roster", team=val)
        elif key == "match":
            emit("match", text=val)
        elif key == "report":
            text, path = val
            self.reports()
            emit("report", text=text, file=path.name if path else None, finished=True)
        elif key in ("ready", "end"):
            self.auto = self.farming = self.busy = False
            self.pause.clear()
            self.after_batch.clear()
            if key == "end":
                self.live = False
                self.final_frame = self.latest
                self.latest = self.last_sent = None
                self.log("Session complete")
            self.state()
            if key == "end" or val == "routine":
                self.sync()
        else:
            self.log(val, key)

    def frame(self):
        frame = self.latest
        if (
            not self.live
            or self.stop.is_set()
            or not frame
            or frame[0] == self.last_sent
        ):
            return
        ts, img, scene, title, seq, age = frame
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=84)
        self.last_sent = ts
        self.last_scene = scene
        emit(
            "frame",
            image=base64.b64encode(buf.getvalue()).decode(),
            ts=ts,
            title=title,
            world=scene == WORLD,
            canSave=scene in (WORLD, GUIDE),
            seq=seq,
            age=age,
        )

    def run_plan(self, plan, accept_terms=False):
        if self.busy or (self.live and self.stop.is_set()):
            raise Halt("Session busy")
        if isinstance(plan, FarmPlan) and plan.collect:
            with Ledger(self.home) as book:
                if book.pending():
                    raise Halt("Check the unfinished battle in the settings")
                usage = (
                    book.usage(book.bound(), game_day()) if book.bound() else Usage()
                )
                if not schedule(plan.config, usage, 300, 0):
                    raise Halt("Check the daily limits and remaining runs")
        self.last_plan = plan
        self.last_job = self.final_frame = None
        self.transitions.clear()
        self.history.clear()
        if not self.live:
            self.pending = queue.Queue()
            self.stop.clear()
            self.live = True
            self.thread = threading.Thread(target=self.worker)
            self.thread.start()
        self.after_batch.clear()
        if plan:
            self.busy = self.auto = True
            self.farming = isinstance(plan, (FarmPlan, GroupPlan)) and plan.collect
            self.pending.put(("routine", (plan, True) if accept_terms else (plan,)))
        self.state()
        emit("started")

    def command(self, d):
        op = d["op"]
        if op == "init":
            self.sync(True)
        elif op == "refresh":
            self.sync()
        elif op == "probe":
            if not self.probing and not self.live:
                self.probing = True
                threading.Thread(target=self.probe, daemon=True).start()
        elif op == "stop":
            if self.live:
                self.stop.set()
                self.pause.clear()
                self.state()
        elif op == "pause" and self.auto:
            (self.pause.clear if self.pause.is_set() else self.pause.set)()
            self.state()
        elif op == "after" and self.farming:
            self.after_batch.set()
            self.state()
        elif op == "read":
            path = self.paths[d["file"]]
            emit("report", text=path.read_text(encoding="utf-8"), file=path.name)
        elif op == "finder":
            reveal(self.paths[d["file"]])
        elif op == "diagnostics":
            try:
                path = diagnostics.export(self)
            except (OSError, ValueError, TypeError, RuntimeError):
                emit("diagnosticError")
            else:
                emit("diagnosticSaved", file=path.name)
                reveal(path)
        elif op == "export":
            folder = self.home / "Exports"
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = folder / datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
            if d.get("image"):
                if (
                    not self.live
                    or self.busy
                    or not self.latest
                    or self.latest[2] not in (WORLD, GUIDE)
                ):
                    raise Halt("Save a frame in the overworld or guide")
                path = path.with_suffix(".png")
                snapshot(self.latest[1]).save(path)
            else:
                path = path.with_suffix(".txt")
                path.write_text("\n".join(self.history) + "\n", encoding="utf-8")
            reveal(path)
        elif self.busy or self.live and self.stop.is_set():
            raise Halt("Wait for the action to be completed")
        elif op == "consent":
            with Profiles(self.home) as store:
                store.accept(d["enabled"])
            self.sync()
        elif op == "saveProfile":
            value = {"tasks": d["tasks"], "config": d.get("config")}
            profile_plan(value)
            with exclusive(self.home), Profiles(self.home) as store:
                store.save_profile(d["key"], value)
            self.sync()
            emit("saved")
        elif op == "group":
            action = d["action"]
            if action not in ("detect", "check", "collect"):
                raise ValueError("Invalid group action")
            with Profiles(self.home) as store:
                if action != "detect":
                    store.jobs(action == "collect", d.get("keys"))
                count = d.get("count", 1)
                if type(count) is not int or count < 1:
                    raise ValueError("Enter a positive account count")
                self.run_plan(
                    GroupPlan(
                        collect=action == "collect",
                        close=d.get("close") is True,
                        discover=action == "detect",
                        count=count,
                        keys=tuple(d["keys"]) if "keys" in d else None,
                    ),
                    store.consent(),
                )
        elif op in ("unbind", "ack"):
            with exclusive(self.home), Ledger(self.home) as book:
                if op == "unbind":
                    book.unbind()
                else:
                    book.acknowledge(d["key"])
            self.sync()
        elif op == "weekly":
            plan = WeeklyPlan(mode=d["mode"], action=d["action"])
            if plan.action == "resume" and not self.live:
                raise Halt("Open the game session to continue")
            self.run_plan(plan, d.get("acceptTerms") is True)
        elif op in ("save", "run"):
            cfg = config(d["config"]) if "config" in d else None
            if cfg:
                cfg.save(self.home / ("quick-farm.json" if cfg.quick else "farm.json"))
            if op == "run":
                self.run_plan(make_plan(d, cfg), d.get("acceptTerms") is True)
            else:
                emit("saved")
        elif op == "manual" and not self.live:
            self.run_plan(None)
        elif op in ("gesture", "tour", "dual") and self.live and self.latest:
            args = ()
            if op == "gesture":
                if (
                    self.last_scene != self.latest[2]
                    or not 0 <= time.monotonic() - float(d["ts"]) <= 0.5
                ):
                    raise Halt("The frame has changed")

                def point(q):
                    return (integer(q[0], 0, 1279), integer(q[1], 0, 719))

                args = (
                    point(d["a"]),
                    point(d["b"]),
                    max(0.01, min(float(d["duration"]), 5)),
                    self.last_scene,
                    time.monotonic(),
                )
            elif self.latest[2] != WORLD:
                raise Halt("Return to the open world")
            elif op == "tour":
                args = (5 if d["repeat"] else 1,)
            self.busy = True
            self.pending.put((op, args))
            self.state()
        else:
            raise Halt("Action unavailable")


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

    app = Desktop()

    def reader():
        for line in sys.stdin:
            app.events.put(("command", line))
        app.events.put(("quit", None))

    threading.Thread(target=reader, daemon=True).start()
    next_frame = 0
    try:
        while True:
            try:
                k, v = app.events.get(timeout=0.03 if app.live else 1)
                if k == "quit":
                    break
                if k == "command":
                    app.command(json.loads(v))
                else:
                    app.event(k, v)
            except queue.Empty:
                pass
            except (
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                Halt,
                sqlite3.Error,
                OSError,
            ) as exc:
                app.log(
                    str(exc)
                    if isinstance(exc, (ValueError, Halt))
                    else "Failed to perform the action. Check the data and file access.",
                    "error",
                )
            if app.live and time.monotonic() >= next_frame:
                app.frame()
                next_frame = time.monotonic() + 0.09
    except BrokenPipeError:
        pass
    finally:
        app.stop.set()
        app.pause.clear()
        if app.thread:
            app.thread.join()


if __name__ == "__main__":
    main()
