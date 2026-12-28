"""Bounded USB routine. No coordinate scripts, general-purpose confirm or spending actions."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from bridge import m7
from routes import GUIDE_TABS, LINKS, next_link
from screens import (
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
    "mail": "Почта",
    "assign": "Поручения",
    "support": "Поддержка",
    "calendar": "Календарь входа",
    "daily": "Тренировка",
    "pass": "Боевой пропуск",
    "energy": "Энергия",
}
DEFAULT = tuple(TASKS)
EMPTY = "Нет доступных наград"
READY = "Можно забрать"
UNKNOWN_RESULT = "Не удалось проверить"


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
        self.active = "Вход"
        self.results = {"Вход": "Не проверено", "Подписка": "Не проверено"}
        self.results.update(
            (v, "Не проверено") for k, v in TASKS.items() if k in plan.tasks
        )
        self.receipts = []
        self.problem = ""
        self.pending = ""
        self.last_seq = -1
        self.paused_seconds = 0
        self.count = 0

    def summary(self):
        title = "Сбор наград" if self.plan.collect else "Только проверка"
        rows = [f"HSR Worker 0.6.5   ·   {self.started:%d.%m.%Y %H:%M}   ·   {title}"]
        rows.extend(f"{k}  —  {v}" for k, v in self.results.items())
        if self.receipts:
            rows += [
                "",
                "Распознанные предметы из окон выдачи · список может быть неполным",
                *self.receipts,
            ]
        if self.pending:
            rows += ["", "Результат не подтверждён · " + self.pending]
        if self.problem:
            rows += ["", "Остановка · " + self.problem]
            if self.active == TASKS["pass"]:
                rows += ["Награду с выбором предмета проверьте вручную."]
            rows += [
                "Для продолжения вернитесь в мир в ручном режиме и выберите оставшиеся разделы."
            ]
        return "\n".join(rows)

    def set(self, text, key=None):
        key = key or self.active
        self.results[key] = text
        self.note(key + " · " + text)

    def check(self):
        if self.stop.is_set():
            raise Halt("Остановлено пользователем")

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
        self.note("Пауза · управление остановлено")
        while self.pause.is_set():
            self.frame()
            self.stop.wait(0.14)
        self.paused_seconds += time.monotonic() - t
        self.note("Продолжаю · проверяю экран")
        return True

    def wait(self, *expected, timeout=9, when=None):
        end = self.clock() + timeout
        prev = None
        last = "нет свежего кадра"
        while self.clock() < end:
            if self.hold():
                prev = None
            a = self.frame()
            if a is not None:
                last = a.page
                if last == TERMS:
                    raise Halt("Условия игры нужно проверить на телефоне")
                if last == SERVER and prev == SERVER:
                    raise Halt("Сервер Europe не подтверждён")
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
            raise Halt("Не подтверждено состояние кнопок · " + last)
        raise Halt("Ожидалось «" + " / ".join(expected) + "». На экране · " + last)

    def tap(self, a, target, label, *, reward=False, before_input=None, hold_ms=0):
        if reward and not self.plan.collect:
            raise Halt("В режиме проверки сбор отключён")
        if self.count >= self.tap_limit:
            raise Halt("Достигнут предел действий")
        self.check()
        pt = target(a)
        if not pt:
            raise Halt("Кнопка не подтверждена · " + label)
        # Re-evaluate the exact target on a separate fresh frame, including after a pause.
        while True:
            self.hold()
            b = self.wait(a.page, timeout=4)
            t = time.monotonic()
            xy = target(b)
            if self.pause.is_set():
                continue
            if not xy or max(abs(x - y) for x, y in zip(pt, xy)) > 5:
                raise TargetChanged("Кнопка изменилась · " + label)
            if (time.monotonic() - t) * 1000 + self.s.age > 750:
                raise TargetChanged("Кадр устарел · " + label)
            break
        self.check()
        if reward:
            self.pending = self.active + " · " + label
        self.note(label)
        self.check()
        if self.pause.is_set():
            self.pending = ""
            raise Halt("Пауза перед нажатием · действие отменено")
        if before_input is not None:
            before_input()
            self.check()
            if self.pause.is_set() or (time.monotonic() - t) * 1000 + self.s.age > 750:
                raise Halt("Кадр устарел перед стартом. Проверьте резерв")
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
        self.note("Ожидаю вход на Europe")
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
                self.set("Показано окно", "Подписка")
                if not self.plan.collect or not self.plan.monthly:
                    raise Halt("Пропуск закрывает игру. Автосбор подписки выключен")
                self.tap(
                    a,
                    lambda v: (895, 570) if v.page == SUPPLY else None,
                    "Получаю награду подписки",
                    reward=True,
                )
                supplied = True
                b = self.wait(JADE, RECEIPT, WORLD, timeout=14)
                if b.page == WORLD:
                    raise Halt("Не было подтверждения выдачи подписки")
                self.set("Получено", "Подписка")
                self.pending = ""
                if b.page == RECEIPT:
                    self.close_receipt(b, "Подписка")
                else:
                    self.tap(
                        b,
                        lambda v: (895, 570) if v.page == JADE else None,
                        "Закрываю награду подписки",
                    )
            elif a.page == WORLD:
                if not supplied:
                    self.results["Подписка"] = "Окно не появилось"
                self.set("В игре")
                return
            elif a.page == TAP and not started:
                raise Halt(
                    "Не удалось проверить сервер. Войдите вручную до открытого мира"
                )
            else:
                # The start screen can persist during the connection animation.
                self.wait(
                    *[p for p in (START, TAP, WORLD, SUPPLY, JADE) if p != a.page],
                    timeout=85,
                )
        raise Halt("Вход не подтверждён")

    def navigate(self, *goals, optional_pass=False):
        a = self.wait(*LINKS)
        visited = set()
        while a.page not in goals:
            if a.page in visited or len(visited) >= 7:
                raise Halt("Переход зациклился · " + a.page)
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
                "Назад · " + a.page
                if link.key == "CLOSE"
                else "Открываю · " + link.destination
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
                    "Открываю · " + page,
                )
            except TargetChanged:
                if attempt:
                    raise
                continue
            return self.wait(page)
        raise Halt("Не удалось открыть вкладку · " + page)

    def close_receipt(self, a, key=None):
        items = receipt_text(a.rgb)
        if items:
            self.receipts.append((key or self.active) + " · " + items)
        self.tap(a, lambda v: v.point("BLANK", 0.80), "Закрываю подтверждение")

    def claim(self, a, button, page):
        self.tap(a, button, "Получить · " + self.active, reward=True)
        b = self.wait(
            *((RECEIPT, SUPPORT_REWARD) if page == PROFILE else (RECEIPT,)), timeout=12
        )
        self.pending = ""
        self.set("Выдача подтверждена")
        if b.page == SUPPORT_REWARD:
            amount = read_text(b.rgb, (926, 541, 1016, 588)).replace(",", "")
            if amount.isdecimal():
                self.receipts.append(f"Поддержка · {amount} кредитов")
            self.tap(
                b, lambda v: v.point("SUP_NEXT", 0.90), "Закрываю награду поддержки"
            )
            return self.wait(PROFILE)
        self.close_receipt(b)
        return self.wait(page)

    def simple(self, page, button):
        self.navigate(page)
        a = self.wait(page, when=lambda v: button(v) is not None, timeout=5)
        if not button(a):
            self.set("В работе · пока нечего забрать" if page == ASSIGN else EMPTY)
        elif not self.plan.collect:
            self.set(READY)
        else:
            b = self.claim(a, button, page)
            if button(b) is not False:
                b = self.wait(page, when=lambda v: button(v) is False)
            self.set(
                "Получено · поручения продолжаются" if page == ASSIGN else "Получено"
            )

    def mail(self):
        self.simple(MAIL, View.mail)

    def assign(self):
        self.simple(ASSIGN, View.assignments)

    def support(self):
        a = self.navigate(PROFILE)
        if not a.gift():
            self.set("Значок подарка не найден")
        elif not self.plan.collect:
            self.set(READY)
        else:
            b = self.claim(a, View.gift, PROFILE)
            self.set(
                "Получено"
                if not b.gift()
                else "Выдача подтверждена · проверьте остаток"
            )

    def calendar(self):
        a = self.navigate(EVENTS, CALENDAR)
        if a.page == EVENTS:
            if a.hit("OD_BANNER", 0.88):
                self.tap(
                    a, lambda v: v.point("OD_BANNER", 0.88), "Открываю Gift of Odyssey"
                )
                a = self.wait(CALENDAR)
            elif a.hit("GIFTS", 0.84):
                a = self.navigate(CALENDAR)
            else:
                self.set("Не проверено · нет знакомого баннера")
                return
        done = a.days()
        if len(done) == 7:
            self.set("Уже получено · 7/7")
        elif not a.calendar_claim():
            self.set(f"Отмечено {len(done)}/7 · кнопка не подтверждена")
        elif not self.plan.collect:
            self.set(READY)
        else:
            b = self.claim(a, View.calendar_claim, CALENDAR)
            self.set(
                f"Получено · отмечено {len(b.days())}/7"
                if len(b.days()) > len(done)
                else "Выдача подтверждена · счётчик обновляется"
            )

    def daily(self):
        self.guide_tab(self.guide(), DAILY)
        a = self.wait(DAILY, when=lambda v: v.stages is not None)
        before = a.activity
        if not self.plan.collect:
            text = (
                READY
                if a.card() or a.milestone()
                else ("Открытые этапы уже получены" if "CHECKED" in a.stages else EMPTY)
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
                "Забираю очки тренировки",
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
            "Получены этапы " + ", ".join(claimed)
            if claimed
            else ("Уже получено" if "CHECKED" in a.stages else EMPTY)
        )
        self.set(f"{progress}/500 · {text}")
        return a

    def energy(self):
        self.guide_tab(self.guide(), INDEX)
        a = self.wait(INDEX, when=lambda v: v.hit("ENERGY", 0.78))
        value = power(a.rgb, a.s["ENERGY"][1][0]) if a.hit("ENERGY", 0.78) else None
        self.set(f"{value}/300" if value is not None else "Число не подтверждено")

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
                self.tap(b, View.pass_claim, "Забираю · " + title, reward=True)
            except TargetChanged:
                continue
            self.stop.wait(1.3)
            result = self.wait(RECEIPT, page, timeout=12)
            if result.page == RECEIPT:
                self.pending = ""
                self.close_receipt(result)
                back = self.wait(page)
                if back.pass_claim() is False:
                    return back, "Получено"
                return back, "Выдача подтверждена · проверьте остаток вручную"
            if result.pass_claim() is False:
                self.pending = ""
                return result, "Кнопка исчезла · выдача не подтверждена"
            raise Halt("Не подтверждён результат в пропуске")
        return self.wait(page), "Пропущено · кнопка не подтверждена"

    def battle_pass(self):
        if self.navigate(PASS, XP, optional_pass=True) is None:
            self.set("Не найден значок пропуска")
            return
        parts = []
        for page, title in [(XP, "Опыт"), (PASS, "Уровни")]:
            self.navigate(page)
            self.stop.wait(0.55)
            _, state = self.pass_section(page, title)
            parts.append(title + " · " + state.lower())
            self.set(" / ".join(parts))

    def run(self):
        try:
            self.login()
            # Keep pass last when training can grant experience.
            order = ["mail", "assign", "support", "calendar", "daily", "energy", "pass"]
            if "daily" not in self.plan.tasks:
                order[-2:] = ["pass", "energy"]
            for k in order:
                title = TASKS[k]
                if k not in self.plan.tasks:
                    continue
                self.active = title
                self.note("Проверяю · " + title)
                getattr(self, "battle_pass" if k == "pass" else k)()
            self.home()
            self.note("Готово · вернулись в мир")
            return True
        except Halt as e:
            self.problem = str(e)
            self.note("Остановка · " + self.problem)
            return False
        except Exception:
            self.problem = "Сеанс прерван · " + self.active
            raise
