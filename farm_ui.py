"""Tk controls for the local queue. A saved plan is never a spending authorization."""

import sqlite3
import tkinter as tk
from dataclasses import replace
from datetime import datetime
from tkinter import messagebox, ttk

from combat import NAMES
from ledger import Ledger, exclusive, game_day
from planner import (
    CATALOG,
    CATEGORIES,
    QUEUE_MODES,
    QUICK_CONFIG,
    ROMAN,
    Settings,
    Target,
    Usage,
    schedule,
)
from routine import Halt

BG = "#101621"
CARD = "#1b2535"
TEXT = "#eef3fc"
GREEN = "#79e6c6"
MUTED = "#b4c3d8"
BLUE = "#98baff"


def label(parent, text, color=TEXT, size=13, bold=False):
    return tk.Label(
        parent,
        bg=BG,
        fg=color,
        text=text,
        font=("Helvetica Neue", size, "bold" if bold else "normal"),
        anchor="w",
        pady=0,
    )


KINDS = {
    "cave": "Реликвии · Пещера коррозии",
    "gold": "Кредиты и опыт · Золотой Чашелист",
    "red": "Материалы следов · Багровый Чашелист",
    "shade": "Возвышение · Застойная тень",
}


class QuickFarm:
    """One destination. Neither changing a field nor opening the window starts a run."""

    def __init__(self, parent, dispatch):
        self.parent, self.dispatch = parent, dispatch
        self.win = w = tk.Toplevel(parent, bg=BG)
        w.title("HSR Worker   /   Фарм")
        w.transient(parent)
        w.grab_set()
        w.minsize(630, 494)
        w.geometry("660x504")
        w.bind("<Escape>", lambda _: w.destroy())
        main = tk.Frame(w, bg=BG)
        main.pack(fill="both", expand=True, padx=24, pady=18)
        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        label(head, "Фарм", TEXT, 23, True).pack(side="left")
        ttk.Button(head, text="Очередь и лимиты →", command=self.advanced).pack(
            side="right"
        )
        self.blocked = True
        self.last = None
        self.error = ""
        try:
            with Ledger() as book:
                self.last = book.last_balance()
                self.blocked = bool(book.pending())
        except (OSError, sqlite3.Error):
            self.error = "Журнал расходов недоступен. Запуск заблокирован."
        try:
            cfg = (
                Settings.load(QUICK_CONFIG)
                if QUICK_CONFIG.exists()
                else Settings.load()
            )
        except (ValueError, OSError):
            cfg = Settings()
            self.error = (
                self.error or "Не удалось загрузить план. Выберите цель заново."
            )
        selected = next((t for t in cfg.targets if t.enabled), None)
        kind = selected.dungeon.kind if selected else "cave"
        row = tk.Frame(main, bg=BG)
        row.pack(fill="x", pady=(14, 9))

        def field(parent, title, values, width):
            box = tk.Frame(parent, bg=BG)
            label(box, title, MUTED, 13).pack(fill="x", pady=(0, 4))
            combo = ttk.Combobox(box, values=values, state="readonly", width=width)
            combo.pack(fill="x")
            return box, combo

        box, self.team = field(row, "Отряд", [f"{i:02d}" for i in range(1, 13)], 7)
        box.pack(side="right", padx=(14, 0))
        self.team.current((selected.team if selected else 1) - 1)
        box, self.category = field(row, "Что фармить", list(KINDS.values()), 30)
        box.pack(side="left", fill="x", expand=True)
        self.category.current(list(KINDS).index(kind))
        box, self.place = field(main, "Подземелье и локация", [], 52)
        box.pack(fill="x")
        self.category.bind("<<ComboboxSelected>>", lambda _: self.populate())
        self.place.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.team.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        bar = tk.Frame(main, bg=BG)
        bar.pack(fill="x", pady=(18, 12))
        self.mode = "runs" if cfg.mode == "runs" else "all"
        self.tabs = {}
        for key, text in [("all", "Вся энергия"), ("runs", "По количеству")]:
            button = tk.Label(
                bar,
                text=text,
                font=("Helvetica Neue", 14, "bold"),
                padx=18,
                pady=8,
                cursor="hand2",
                takefocus=True,
            )
            button.pack(side="left", padx=(0, 3))
            for event in ("<Button-1>", "<space>", "<Return>"):
                button.bind(event, lambda _, k=key: self.choose(k))
            self.tabs[key] = button
        self.qty = ttk.Combobox(bar, state="readonly", width=5)
        self.qty.set(str(selected.count if self.mode == "runs" and selected else 1))
        self.qty.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.units = label(bar, "прохождений", MUTED, 13)
        card = tk.Frame(main, bg=CARD)
        card.pack(fill="x")

        def line(color, size, bold=False):
            item = label(card, "", color, size, bold)
            item.configure(bg=CARD)
            item.pack(fill="x", padx=14, pady=2)
            return item

        self.info = line(MUTED, 13)
        self.estimate = line(TEXT, 16, True)
        self.cost = line(BLUE, 13)
        self.note = label(main, "", MUTED, 12)
        self.note.configure(wraplength=572, justify="left", height=2)
        self.note.pack(fill="x", pady=(6, 0))
        footer = tk.Frame(main, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(6, 0))
        self.run = tk.Label(
            footer,
            text="Начать фарм",
            pady=9,
            padx=22,
            font=("Helvetica Neue", 14, "bold"),
            takefocus=True,
        )
        self.run.pack(side="right")
        self.run.bind(
            "<ButtonRelease-1>",
            lambda e: (
                self.start(True)
                if 0 <= e.x < self.run.winfo_width()
                and 0 <= e.y < self.run.winfo_height()
                else None
            ),
        )
        for event in ("<space>", "<Return>"):
            self.run.bind(event, lambda _: self.start(True))
        ttk.Button(
            footer, text="Проверить без трат", command=lambda: self.start(False)
        ).pack(side="left")
        ttk.Button(footer, text="Сохранить", command=self.save_only).pack(
            side="left", padx=6
        )
        self.populate(selected)
        self.choose(self.mode)

    def advanced(self):
        self.win.destroy()
        FarmEditor(self.parent, self.dispatch)

    def populate(self, selected=None):
        kind = list(KINDS)[self.category.current()]
        self.choices = [d for d in CATALOG.values() if d.kind == kind]
        self.place.configure(values=[d.label for d in self.choices])
        self.place.set("")
        if selected:
            self.place.current(self.choices.index(selected.dungeon))
        self.refresh()

    def choose(self, mode):
        self.mode = mode
        for key, btn in self.tabs.items():
            btn.configure(
                bg=GREEN if key == mode else CARD, fg=BG if key == mode else TEXT
            )
        self.qty.pack_forget()
        self.units.pack_forget()
        if mode == "runs":
            self.qty.pack(side="left", padx=(12, 5))
            self.units.pack(side="left")
        self.refresh()

    def config(self):
        i = self.place.current()
        if i < 0:
            raise ValueError("Выберите подземелье в списке.")
        return Settings.single(
            self.choices[i].id,
            int(self.team.get()),
            None if self.mode == "all" else int(self.qty.get()),
        )

    def refresh(self):
        price = self.choices[0].price
        limit = 300 // price
        self.qty.configure(values=list(range(1, limit + 1)))
        if self.qty.current() < 0:
            self.qty.current(0)
        valid = self.place.current() >= 0
        self.ready = valid and not self.blocked
        self.run.configure(
            bg=GREEN if self.ready else CARD,
            fg=BG if self.ready else MUTED,
            cursor="hand2" if self.ready else "arrow",
        )
        msg = "Обычная энергия без пополнения. Лимиты очереди не действуют.\nНовый сеанс перезапустит игру без дополнительного запроса."
        if self.blocked:
            msg = "Есть незавершённый бой. Откройте «Очередь и лимиты» → «Проверить резерв»."
        if valid and not self.blocked:
            self.error = ""
        self.note.configure(text=self.error or msg)
        self.info.configure(text="Баланс будет проверен перед боем")
        self.cost.configure(
            text=f"{price} энергии за прохождение  ·  Максимальная сложность"
        )
        if not valid:
            self.estimate.configure(text="Выберите подземелье и локацию")
            return
        cfg = self.config()
        d = cfg.targets[0].dungeon
        self.cost.configure(
            text=f"{price} энергии за прохождение  ·  Максимальная сложность {ROMAN[d.max_tier]}"
        )
        if self.last:
            power, ts = self.last
            batches = schedule(cfg, Usage(), power, 0)
            n = sum(b.count for b in batches)
            self.info.configure(
                text=f"Последний замер {datetime.fromtimestamp(ts):%d.%m в %H:%M}   ·   {power}/300 энергии"
            )
            line = (
                f"{n} × {price} = {n * price} энергии   ·   Останется {power - n * price}"
                if n
                else f"Для одного прохождения нужно {price} энергии"
            )
        else:
            line = (
                "Все полные прохождения по балансу в игре"
                if cfg.mode == "all"
                else f"До {cfg.targets[0].count} × {price} = {cfg.session} энергии"
            )
        self.estimate.configure(text=line)

    def save(self):
        try:
            cfg = self.config()
            cfg.save()
            return cfg
        except (ValueError, OSError) as exc:
            self.note.configure(text=str(exc))

    def save_only(self):
        if self.save():
            self.note.configure(
                text="Сохранено. Фарм начнётся только после нажатия «Начать фарм»."
            )

    def start(self, collect):
        if collect and not self.ready:
            return
        cfg = self.save()
        if cfg is not None:
            self.win.destroy()
            self.dispatch(cfg, collect)


class FarmEditor:
    def __init__(self, parent, dispatch):
        self.dispatch = dispatch
        self.parent = parent
        self.win = w = tk.Toplevel(parent, bg=BG)
        w.title("HSR Worker   /   План фарма")
        w.transient(parent)
        w.geometry(
            f"{min(945, w.winfo_screenwidth() - 40)}x{min(700, w.winfo_screenheight() - 68)}"
        )
        w.minsize(818, 602)
        w.grab_set()
        error = ""
        try:
            cfg = Settings.load()
            if cfg.quick:
                raise ValueError(
                    "Вместо очереди загружен быстрый план. Проверьте farm.json."
                )
        except (ValueError, OSError) as exc:
            cfg = Settings()
            error = str(exc)
        self.targets = list(cfg.targets)
        self.usage = Usage()
        self.blocked = True

        main = tk.Frame(w, bg=BG)
        main.pack(fill="both", expand=True, padx=22, pady=14)
        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        ttk.Button(head, text="← Быстрый фарм", command=self.quick).pack(side="left")
        label(head, "Очередь и лимиты", GREEN, 20, True).pack(side="left", padx=12)
        self.history = label(head, "", MUTED)
        self.history.pack(side="right")
        limits = tk.Frame(main, bg=BG)
        limits.pack(fill="x", pady=(9, 6))

        def field(parent, title, initial, width, values=None, expand=False):
            box = tk.Frame(parent, bg=BG)
            box.pack(
                side="left", padx=(0, 8), expand=expand, fill="x" if expand else "none"
            )
            label(box, title, MUTED, 12).pack(fill="x")
            val = tk.StringVar(w, value=initial)
            if values is not None:
                widget = ttk.Combobox(
                    box, width=width, textvariable=val, values=values, state="readonly"
                )
            else:
                widget = ttk.Entry(box, width=width, textvariable=val)
            widget.pack(fill="x", pady=(3, 0))
            return val, widget

        self.mode, _ = field(
            limits, "Режим", QUEUE_MODES[cfg.mode], 13, list(QUEUE_MODES.values())
        )
        self.session, _ = field(limits, "За сеанс · 0–300", cfg.session, 12)
        self.day, _ = field(limits, "За день · 0–540", cfg.day, 12)
        self.keep, _ = field(limits, "Оставить · 0–300", cfg.keep, 12)
        self.detail = label(limits, "", BLUE, 12, True)
        self.detail.pack(side="right", pady=(14, 0))
        row = tk.Frame(main, bg=BG)
        row.pack(fill="x", pady=(6, 4))
        self.kind, category = field(
            row, "Категория", CATEGORIES["gold"], 20, list(CATEGORIES.values())
        )
        self.dungeon, self.chooser = field(
            row, "Цель и локация в игре", "", 43, [], True
        )
        category.bind("<<ComboboxSelected>>", lambda _: self.populate())
        self.populate()
        row = tk.Frame(main, bg=BG)
        row.pack(fill="x", pady=(3, 6))
        self.quantity, _ = field(row, "Попыток за день", 1, 9)
        self.team, _ = field(row, "Отряд", "02", 5, [f"{n:02d}" for n in range(1, 13)])
        self.support, _ = field(
            row,
            "Поддержка · свободный слот",
            "Без поддержки",
            18,
            ["Без поддержки", *NAMES],
            True,
        )
        ttk.Button(row, text="Добавить", command=self.add).pack(
            side="left", pady=(15, 0)
        )
        ttk.Button(row, text="Изменить", command=self.modify).pack(
            side="left", pady=(15, 0)
        )
        label(
            main, "Очередь по приоритету  ·  Максимальная сложность", TEXT, 14, True
        ).pack(fill="x", pady=(7, 4))
        body = tk.Frame(main, bg=CARD)
        body.pack(fill="both", expand=True)
        self.listbox = lb = tk.Listbox(
            body,
            height=4,
            width=1,
            bg=CARD,
            fg=TEXT,
            selectbackground="#294f62",
            selectforeground="white",
            font=("Helvetica Neue", 13),
            highlightthickness=0,
            bd=0,
            exportselection=False,
            activestyle="none",
        )
        sy = ttk.Scrollbar(body, orient="vertical", command=lb.yview)
        sy.pack(side="right", fill="y")
        sx = ttk.Scrollbar(body, orient="horizontal", command=lb.xview)
        sx.pack(side="bottom", fill="x")
        lb.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        lb.pack(fill="both", expand=True, padx=7, pady=7)
        lb.bind("<<ListboxSelect>>", self.select)
        strip = tk.Frame(main, bg=BG)
        strip.pack(fill="x", pady=5)
        for text, action in [
            ("↑", lambda: self.move(-1)),
            ("↓", lambda: self.move(1)),
            ("Вкл / выкл", self.toggle),
            ("Удалить", self.remove),
            ("Проверить резерв", self.reconcile),
            ("Отвязать профиль", self.unbind),
        ]:
            ttk.Button(
                strip, text=text, command=action, width=3 if len(text) == 1 else None
            ).pack(side="left", padx=(0, 4))
        self.hint = label(main, "", MUTED, 12)
        self.hint.configure(height=2, wraplength=790, justify="left")
        self.hint.pack(fill="x", pady=(1, 3))
        label(
            main,
            "Запуск фарма без запроса. Включены сбор и тренировка. При новом сеансе игра перезапустится.",
            MUTED,
            12,
        ).pack(fill="x")
        footer = tk.Frame(main, bg=BG)
        footer.pack(fill="x", pady=(8, 0))
        ttk.Button(footer, text="Сохранить", command=lambda: self.save(False)).pack(
            side="left"
        )
        ttk.Button(
            footer, text="Проверить без трат", command=lambda: self.start(False)
        ).pack(side="left", padx=5)
        self.one = ttk.Button(
            footer, text="Только выбранную", command=lambda: self.start(True, True)
        )
        self.one.pack(side="right")
        self.run = ttk.Button(
            footer, text="Собрать и выполнить план", command=lambda: self.start(True)
        )
        self.run.pack(side="right", padx=(0, 5))
        for val in (self.mode, self.session, self.day, self.keep):
            val.trace_add("write", lambda *_: self.refresh())
        self.reload()
        self.redraw(0)
        w.bind("<Escape>", lambda _: w.destroy())
        if error:
            messagebox.showwarning("План не загружен", error, parent=w)

    def quick(self):
        self.win.destroy()
        QuickFarm(self.parent, self.dispatch)

    def populate(self):
        self.choices = [
            d for d in CATALOG.values() if CATEGORIES[d.kind] == self.kind.get()
        ]
        self.chooser.configure(values=[d.label for d in self.choices])
        self.chooser.current(0)

    def reload(self):
        try:
            with Ledger() as book:
                self.blocked = bool(book.pending())
                bound = book.bound()
                self.usage = book.usage(bound, game_day()) if bound else Usage()
                self.history.configure(
                    text="Есть незавершённая серия"
                    if self.blocked
                    else f"Сегодня учтено {self.usage.spent} энергии"
                    if bound
                    else "Профиль привяжется при первом старте"
                )
        except (OSError, sqlite3.Error):
            self.blocked = True
            self.history.configure(text="Журнал недоступен. Старт заблокирован")
        self.refresh()

    def config(self):
        try:
            return Settings(
                tuple(self.targets),
                int(self.session.get()),
                int(self.day.get()),
                int(self.keep.get()),
                next(k for k, v in QUEUE_MODES.items() if v == self.mode.get()),
            )
        except ValueError as exc:
            raise ValueError(
                "Проверьте значения лимитов. За сеанс и остаток до 300, за день до 540."
            ) from exc

    def refresh(self):
        try:
            cfg = self.config()
            batches = schedule(cfg, self.usage, 300, 0)
            total = sum(b.cost for b in batches)
            self.detail.configure(text=f"До {total} энергии")
            text = "Оценка при полном балансе. Только обычная энергия. Быстрое пополнение будет отключено. Для правки строки нажмите «Изменить»."
            if not total:
                text = "Для боя добавьте цель и задайте оба лимита выше нуля. Проверьте стоимость, дневную квоту и остаток."
            if not self.targets:
                text = "Выберите категорию, цель, отряд и число попыток. Нажмите «Добавить». Лимит 0 запрещает расход."
            if self.blocked:
                text = "Запуск заблокирован. Проверьте журнал и завершение предыдущей серии в игре."
            self.hint.configure(text=text)
        except ValueError as e:
            self.hint.configure(text=str(e))
            total = 0
            self.detail.configure(text="Проверьте лимиты")
        self.run.configure(state="normal" if total and not self.blocked else "disabled")
        selected = self.index()
        self.one.configure(
            state="normal"
            if total
            and not self.blocked
            and selected is not None
            and self.targets[selected].enabled
            else "disabled"
        )

    def candidate(self):
        d = self.choices[self.chooser.current()]
        name = self.support.get()
        try:
            return Target(
                d.id,
                int(self.quantity.get()),
                d.max_tier,
                int(self.team.get()),
                True,
                "" if name == "Без поддержки" else name,
            )
        except ValueError as e:
            raise ValueError(
                f"Число попыток должно быть от 1 до {540 // d.price}"
            ) from e

    def index(self):
        sel = self.listbox.curselection()
        return sel[0] if sel else None

    def select(self, *_):
        i = self.index()
        if i is None:
            return
        t = self.targets[i]
        self.kind.set(CATEGORIES[t.dungeon.kind])
        self.populate()
        self.dungeon.set(t.dungeon.label)
        self.team.set(f"{t.team:02d}")
        self.quantity.set(str(t.count))
        self.support.set(t.support or "Без поддержки")
        self.refresh()

    def redraw(self, i):
        self.listbox.delete(0, "end")
        for j, t in enumerate(self.targets, 1):
            remaining = max(0, t.count - self.usage.used(t))
            self.listbox.insert(
                "end",
                f" {j:02d}    "
                + ("●  " if t.enabled else "○  ")
                + t.label
                + f"    ·    осталось {remaining}/{t.count} × {t.dungeon.price}",
            )
            if not t.enabled:
                self.listbox.itemconfig(j - 1, fg=MUTED)
        if self.targets:
            i = min(max(i, 0), len(self.targets) - 1)
            self.listbox.selection_set(i)
            self.listbox.see(i)
            self.select()
        self.refresh()

    def edit(self, idx=None):
        try:
            t = self.candidate()
            new = self.targets.copy()
            if idx is None:
                new.append(t)
                idx = len(new) - 1
            else:
                new[idx] = replace(t, enabled=new[idx].enabled)
            Settings(tuple(new))
            self.targets = new
            self.redraw(idx)
        except ValueError as e:
            messagebox.showwarning("Цель", str(e), parent=self.win)

    def add(self):
        self.edit()

    def modify(self):
        if self.index() is not None:
            self.edit(self.index())

    def remove(self):
        if (i := self.index()) is not None:
            self.targets.pop(i)
            self.redraw(i)

    def toggle(self):
        if (i := self.index()) is not None:
            self.targets[i] = replace(
                self.targets[i], enabled=not self.targets[i].enabled
            )
            self.redraw(i)

    def move(self, step):
        if (i := self.index()) is not None and 0 <= i + step < len(self.targets):
            self.targets.insert(i + step, self.targets.pop(i))
            self.redraw(i + step)

    def reconcile(self):
        try:
            with exclusive(), Ledger() as book:
                rows = book.pending()
                if not rows:
                    messagebox.showinfo(
                        "Журнал", "Незавершённых серий нет", parent=self.win
                    )
                for key, day, ident, n, cost, before in rows:
                    msg = f"{day} · {CATALOG[ident].label}\nПопыток {n} · до старта {before} · зарезервировано {cost}.\n\nУбедитесь в игре, что бой завершён. Закрыть запись с сохранением всей суммы в расходе дня?"
                    if messagebox.askyesno(
                        "Ручная проверка", msg, parent=self.win, default="no"
                    ):
                        book.acknowledge(key)
            self.reload()
        except (OSError, sqlite3.Error, Halt) as e:
            messagebox.showerror("Журнал", str(e), parent=self.win)

    def unbind(self):
        if not messagebox.askyesno(
            "Смена профиля",
            "При следующем старте будет привязан проверенный аккаунт. История и дневные лимиты сохранятся. Продолжить?",
            parent=self.win,
            default="no",
        ):
            return
        try:
            with exclusive(), Ledger() as book:
                book.unbind()
            self.reload()
            self.redraw(0)
        except (OSError, sqlite3.Error, Halt) as e:
            messagebox.showerror("Профиль", str(e), parent=self.win)

    def save(self, silent=True):
        try:
            i = self.index()
            if i is not None and self.candidate() != replace(
                self.targets[i], enabled=True
            ):
                raise ValueError(
                    "В полях есть изменения, которых нет в очереди. Нажмите «Изменить» для выбранной строки или «Добавить» для новой цели."
                )
            cfg = self.config()
            cfg.save()
            if not silent:
                self.hint.configure(
                    text="План сохранён. Чтобы начать фарм, нажмите «Собрать и выполнить план» или «Только выбранную»."
                )
            return cfg
        except (ValueError, OSError) as e:
            messagebox.showerror("План", str(e), parent=self.win)

    def start(self, collect, one=False):
        cfg = self.save()
        if cfg is None:
            return
        if one:
            i = self.index()
            if i is None or not self.targets[i].enabled:
                return
            cfg = replace(cfg, targets=(self.targets[i],))
        if not any(t.enabled for t in cfg.targets):
            messagebox.showwarning(
                "Очередь", "Добавьте хотя бы одну активную цель.", parent=self.win
            )
            return
        if collect and (self.blocked or not schedule(cfg, self.usage, 300, 0)):
            messagebox.showwarning(
                "Лимит", "Для этой очереди сейчас нет доступных серий.", parent=self.win
            )
            return
        self.win.destroy()
        self.dispatch(cfg, collect)
