"""One local support file. No ADB calls, credential stores or report directories."""

import io
import json
import os
import platform
import re
import sys
import tempfile
import time
import zipfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from dungeons import DEFEAT, FIGHT, PREP, TEAM, VICTORY
from screens import ASSIGN, CALENDAR, DAILY, INDEX, PASS, RECEIPT, XP
from session_worker import snapshot
from vision import GUIDE, WORLD

SAFE = {
    WORLD,
    GUIDE,
    DAILY,
    INDEX,
    PASS,
    XP,
    ASSIGN,
    CALENDAR,
    RECEIPT,
    PREP,
    TEAM,
    FIGHT,
    VICTORY,
    DEFEAT,
}
PRIVATE = re.compile(
    r"(?i)(?:[^\s@]+@[^\s@]+|(?:token|password|serial|uid|bearer|authorization|cookie)\b[^\n]*"
    r"|(?:/Users/|/home/|/private/|[a-zA-Z]:[\\/])[^\n]*|\d{7,}|[a-f0-9]{16,})"
)


def clean(data):
    if isinstance(data, str):
        return PRIVATE.sub("[redacted]", data)
    if isinstance(data, (tuple, list)):
        return [clean(v) for v in data]
    if isinstance(data, dict):
        return {k: clean(v) for k, v in data.items()}
    return data


def stack(worker):
    # Never dump locals, exception messages or absolute paths.
    result = []
    if worker and worker.is_alive():
        frame = sys._current_frames().get(worker.ident)
        while frame and len(result) < 40:
            result.append(
                f"{Path(frame.f_code.co_filename).name}:{frame.f_lineno} {frame.f_code.co_name}"
            )
            frame = frame.f_back
    return result


def export(app):
    now = datetime.now().astimezone()
    job = app.last_job
    data = {
        "version": "0.8.0",
        "created": now.isoformat(timespec="seconds"),
        "platform": platform.system(),
        "os_version": platform.mac_ver()[0]
        if sys.platform == "darwin"
        else platform.release(),
        "arch": platform.machine(),
        "device": app.device_info,
        "session": {
            "live": app.live,
            "busy": app.busy,
            "paused": app.pause.is_set(),
            "stopping": app.stop.is_set(),
            "after_batch": app.after_batch.is_set(),
        },
        "worker_stack": stack(app.thread),
        "plan": asdict(app.last_plan) if app.last_plan else None,
        "timeline": list(app.transitions),
        "events": app.history[-300:],
    }
    images = {}
    if job:
        data["routine"] = {
            k: getattr(job, k, "") for k in ("active", "problem", "pending", "last_seq")
        }
        data["inputs"] = list(getattr(job.s, "recent_inputs", ()))
        monitor = getattr(job, "monitor", None)
        if monitor:
            pending = monitor.pending
            data["match"] = {
                "events": list(monitor.history),
                "unverified": pending.step.description if pending else "",
            }
            # Monitor.capture already requires in-match anchors and masks UID areas.
            for i, jpg in enumerate(list(monitor.frames)):
                images[f"match-{i + 1}.jpg"] = jpg
    frame = app.latest or app.final_frame
    if frame:
        ts, img, scene, title, seq, age = frame
        data["screen"] = {
            "scene": scene,
            "title": title,
            "sequence": seq,
            "capture_ms": age,
            "since_frame_ms": max(0, round((time.monotonic() - ts) * 1000)),
        }
        if (
            (scene in SAFE or title in SAFE)
            and scene in SAFE | {"Unknown"}
            and img.size == (1280, 720)
        ):
            buf = io.BytesIO()
            snapshot(img).save(buf, format="JPEG", quality=92)
            images["screen.jpg"] = buf.getvalue()
    data["images"] = list(images)
    folder = app.home / "Exports"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / now.strftime("HSR-Worker-%Y%m%d-%H%M%S-%f.zip")
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr(
                "diagnostics.json",
                json.dumps(clean(data), ensure_ascii=False, indent=2),
            )
            for name, blob in images.items():
                out.writestr(name, blob)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return path
