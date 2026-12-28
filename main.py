"""Local USB console. All device I/O is serialized on one worker thread."""

from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

from bridge import Session, usb
from farm import FarmPlan
from farm_ui import FarmEditor, QuickFarm
from routine import TASKS, Plan
from session_worker import SessionWorker, message, snapshot
from vision import GUIDE, LOGIN, WORLD, describe, measure

BG = "#101621"
CARD = "#1b2535"
TEXT = "#eef3fc"
MUTED = "#9aacc4"
GREEN = "#79e6c6"
BLUE = "#98baff"


class Button(tk.Canvas):
    def __init__(self, parent, text, command, *, accent=False, red=False):
        super().__init__(parent, height=36, highlightthickness=0, bg=BG)
        self.title = text
        self.command = command
        self.enabled = True
        self.accent = accent
        self.red = red
        self.pack(fill="x", pady=3)
        self.bind("<Configure>", self.paint)
        self.bind("<Enter>", lambda e: self.paint(hover=True))
        self.bind("<Leave>", self.paint)
        self.bind("<Button-1>", lambda e: self.command() if self.enabled else None)

    def toggle(self, value):
        if self.enabled != value:
            self.enabled = value
            self.paint()

    def paint(self, event=None, hover=False):
        self.delete("all")
        w = self.winfo_width()
        bg, fg = (GREEN, BG) if self.accent else (CARD, TEXT)
        if self.red:
            bg, fg = "#422834", "#ffbac0"
        if hover and self.enabled:
            bg, fg = BLUE, BG
        if not self.enabled:
            bg, fg = "#171f2d", "#758399"
        self.configure(cursor="hand2" if self.enabled else "")
        self.create_rectangle(0, 0, w, 36, fill=bg, width=0)
        self.create_text(
            w / 2, 18, text=self.title, font=("Helvetica Neue", 13, "bold"), fill=fg
        )


class Toggle(tk.Canvas):
    def __init__(self, parent, text, on=True):
        super().__init__(parent, height=25, bg=BG, highlightthickness=0)
        self.value = on
        self.title = text
        self.enabled = True
        self.pack(fill="x")
        self.bind("<Button-1>", self.flip)
        self.bind("<Configure>", self.paint)

    def flip(self, event=None):
        if self.enabled:
            self.value = not self.value
            self.paint()

    def toggle(self, enabled):
        self.enabled = enabled
        self.paint()

    def paint(self, event=None):
        self.delete("all")
        color = GREEN if self.value else MUTED
        if not self.enabled:
            color = "#50647e"
        self.configure(cursor="hand2" if self.enabled else "")
        self.create_rectangle(
            1, 5, 15, 19, outline=color, fill=color if self.value else CARD
        )
        if self.value:
            self.create_line(4, 12, 7, 15, 13, 9, fill=BG, width=2)
        self.create_text(
            24,
            12,
            text=self.title,
            anchor="w",
            fill=TEXT if self.enabled else MUTED,
            font=("Helvetica Neue", 13),
        )


class App(SessionWorker):
    def __init__(self, root):
        self.root = root
        root.title("HSR Worker   •   0.8.0")
        root.configure(bg=BG)
        width = min(1210, root.winfo_screenwidth() - 60)
        root.geometry(f"{width}x{min(762, root.winfo_screenheight() - 96)}")
        root.minsize(910, 670)
        self.events = queue.SimpleQueue()
        self.pending = queue.Queue()
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.after_batch = threading.Event()
        self.in_farm = False
        self.auto = False
        self.report = ""
        self.report_path = None
        self.running_task = ""
        self.in_tools = False
        self.live = self.busy = self.closing = False
        self.frame = None
        self.scene = None
        self.last = 0
        self.down = None
        self.lines = []
        self.latest = None

        self.probing = False

        def label(parent, text, size=13, color=TEXT, bold=False):
            return tk.Label(
                parent,
                bg=BG,
                fg=color,
                text=text,
                font=("Helvetica Neue", size, "bold" if bold else "normal"),
                anchor="w",
                pady=0,
            )

        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=24, pady=(12, 9))
        label(bar, "HSR", 22, GREEN, True).pack(side="left")
        label(bar, " Worker", 22, TEXT, True).pack(side="left")
        label(bar, "    /    Farm  0.8.0    /    EN  ·  Europe", 14, MUTED).pack(
            side="left"
        )
        self.device = label(bar, "Verification USB…", 14, BLUE, True)
        self.device.pack(side="right")
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        panel = tk.Frame(body, bg=BG, width=248)
        panel.pack(side="right", fill="y", padx=(20, 0))
        panel.pack_propagate(False)
        self.action = Button(
            panel, "Get it all together", lambda: self.automate(True), accent=True
        )
        self.review = Button(panel, "Check only", lambda: self.automate(False))
        self.farm_button = Button(panel, "Farming plan  →", self.farm_action)
        self.pausebutton = Button(panel, "Pause", self.toggle_pause)
        self.stopbutton = Button(panel, "End session   ·   Esc", self.end, red=True)
        self.reportbutton = Button(panel, "Session results", self.show_report)
        self.toolsbutton = Button(panel, "Manual control  →", self.tools)
        self.box = tk.Frame(panel, bg=BG)
        self.box.pack(fill="both", expand=True)
        label(self.box, "Check in the game", 11, MUTED, True).pack(
            fill="x", pady=(11, 4)
        )
        self.flags = {k: Toggle(self.box, name) for k, name in TASKS.items()}
        self.monthly = Toggle(self.box, "Express Supply Pass")
        label(self.box, "AFTER THE SCENERARY", 11, MUTED, True).pack(
            fill="x", pady=(12, 3)
        )
        self.finish = Toggle(self.box, "Close the game", False)
        self.diag = tk.Frame(panel, bg=BG)
        label(self.diag, "Management and verification", 11, MUTED, True).pack(
            fill="x", pady=(11, 4)
        )
        self.startbutton = Button(self.diag, "Open HSR manually", self.start)
        self.manual = tk.BooleanVar(value=False)
        self.ctrl = tk.Checkbutton(
            self.diag,
            variable=self.manual,
            text="Control the mouse",
            anchor="w",
            fg=TEXT,
            bg=BG,
            activebackground=BG,
            activeforeground=TEXT,
            selectcolor=CARD,
            font=("Helvetica Neue", 13),
        )
        self.ctrl.pack(fill="x", pady=3)
        self.once = Button(
            self.diag, "Open and close the guide", lambda: self.submit("tour", 1)
        )
        self.repeated = Button(
            self.diag, "Check 10 transitions", lambda: self.submit("tour", 5)
        )
        self.motion = Button(self.diag, "Two touches", self.confirm_dual)
        self.savebutton = Button(self.diag, "Save frame…", self.save)
        self.export = Button(self.diag, "Save the journal…", self.logfile)
        left = tk.Frame(body, bg=BG)
        left.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(
            left, bg="#090e17", highlightthickness=1, highlightbackground="#273345"
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.render)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        bottom = tk.Frame(left, bg=BG)
        bottom.pack(fill="x", pady=(12, 4))
        self.screen = label(bottom, "No session", 15, GREEN, True)
        self.screen.pack(side="left")
        self.stats = label(bottom, "1280 × 720    •    USB", 13, MUTED)
        self.stats.pack(side="right")
        self.hint = label(
            left,
            "Connect the unlocked phone. The virtual screen is only visible here.",
            13,
            MUTED,
        )
        self.hint.configure(wraplength=610, justify="left", height=2)
        self.hint.pack(fill="x")
        self.log = label(left, "", 12, BLUE)
        self.log.configure(justify="left", anchor="nw", height=3, wraplength=730)
        self.log.pack(fill="x", pady=(6, 0))
        self.note(
            "“Collecting it all doesn’t waste energy. Open ’farming Plan’ to fight”."
        )
        root.bind("<Escape>", lambda _: self.end())
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.createcommand("tk::mac::Quit", self.quit)
        self.update_buttons()
        self.poll()
        self.probe()

    def note(self, text):
        self.lines.append(time.strftime("%H:%M:%S") + "  " + text)
        self.log.configure(text="\n".join(self.lines[-3:]))
        self.update_buttons()

    def tools(self):
        self.in_tools = not self.in_tools
        self.box.pack_forget()
        self.diag.pack_forget()
        if self.in_tools:
            self.farm_button.pack_forget()
        else:
            self.farm_button.pack(fill="x", pady=3, before=self.pausebutton)
        (self.diag if self.in_tools else self.box).pack(fill="both", expand=True)
        self.toolsbutton.title = (
            "←  Towards award selection" if self.in_tools else "Manual control  →"
        )
        self.toolsbutton.paint()
        self.manual.set(False)

    def toggle_pause(self):
        if not self.auto:
            return
        if self.pause.is_set():
            self.pause.clear()
        else:
            self.pause.set()
        self.update_buttons()

    def show_report(self):
        if not self.report:
            return
        window = tk.Toplevel(self.root, bg=BG)
        window.title("HSR Worker   /   Results")
        window.geometry("700x525")
        window.minsize(490, 350)
        if self.report_path:
            path = self.report_path

            def finder():
                from reveal import reveal

                reveal(path)

            Button(window, "Show the report in Finder", finder)
        content = tk.Text(
            window,
            bg=CARD,
            fg=TEXT,
            wrap="word",
            borderwidth=0,
            highlightthickness=0,
            font=("Helvetica Neue", 15),
            padx=20,
            pady=16,
            spacing3=7,
        )
        content.pack(fill="both", expand=True, padx=12, pady=12)
        content.insert("end", self.report)
        content.configure(state="disabled")

    def farm_action(self):
        if self.in_farm:
            self.after_batch.set()
            self.note("There will be no new series.")
            return
        if not self.busy and not self.closing:
            QuickFarm(self.root, self.farm_dispatch)

    def farm_dispatch(self, cfg, collect):
        if self.busy or self.closing:
            return
        tasks = tuple(
            k
            for k, t in self.flags.items()
            if (t.value and (collect or k == "assign")) or k in ("daily", "energy")
        )
        plan = FarmPlan(collect, tasks, self.monthly.value, self.finish.value, cfg)
        if self.in_tools:
            self.tools()
        if not self.live:
            self.start(plan)
        else:
            self.queue_plan(plan)

    def automate(self, collect):
        if self.busy or self.closing:
            return
        tasks = tuple(k for k, t in self.flags.items() if t.value)
        plan = Plan(collect, tasks, self.monthly.value, self.finish.value)
        if self.in_tools:
            self.tools()
        if not self.live:
            self.start(plan)
        else:
            if collect and not messagebox.askokcancel(
                "Collect award-winning?",
                "Free rewards will be available. Energy consumption and purchases are offline.",
            ):
                return
            self.queue_plan(plan)

    def queue_plan(self, plan):
        self.in_farm = isinstance(plan, FarmPlan) and plan.collect
        self.after_batch.clear()
        self.auto = True
        self.manual.set(False)
        self.pause.clear()
        self.running_task = "Preparation…"
        self.submit("routine", plan)

    def update_buttons(self):
        ready = self.live and not self.busy and not self.stop.is_set()
        available = (ready or not self.live) and not self.closing
        self.action.toggle(available)
        self.review.toggle(available)
        self.farm_button.title = (
            ("Stop requested" if self.after_batch.is_set() else "Stop after batch")
            if self.in_farm
            else "Farming plan  →"
        )
        self.farm_button.toggle(
            (self.in_farm and not self.after_batch.is_set()) or available
        )
        self.farm_button.paint()
        self.pausebutton.title = (
            "Continue" if self.pause.is_set() and self.auto else "Pause"
        )
        self.pausebutton.toggle(self.auto and not self.stop.is_set())
        if self.auto:
            self.pausebutton.paint()
        self.reportbutton.toggle(bool(self.report))
        self.toolsbutton.toggle(not self.busy)
        for t in [*self.flags.values(), self.finish, self.monthly]:
            if t.enabled != available:
                t.toggle(available)
        self.startbutton.toggle(not self.live and not self.closing)
        self.stopbutton.toggle(self.live and not self.stop.is_set())
        for b in (self.once, self.repeated, self.motion):
            b.toggle(ready and self.scene == WORLD)
        self.ctrl.configure(state="normal" if ready else "disabled")
        self.savebutton.toggle(
            ready and self.frame is not None and self.scene in (WORLD, GUIDE)
        )
        self.export.toggle(bool(self.lines))

    def probe(self):
        if not self.live and not self.probing:
            self.probing = True

            def check():
                try:
                    info = usb()[2]
                    msg = f"USB   •   {info['model']}    /    Android {info['android']}"
                except Exception as e:  # noqa: BLE001 - display sanitized errors at the UI boundary
                    msg = message(e)
                self.events.put(("usb", msg))

            threading.Thread(target=check, daemon=True).start()
        self.root.after(3500, self.probe)

    def start(self, plan=None):
        if self.live or self.closing:
            return
        detail = "Manual entry and control."
        if plan:
            detail = (
                "There’ll be rewards, free rewards, energy consumption and purchases offline."
                if plan.collect
                else "The program will go through the menu without clicking on the receive. The game can automatically accrue a bonus for the entry itself."
            )
        # The editor's run button already requests this exact, bounded plan.
        if not (
            isinstance(plan, FarmPlan) and plan.collect
        ) and not messagebox.askokcancel(
            "Open HSR virtual screen?",
            "Current session HSR The game will run on a separate screen in this window, and the phone will temporarily transfer the service M7A.\n\n"
            + detail,
        ):
            return
        self.pending = queue.Queue()
        self.stop.clear()
        self.live = True
        self.manual.set(False)
        self.scene = None
        self.screen.configure(text="Connection…")
        self.hint.configure(text="You don’t have to open the game on your phone.")
        self.note("Connection to HSR")
        self.render()
        if plan:
            self.queue_plan(plan)
        threading.Thread(target=self.worker, daemon=False).start()

    def end(self):
        if not self.live or self.stop.is_set():
            return
        self.stop.set()
        self.manual.set(False)
        self.note("Stopping…")
        self.hint.configure(text="Stop control and release the virtual display.")

    def quit(self):
        self.closing = True
        if self.live:
            self.end()
        else:
            self.root.destroy()

    def confirm_dual(self):
        if messagebox.askokcancel(
            "Check two touches?",
            "The character will take a short step, the camera will turn.",
        ):
            self.submit("dual")

    def submit(self, kind, *args):
        if not self.live or self.busy or self.stop.is_set():
            return
        self.busy = True
        self.update_buttons()
        self.pending.put((kind, args))

    def coords(self, e):
        if self.frame is None:
            return
        x, y, w, h = self.rect
        if x <= e.x < x + w and y <= e.y < y + h:
            return ((e.x - x) * 1280 // w, (e.y - y) * 720 // h)

    def press(self, e):
        self.down = None
        if (
            self.manual.get()
            and not self.busy
            and self.frame is not None
            and time.monotonic() - self.last < 0.5
        ):
            pos = self.coords(e)
            if pos:
                self.down = (pos, time.monotonic(), self.scene)

    def release(self, e):
        old, self.down = self.down, None
        if not self.manual.get() or not old:
            return
        pos = self.coords(e)
        if pos and old[2] == self.scene and time.monotonic() - self.last < 0.5:
            self.submit(
                "gesture",
                old[0],
                pos,
                time.monotonic() - old[1],
                self.scene,
                time.monotonic(),
            )

    def render(self, *_):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 10 or h < 10:
            return
        self.canvas.delete("all")
        if self.frame is None:
            self.canvas.create_text(
                w / 2,
                h / 2 - 20,
                text="Downloading HSR…" if self.live else "Virtual screen",
                font=("Helvetica Neue", 24, "bold"),
                fill=TEXT,
            )
            self.canvas.create_text(
                w / 2,
                h / 2 + 17,
                text="Waiting for the game frame"
                if self.live
                else "Select “Just check” or “Gather everything””",
                font=("Helvetica Neue", 14),
                fill=MUTED,
            )
            return
        ratio = min((w - 2) / 1280, (h - 2) / 720)
        a, b = int(1280 * ratio), int(720 * ratio)
        self.rect = ((w - a) // 2, (h - b) // 2, a, b)
        self.image = ImageTk.PhotoImage(
            self.frame.resize((a, b), Image.Resampling.BILINEAR)
        )
        self.canvas.create_image(*self.rect[:2], anchor="nw", image=self.image)

    def poll(self):
        while not self.events.empty():
            kind, val = self.events.get()
            if kind == "usb":
                self.probing = False
                if not self.live:
                    self.device.configure(text=val)
            if kind == "connected":
                self.device.configure(
                    text=f"USB   •   {val['model']}    /    Android {val['android']}"
                )
                self.note("Display 1280 × 720")
            if kind in ("note", "error"):
                self.note(val)
            if kind == "stage":
                self.running_task = val
                self.note(val)
            if kind == "report":
                self.report, self.report_path = val
                if not self.closing:
                    self.show_report()
            if kind == "ready" or kind == "end":
                self.in_farm = False
                self.auto = False
                self.pause.clear()
            if kind == "ready":
                self.busy = False
            if kind == "end":
                self.latest = self.frame = self.image = self.down = self.scene = None
                self.manual.set(False)
                self.live = self.busy = False
                self.screen.configure(text="No session")
                self.stats.configure(text="1280 × 720    •    USB")
                self.hint.configure(
                    text="The session is over. If the phone’s off, check the status of the game manually."
                )
                self.note("Session complete")
                self.render()
                if self.closing:
                    self.root.destroy()
                    return
            self.update_buttons()
        entry = self.latest
        if entry and entry[0] != self.last and not self.stop.is_set():
            self.last, self.frame, self.scene, title, seq, age = entry
            self.screen.configure(text=title)
            self.stats.configure(
                text=f"1280 × 720    •    frame {seq}    •    {age} ms"
            )
            hint = "Mouse control is available in manual mode. Esc finish."
            if self.scene == LOGIN:
                hint = "Turn on mouse control and click on the game login button in the window."
            if self.scene == WORLD:
                hint = (
                    "Select the sections you want. You can repeat the open-world test."
                )
            if self.busy:
                hint = "Checking is being done Esc stop."
            if self.auto:
                hint = (
                    "On pause · press out Esc"
                    if self.pause.is_set()
                    else self.running_task
                )
            if title.startswith("Terms"):
                hint = "End the session and check the conditions on the phone yourself."
            self.hint.configure(text=hint)
            self.render()
            self.update_buttons()
        self.root.after(35, self.poll)

    def save(self):
        if self.frame is None:
            return
        masked = snapshot(self.frame)
        path = filedialog.asksaveasfilename(
            defaultextension=".png", initialfile="hsr-frame.png"
        )
        if path:
            masked.save(path)

    def logfile(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt", initialfile="hsr-session.txt"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(self.lines) + "\n")


if __name__ == "__main__":
    if "--probe-display" in sys.argv:
        with Session() as session:
            session.open(launch=False)
            print(session.info, "display", session.display, "1280x720")
        sys.exit(0)
    root = tk.Tk()
    app = App(root)
    if "--self-test" in sys.argv:
        import numpy as np

        from vision import TEMPLATES

        sample = np.zeros((720, 1280, 3), np.uint8)
        for key in ("GUIDE_CHECK", "GUIDE_CLOSE", "DAILY_EN"):
            patch, _, (x, y, r, b) = TEMPLATES[key]
            sample[y:b, x:r, :] = patch[:, :, None]
        assert describe(measure(sample)) == "Daily Training · EN"
        from screens import GLYPH, recognize

        assert GLYPH is not None
        patch = TEMPLATES["MAIL_ACTION"][0]
        text, score = recognize(np.repeat(patch[:, :, None], 3, axis=2))
        assert text.replace(" ", "") == "ClaimAll" and score > 0.85
        root.update_idletasks()
        assert app.finish.winfo_height() >= 24
        from combat import NAMES
        from planner import CATALOG
        from vision import FARM_TEMPLATES

        assert len(CATALOG) == 81 and len(NAMES) > 100 and "pause" in FARM_TEMPLATES
        quick = QuickFarm(root, app.farm_dispatch)
        root.update_idletasks()
        assert quick.run.winfo_width() > 90 and quick.place.winfo_width() > 420
        assert quick.run.winfo_height() >= quick.run.winfo_reqheight()
        quick.win.destroy()
        editor = FarmEditor(root, app.farm_dispatch)
        root.update_idletasks()
        assert editor.run.winfo_width() > 90 and editor.listbox.winfo_height() >= 55
        editor.win.destroy()
        app.tools()
        root.update_idletasks()
        assert app.export.winfo_height() >= 35
        app.tools()
        app.latest = (
            time.monotonic(),
            Image.fromarray(sample),
            GUIDE,
            "Daily Training · EN",
            1,
            5,
        )
        root.after(1000, app.quit)
    elif "--farm" in sys.argv:
        root.after(250, app.farm_action)
    root.mainloop()
