"""One confirmed start per batch. No purchases, no repeat buttons and no retries."""

from pathlib import Path

import cv2
import numpy as np

from dungeons import BORROW, DEFEAT, FIGHT, PREP, TEAM, VICTORY, Navigation, clean
from farm_rules import _portrait_rows
from ledger import game_day
from ornaments import OE, OrnamentRun
from planner import ROMAN
from routine import Halt, TargetChanged
from screens import INDEX, WORLD, read_text
from vision import UNKNOWN

PORTRAITS = Path(__file__).parent / "vendor/m7a/assets/images/share/character"
NAMES = tuple(sorted(p.stem for p in PORTRAITS.glob("*.png")))


def difficulty_point(v, t):
    if v.page != PREP or not v.matches(t.dungeon) or not v.difficulty:
        return None
    # The highlighted disc may move vertically. Locate its centre before counting steps.
    mask = (v.rgb[66:516, 84:134].min(axis=2) > 192).astype("uint8")
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    discs = [
        (x, y, w, h)
        for x, y, w, h in map(cv2.boundingRect, contours)
        if 45 <= w <= 51 and 46 <= h <= 61
    ]
    if len(discs) != 1:
        return None
    _x, y, _w, h = discs[0]
    cy = 66 + y + h // 2
    delta = t.difficulty - v.difficulty
    if not delta:
        return None
    target_y = cy + 90 * delta
    if 85 <= target_y <= 460:
        return (109, target_y)
    if 88 <= cy + 90 * np.sign(delta) <= 458:
        return (109, cy + (90 if delta > 0 else -90))


def support_point(v, name):
    if name not in NAMES or v.page != BORROW:
        return None
    pic = cv2.imread(str(PORTRAITS / (name + ".png")))
    rows = _portrait_rows(v.rgb[126:630, 36:132, ::-1].copy(), pic)
    pts = [y + 126 for y in rows if 173 <= y + 126 <= 582]
    if pts:
        return (82, min(pts))


def support_ready(v, name):
    if v.page != BORROW:
        return False
    label = read_text(v.rgb, (647, 634, 938, 690), 0.83)
    if clean(label) not in ("supportdetails", "supportcharacterdetails"):
        return False
    return any(
        clean(read_text(v.rgb, (x, y, x + 170, y + 27), 0.87)) == clean(name)
        for x, y in [(560, 405), (741, 472), (922, 417), (1102, 471)]
    )


def obstruction(v):
    if v.page != UNKNOWN:
        return None
    for box in (
        (415, 137, 862, 193),
        (359, 277, 919, 326),
        (349, 310, 927, 357),
        (368, 333, 917, 380),
        (441, 94, 834, 164),
    ):
        msg = clean(read_text(v.rgb, box, 0.8))
        if "defeat" in msg or "challengefailed" in msg or "battlefailed" in msg:
            return DEFEAT
        if "relic" in msg and ("full" in msg or "limit" in msg):
            return "Инвентарь реликвий заполнен"
        if "network" in msg or "disconnected" in msg:
            return "Прервалась связь с игрой"
        if "refill" in msg or "insufficient" in msg or "replenish" in msg:
            return "Пополнение запрещено"
        if "partially" in msg or "incomplete" in msg:
            return "Серия завершена частично"
    return None


class Combat(OrnamentRun, Navigation):
    # The preparation chain is invalidated even if a paused screen looks identical.
    def configure(self, a, batch):
        t = batch.target
        if t.difficulty != t.dungeon.max_tier:
            raise Halt("Выбрана сложность ниже максимальной")
        for _ in range(6):
            if a.difficulty == t.difficulty:
                break
            old = a.difficulty
            if not old or old > t.difficulty:
                raise Halt("Не удалось подтвердить максимальную сложность")
            self.tap(
                a,
                lambda v, old=old: (
                    difficulty_point(v, t) if v.difficulty == old else None
                ),
                "Выбираю сложность " + ROMAN[t.difficulty],
            )
            try:
                a = self.wait(
                    PREP,
                    when=lambda v, old=old: (
                        v.matches(t.dungeon)
                        and v.difficulty is not None
                        and old < v.difficulty <= t.difficulty
                    ),
                )
            except Halt as exc:
                self.check()
                raise Halt(
                    f"Проверьте доступность сложности {ROMAN[t.difficulty]} · {exc}"
                ) from exc
        initial = a.attempts

        def adjusting(view, n, off=True):
            # A previous series may leave more attempts selected than we can pay for.
            # Only permit reducing this value, never entering a fight in this state.
            return view.prepared(t, n, off, reducing_to=batch.count)

        if not adjusting(a, initial, False):
            raise Halt("Не подтверждены сложность, цена или исходное число попыток")
        if a.refill is True:
            self.tap(
                a,
                lambda v: (
                    v.point("refill_on", 0.91)
                    if adjusting(v, initial, False) and v.refill is True
                    else None
                ),
                "Выключаю быстрое пополнение",
            )
            a = self.wait(PREP, when=lambda v: adjusting(v, initial), timeout=5)
        if not adjusting(a, initial):
            raise Halt("Быстрое пополнение не подтверждено как выключенное")
        step = 1 if initial < batch.count else -1
        key = "plus" if step == 1 else "minus"
        for n in range(initial, batch.count, step):
            self.tap(
                a,
                lambda v, n=n: v.point(key, 0.92) if adjusting(v, n) else None,
                f"Попытки · {n + step}/{batch.count}",
            )
            a = self.wait(PREP, when=lambda v, n=n: adjusting(v, n + step), timeout=5)
        if not a.prepared(t, batch.count):
            raise Halt("Не удалось подтвердить стоимость серии")
        if a.balance - batch.cost < self.plan.config.keep:
            raise Halt("Затрагивается защищённый остаток")
        return a

    def select_team(self, a, t):
        for _ in range(12):
            if a.team == t.team:
                break
            if not a.team:
                raise Halt("Не распознан номер отряда")
            prev = a.team
            step = 1 if t.team > prev else -1
            self.tap(
                a,
                lambda v, step=step, prev=prev: (
                    v.team_step(prev + step) if v.team == prev else None
                ),
                f"Выбираю отряд {t.team:02d}",
            )
            a = self.wait(
                TEAM, when=lambda v, prev=prev, step=step: v.team == prev + step
            )
        if a.team != t.team or a.borrowed is not False:
            raise Halt("Отряд или состояние поддержки не подтверждены")
        if t.support:
            self.tap(
                a,
                lambda v: (
                    v.point("choose_support", 0.91)
                    if v.team == t.team and v.borrowed is False
                    else None
                ),
                "Ищу поддержку · " + t.support,
            )
            a = self.wait(BORROW)
            for i in range(5):
                if support_point(a, t.support):
                    break
                if i == 4:
                    raise Halt("Не найден выбранный персонаж поддержки")
                self.wait(BORROW)
                self.check()
                self.s.drag((266, 552), (266, 274), 0.52, self.stop)
                self.stop.wait(1)
                a = self.wait(BORROW)
            self.tap(a, lambda v: support_point(v, t.support), "Предпросмотр поддержки")
            a = self.wait(BORROW, when=lambda v: support_ready(v, t.support), timeout=5)
            self.tap(
                a,
                lambda v: (
                    v.point("support_ok", 0.91) if support_ready(v, t.support) else None
                ),
                "Подтверждаю поддержку · " + t.support,
            )
            a = self.wait(TEAM, when=lambda v: v.team == t.team and v.borrowed is True)
        return a

    def open_team(self, a, batch):
        """Reacquire a flickering preparation screen only before any tap was sent."""
        baseline = a.balance
        reserve = self.initial_reserve
        if reserve is None or a.reserve_balance not in (None, reserve):
            raise Halt("Не удалось сверить резервную энергию")

        issue = ""

        def ready(v):
            nonlocal issue
            if v.reserve_balance != reserve:
                issue = "Не подтверждена резервная энергия"
            elif v.balance not in (baseline, baseline + 1) or v.balance > 300:
                issue = f"Изменился баланс · ожидалось {baseline}, распознано {v.balance if v.balance is not None else 'неясно'}"
            elif not v.prepared(batch.target, batch.count):
                issue = "Не подтверждены подземелье, сложность, попытки, цена или отключение пополнения"
            else:
                point = v.point("challenge", 0.91)
                issue = "" if point else "Не распознана кнопка выбора отряда"
                return point
            return None

        for attempt in range(3):
            if attempt or not ready(a):
                self.note("Повторно сверяю цену, энергию и кнопку выбора отряда")
                try:
                    a = self.wait(PREP, when=ready, timeout=5)
                except Halt as exc:
                    self.check()
                    if issue:
                        raise Halt(f"{issue} · {exc}") from exc
                    raise
            balance = a.balance
            try:
                self.tap(
                    a,
                    lambda v, expected=balance: (
                        ready(v) if v.balance == expected else None
                    ),
                    "Проверяю отряд",
                )
            except TargetChanged:
                if attempt == 2:
                    raise
                continue
            if balance != baseline:
                self.note(
                    f"Перед выбором отряда энергия изменилась · {baseline} → {balance}"
                )
            return balance

    def start_batch(self, q, batch):
        if (
            not self.plan.collect
            or self.approved is not q
            or self.plan.config != q.config
            or batch not in q.batches
            or not self.identified
        ):
            raise Halt("Нет подтверждения на запуск боя")
        t = batch.target
        identity = self.guide_identity
        self.guide_identity = None
        if identity is None:
            profile = self.profile()
        else:
            if identity != (self.account, self.paused_seconds):
                raise Halt("После паузы или смены профиля нужен новый расчёт")
            profile = self.account
        self.book.verify(q, profile)
        started_pause = self.paused_seconds

        def reserve_start():
            if started_pause != self.paused_seconds or game_day() != q.day:
                raise Halt("После паузы или смены дня нужен новый расчёт")
            self.verify_clock()
            if self.after_batch and self.after_batch.is_set():
                raise Halt("Новая серия отменена по команде")
            self.check()
            self.key = self.book.reserve(q, batch, balance, self.activity)
            self.pending = f"{t.dungeon.label} · резерв {batch.cost} энергии"

        self.ornament_before = None
        if t.dungeon.kind == "ornament":
            a = self.prepare_ornament(self.locate(t), batch)
            balance = a.balance
            self.ornament_before = balance
            self.tap(
                a,
                lambda v: v.oe_start(batch, balance, self.initial_reserve),
                f"Планарки · {batch.count} × 40 энергии",
                before_input=reserve_start,
            )
            self.engage_ornament()
            return
        a = self.configure(self.locate(t), batch)
        balance = self.open_team(a, batch)
        a = self.select_team(self.wait(TEAM, when=lambda v: v.team is not None), t)

        self.tap(
            a,
            lambda v: (
                v.point("start_fight", 0.92)
                if v.team == t.team
                and v.borrowed is bool(t.support)
                and v.bright("start_fight")
                else None
            ),
            f"Старт · {batch.count} × {t.dungeon.price} энергии",
            before_input=reserve_start,
        )

    def observe(self, expected):
        def count_ok(v):
            return v.completed == expected or (
                v.completed is None
                and v.oe_result(expected, getattr(self, "ornament_before", None))
            )

        deadline = self.clock() + 1800
        last_hud = self.clock()
        state = None
        repeats = 0
        entered = False
        switched = False
        enabled = False
        prev_result = False
        last_error = None
        result_since = None
        next_check = 0
        while self.clock() < deadline:
            if self.hold():
                state = None
                repeats = 0
                prev_result = False
            a = self.frame()
            self.stop.wait(0.19)
            if a is None:
                state = None
                repeats = 0
                prev_result = False
                continue
            if a.page == VICTORY and entered:
                if result_since is None:
                    result_since = self.clock()
                if not count_ok(a):
                    prev_result = False
                    if self.clock() - result_since > 6:
                        shown = (
                            a.completed if a.completed is not None else "не прочитано"
                        )
                        raise Halt(
                            f"Число прохождений не подтверждено · ожидалось {expected}, на экране {shown}. Повтора не будет"
                        )
                    continue
                if prev_result:
                    elapsed = a.clear_time
                    self.details.append(
                        f"Победа · прохождений {expected}"
                        + (f" · время {elapsed}" if elapsed else "")
                    )
                    self.tap(
                        a,
                        lambda v: (
                            v.point("COMBAT_EXIT", 0.84)
                            if v.page == VICTORY and count_ok(v)
                            else None
                        ),
                        "Победа · выхожу без повтора",
                    )
                    self.note("Победа · жду возврата из боя для проверки расхода")
                    try:
                        return self.wait(PREP, INDEX, WORLD, OE, timeout=45)
                    except Halt as exc:
                        self.check()
                        raise Halt(
                            f"Победа подтверждена, расход ещё не сверен · {exc}"
                        ) from exc
                prev_result = True
                continue
            prev_result = False
            if a.page != FIGHT:
                state = None
                repeats = 0
                if self.clock() > next_check:
                    err = obstruction(a)
                    next_check = self.clock() + 1.3
                    if err and err == last_error:
                        raise Halt(err + " · автоматический повтор отключён")
                    last_error = err
                if self.clock() - last_hud > 85:
                    raise Halt("Не подтверждены бой или его итог. Повтора не будет")
                continue
            last_hud = self.clock()
            last_error = None
            if not entered:
                self.note("Начало боя подтверждено")
                entered = True
            current = a.auto
            repeats = repeats + 1 if current is state else 1
            state = current
            if current is True and repeats >= 2 and not enabled:
                self.note("Автобой включён")
                enabled = True
            if current is False and repeats >= 3 and not switched and not enabled:
                self.tap(
                    a,
                    lambda v: (
                        (1148, 40) if v.page == FIGHT and v.auto is False else None
                    ),
                    "Включаю автобой",
                )
                switched = True
                repeats = 0
            elif current is False and repeats >= 16 and (enabled or switched):
                raise Halt("Автобой выключен. Проверьте бой вручную")
            elif current is None and repeats >= 45:
                raise Halt("Состояние автобоя неизвестно")
        raise Halt("Истекло время боя. Проверьте результат вручную")
