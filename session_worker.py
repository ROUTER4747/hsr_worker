"""Single USB worker shared by the desktop frontends."""

import queue
import time

from PIL import Image, ImageDraw

from bridge import Session, m7
from checks import dual, tour
from farm import FarmPlan, FarmRoutine
from profiles import GroupPlan, GroupRoutine
from routine import Routine, save_report
from vision import classify, describe, measure
from weekly import WeeklyPlan, WeeklyRoutine


def message(error):
    if isinstance(error, m7.DeviceError):
        return f"Android • {error.code}"
    if isinstance(error, (ConnectionError, OSError)):
        return "Connection lost. Check the USB cable and unlock the phone."
    if (
        isinstance(error, RuntimeError)
        and str(error)
        and str(error)[0].isupper()
        and "adb" not in str(error)
    ):
        return str(error).splitlines()[0][:130]
    return f"Error {type(error).__name__}. Check USB and restart the session."


def snapshot(image):
    masked = image.copy()
    draw = ImageDraw.Draw(masked)
    for x, y, r, b in m7.UID_MASKS_720P:
        draw.rectangle((x, y, r, b), fill="#101621")
    draw.rectangle((0, 625, 1280, 720), fill="#101621")
    return masked


class SessionWorker:
    def worker(self):
        def send(kind, item):
            self.events.put((kind, item))

        def push(s, view=None):
            rgb = s.read() if view is None else view.rgb
            scores = measure(rgb) if view is None else view.s
            # Keep masked account labels out of the desktop preview and exports.
            image = Image.fromarray(rgb)
            if scores.get("AC_LOGO", (0,))[0] >= 0.88:
                ImageDraw.Draw(image).rectangle((320, 250, 955, 720), fill="#101621")
            self.latest = (
                time.monotonic(),
                image,
                classify(scores),
                describe(scores) if view is None else view.page,
                s.seq,
                s.age,
            )
            transitions = getattr(self, "transitions", None)
            if transitions is not None and (
                not transitions or transitions[-1]["page"] != self.latest[3]
            ):
                markers = {
                    k: round(float(v[0]), 3) for k, v in scores.items() if v[0] >= 0.80
                }
                transitions.append(
                    {
                        "time": time.strftime("%H:%M:%S"),
                        "seq": s.seq,
                        "page": self.latest[3],
                        "markers": markers,
                    }
                )

        try:
            with Session() as s:
                s.open(stop=self.stop)
                send("connected", s.info)
                timeout_since = time.monotonic()
                while not self.stop.is_set():
                    try:
                        push(s)
                    except m7.DeviceError as e:
                        if (
                            e.code == "timeout"
                            and time.monotonic() - timeout_since < 25
                        ):
                            continue
                        raise
                    timeout_since = time.monotonic()
                    try:
                        kind, args = self.pending.get_nowait()
                    except queue.Empty:
                        continue
                    try:
                        if self.stop.is_set():
                            break
                        if kind == "routine":
                            plan = args[0]
                            farming = isinstance(plan, FarmPlan)
                            routine_type = (
                                GroupRoutine
                                if isinstance(plan, GroupPlan)
                                else FarmRoutine
                                if farming
                                else WeeklyRoutine
                                if isinstance(plan, WeeklyPlan)
                                else Routine
                            )
                            options = (
                                {"after_batch": self.after_batch} if farming else {}
                            )
                            if isinstance(plan, GroupPlan):
                                options = {
                                    "after_batch": self.after_batch,
                                    "folder": self.home,
                                }
                            job = routine_type(
                                s,
                                plan,
                                self.stop,
                                self.pause,
                                lambda msg: send("stage", msg),
                                lambda v: push(s, v),
                                **options,
                            )
                            job.accept_terms = len(args) > 1 and args[1] is True
                            self.last_job = job
                            if isinstance(job, WeeklyRoutine):
                                job.monitor.roster_signal = lambda team: send(
                                    "roster", team
                                )
                                job.monitor.match_signal = lambda msg: send(
                                    "match", msg
                                )
                            try:
                                ok = job.run()
                            finally:
                                report = job.summary()
                                try:
                                    path = save_report(report)
                                except OSError:
                                    path = None
                                    send("note", "Couldn’t record the report on disk")
                                if (
                                    path
                                    and isinstance(job, WeeklyRoutine)
                                    and job.problem
                                ):
                                    try:
                                        job.monitor.save(
                                            path.parent.parent
                                            / "Diagnostics"
                                            / path.stem,
                                            job.problem,
                                        )
                                    except OSError:
                                        send("note", "Could not save diagnostics")
                                send("report", (report, path))
                            if ok and plan.close:
                                self.stop.set()
                        elif kind == "tour":

                            def report(t):
                                send("note", t)
                                push(s)

                            tour(s, self.stop, report, *args)
                        elif kind == "dual":
                            dual(s, self.stop)
                            send("note", "Contacts released")
                        else:
                            a, b, dt, scene, created = args
                            if (
                                scene != self.latest[2]
                                or time.monotonic() - created > 0.6
                                or s.age > 500
                            ):
                                raise RuntimeError("Repeat the action.")
                            if self.latest[3].startswith("Terms"):
                                raise RuntimeError(
                                    "The decision on the terms is made on the phone."
                                )
                            if max(abs(x - y) for x, y in zip(a, b)) < 8 and dt < 0.45:
                                s.input("tap", *a)
                            else:
                                s.drag(a, b, dt, self.stop)
                    except (ValueError, RuntimeError, m7.DeviceError) as e:
                        send("note", message(e))
                    finally:
                        send("ready", kind)
        except Exception as e:  # noqa: BLE001 - display sanitized errors at the UI boundary
            send("error", message(e))
        finally:
            send("end", None)
