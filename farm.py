"""Farm orchestration. Preview and free modes cannot authorize combat."""

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

from combat import Combat
from dungeons import TEAM, FarmView
from ledger import Ledger, exclusive, game_day
from planner import HOME, MODES, ROMAN, Settings
from routes import GUIDE_TABS
from routine import TASKS, Halt, Plan, Routine
from screens import DAILY, WORLD


@dataclass(frozen=True)
class FarmPlan(Plan):
    config: Settings = field(default_factory=Settings)


def server_minutes(now=None):
    now = (now or datetime.now(UTC)).astimezone(UTC)
    return (3 * 60 - now.hour * 60 - now.minute) % 1440


class FarmRoutine(Combat, Routine):
    view_type = FarmView
    tap_limit = 530

    def __init__(self, *args, after_batch=None, folder=HOME, **kwargs):
        super().__init__(*args, **kwargs)
        self.folder = folder
        self.approved = None
        self.after_batch = after_batch
        self.activity = None
        self.progress = []
        self.details = []
        self.key = None
        self.initial_reserve = None
        self.identified = False
        self.clock_sample = None
        self.actual = 0
        self.quoted = None
        self.first_balance = None
        self.last_balance = None
        self.day = game_day()
        self.account = None
        self.guide_identity = None
        self.inside_guide = False
        self.results[TASKS["daily"]] = "Не проверено"
        self.results[TASKS["energy"]] = "Не проверено"

    def summary(self):
        text = super().summary().splitlines()
        cfg = self.plan.config
        text[0] = f"HSR Worker 0.6.5   ·   {self.started:%d.%m.%Y %H:%M}   ·   " + (
            "Проверка плана" if not self.plan.collect else MODES[cfg.mode]
        )
        text.extend(
            [
                "",
                f"Игровой день Europe · {self.day}",
                (
                    "Обычная энергия на момент запуска · максимальная сложность"
                    if cfg.quick
                    else f"Лимит сеанса {cfg.session} · дня {cfg.day} · оставить {cfg.keep}"
                ),
            ]
        )
        if self.quoted:
            text.extend(["", "Расчёт до запуска", self.quoted.description()])
        text.extend(
            [
                "",
                "Результаты",
                *self.details,
                f"Подтверждённый расход · {self.actual} обычной энергии",
            ]
        )
        if self.key:
            text.append(
                "Остался резерв. Перед новым запуском проверьте его в плане фарма."
            )
        if self.progress:
            text.extend(
                ["", "Тренировка · " + " → ".join(map(str, self.progress)) + " / 500"]
            )
            if self.progress[-1] < 500:
                text.append(
                    f"До 500 осталось {500 - self.progress[-1]}. Отдельные задания не выполнялись."
                )
        return "\n".join(text)

    def profile(self):
        a = self.wait(WORLD, when=lambda v: bool(v.account))
        uid = a.account
        self.wait(WORLD, when=lambda v: v.account == uid, timeout=5)
        if self.account and uid != self.account:
            raise Halt("Изменился профиль игры")
        return uid

    def verify_guide_identity(self):
        before = self.paused_seconds
        uid = self.profile()
        if before != self.paused_seconds or uid != self.account:
            raise Halt("Не удалось подтвердить профиль перед входом в путеводитель")
        self.guide_identity = (uid, before)
        self.inside_guide = False

    def guide(self):
        # Never silently re-enter from the world with an old UID check.
        if self.plan.collect and self.inside_guide:
            return self.wait(*GUIDE_TABS)
        a = super().guide()
        self.inside_guide = True
        return a

    def verify_clock(self):
        if not self.clock_sample:
            raise Halt("Не подтверждён таймер обновления Europe")
        left, then = self.clock_sample
        remaining = left - (time.monotonic() - then) / 60
        if (
            game_day() != self.day
            or abs(server_minutes() - remaining) > 3
            or remaining < 36
        ):
            raise Halt(
                "Сброс дня близко или таймер игры расходится с Europe. Новый бой запрещён"
            )

    def training(self):
        self.active = TASKS["daily"]
        a = self.daily()
        a = self.wait(
            DAILY, when=lambda v: v.activity == a.activity and v.stages == a.stages
        )
        if self.activity is not None and a.activity < self.activity:
            raise Halt("Шкала тренировки уменьшилась. Проверьте игровой день")
        self.activity = a.activity
        if not self.progress or self.progress[-1] != self.activity:
            self.progress.append(self.activity)
        self.details.append("Тренировка · " + self.results[self.active])
        for title, (current, total) in a.training_counts.items():
            self.details.append(f"  {title} · {current}/{total}")
        left = a.reset_minutes
        if left is not None:
            self.clock_sample = (left, time.monotonic())

    def read_balance(self):
        self.active = TASKS["energy"]
        a = self.index()
        b = self.wait(
            a.page,
            when=lambda v: (
                v.balance == a.balance and v.reserve_balance == a.reserve_balance
            ),
        )
        if self.first_balance is None:
            self.first_balance = b.balance
            self.initial_reserve = b.reserve_balance
        self.last_balance = b.balance
        if self.book.bound() in (None, self.account):
            self.book.remember_balance(self.account, b.balance)
        self.set(
            f"{self.first_balance} → {b.balance}/300 · резерв {self.initial_reserve} → {b.reserve_balance}"
        )
        if self.plan.collect and (
            b.reserve_balance is None or b.reserve_balance != self.initial_reserve
        ):
            raise Halt("Резервная энергия не подтверждена или изменилась")
        return b.balance

    def inspect_targets(self):
        for t in self.plan.config.targets:
            if not t.enabled:
                continue
            self.active = t.dungeon.name
            a = self.locate(t)
            if t.dungeon.kind == "ornament":
                text = f"{t.dungeon.label} · V · 40 за попытку · погружатели {a.immersifiers} · пресет {t.team:02d}"
                self.details.append(text)
                self.note(text)
                self.back_from_prep(a)
                continue
            result = (
                f"{t.dungeon.label} · сложность {ROMAN[a.difficulty]} · цена {a.price} · пополнение "
                + {True: "включено", False: "отключено", None: "неизвестно"}[a.refill]
            )
            if a.difficulty != t.difficulty:
                result += f" · перед боем будет выбрана {ROMAN[t.difficulty]}"
            if (
                a.attempts == 1
                and a.price == t.dungeon.price
                and a.balance is not None
                and a.balance >= a.price
                and a.refill is not None
            ):
                self.tap(
                    a,
                    lambda v, t=t: (
                        v.point("challenge", 0.91)
                        if v.matches(t.dungeon)
                        and v.attempts == 1
                        and v.price == t.dungeon.price
                        and v.balance is not None
                        and v.balance >= v.price
                        else None
                    ),
                    "Просмотр отряда без запуска",
                )
                a = self.wait(TEAM, when=lambda v: bool(v.team))
                result += f" · выбран отряд {a.team:02d}"
                if a.team != t.team:
                    result += f" · в плане {t.team:02d}"
            else:
                result += " · отряд не проверен"
            self.details.append(result)
            self.note(result)
            self.back_from_prep(a)

    def run_farm(self):
        cfg = self.plan.config
        self.active = "Вход"
        self.login()
        if self.plan.collect and not (
            self.verified_europe or getattr(self.s, "europe_verified", False)
        ):
            raise Halt(
                "Нужен новый вход с подтверждением Europe. Завершите сеанс и откройте план заново"
            )
        if self.verified_europe:
            self.s.europe_verified = True
        self.account = self.profile()
        self.identified = True
        if self.plan.collect:
            if self.book.bound() not in (None, self.account):
                raise Halt("Сменился аккаунт. Проверьте привязку в плане фарма")
            if self.book.pending():
                raise Halt("Проверьте резерв в плане фарма перед повтором")
        self.details.append(
            "Учтено до сеанса · "
            + str(self.book.usage(self.account, self.day).spent)
            + " энергии"
        )
        for k in ("assign", "mail", "support", "calendar"):
            if k in self.plan.tasks:
                self.active = TASKS[k]
                getattr(self, k)()
        # UID is readable in the world. Check it at the entrance to the
        # uninterrupted training → index → dungeon chain instead of reopening it.
        self.home()
        self.verify_guide_identity()
        self.training()
        balance = self.read_balance()
        q = self.quoted = self.book.quote(cfg, self.account, balance, self.activity)
        self.active = "План фарма"
        if not self.plan.collect:
            if self.book.pending():
                self.details.append(
                    "Есть незавершённый бой. Новый запуск заблокирован."
                )
            if self.book.bound() not in (None, self.account):
                self.details.append("Аккаунт не совпадает с привязкой")
            self.inspect_targets()
            self.home()
            self.set("Проверено без запуска боёв", "План фарма")
            return
        if not q.batches:
            self.set(
                "Уже 500/500"
                if cfg.mode == "daily" and self.activity == 500
                else f"Для одного прохождения требуется {cfg.targets[0].dungeon.price} энергии, доступно {balance}"
                if cfg.quick
                else "Нет разрешённых серий при текущих лимитах и балансе"
            )
        else:
            self.verify_clock()
            self.book.verify(q, self.account)
            if q.config != cfg or q.total > min(
                cfg.session, cfg.day, balance - cfg.keep
            ):
                raise Halt("Расчёт расходится с запущенным планом")
            self.note(f"Выполняю план · до {q.total} обычной энергии")
            self.approved = q
            for i, batch in enumerate(q.batches, 1):
                if self.after_batch and self.after_batch.is_set():
                    self.details.append("Остановлено после серии по команде")
                    break
                if cfg.mode == "daily" and self.activity == 500:
                    self.details.append(
                        "500/500 подтверждено. Остаток очереди пропущен"
                    )
                    break
                self.verify_clock()
                self.active = f"Серия {i}"
                t = batch.target
                self.note(
                    f"Серия {i}/{len(q.batches)} · {t.dungeon.label} · {batch.cost} энергии"
                )
                self.start_batch(q, batch)
                a = self.observe(batch.count)
                self.back_from_prep(a)
                self.verify_guide_identity()
                balance = self.read_balance()
                recovered = self.book.settle(self.key, balance)
                self.key = None
                self.pending = ""
                self.actual += batch.cost
                self.details.append(
                    f"Подтверждено · {t.label} · × {batch.count} · {batch.cost} энергии · остаток {balance}"
                )
                if recovered:
                    self.details.append(
                        f"Баланс с учётом восстановления · +{recovered} энергии за время серии"
                    )
                self.training()
            self.set(f"Подтверждено {self.actual} из {q.total} энергии", "План фарма")
        if "pass" in self.plan.tasks:
            self.active = TASKS["pass"]
            self.battle_pass()
        self.home()

    def run(self):
        try:
            with exclusive(self.folder), Ledger(self.folder) as book:
                self.book = book
                self.run_farm()
            self.note("Сеанс завершён · вернулись в мир")
            return True
        except Halt as e:
            self.problem = str(e)
            self.note("Остановка · " + self.problem)
            return False
        except Exception:
            self.problem = "Сеанс прерван · " + self.active
            raise
