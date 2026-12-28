"""Bounded English mobile flows for free modes. Never replace saves. Collect in-match drops only."""

import json
import time
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import cv2
import numpy as np

from currency import CurrencyView, Match, Move
from dungeons import FIGHT, FarmView
from match_state import ECONOMY, Monitor, Observation
from perception import nearby
from routine import Halt, Plan, Routine, TargetChanged
from screens import DAILY, INDEX, read_text
from vision import GUIDE, load_templates, measure

ROGUE = load_templates(True)

MODES = {
    "currency": "Валютные войны",
    "divergent": "Расходящаяся вселенная",
    "simulated": "Виртуальная вселенная",
}
BASE = Path(__file__).parent / "calibration"
PATTERNS = {
    k: (cv2.imread(str(BASE / ("wk_" + k + ".png")), 0), search, area)
    for k, (area, search) in json.loads((BASE / "weekly.json").read_text()).items()
}


@dataclass(frozen=True)
class WeeklyPlan(Plan):
    tasks: tuple = ()
    monthly: bool = False
    mode: str = "currency"
    action: str = "open"

    def __post_init__(self):
        if (
            self.mode not in MODES
            or self.action not in ("open", "play", "resume")
            or self.collect
            or self.monthly
            or self.tasks
            or self.close
        ):
            raise ValueError("Недопустимый сценарий режима")


class WeeklyView(CurrencyView, FarmView):
    def __init__(self, rgb):
        super().__init__(rgb)
        self.w = measure(rgb, PATTERNS)
        # The translucent prompt inherits the changing background. Require
        # the screen identity as well as the exact instruction on each frame.
        if self.has("boss"):
            self.locate("next")
        if self.has("enemy"):
            self.check_continue("foe", 574)
        if (
            self.has("plane")
            or self.has("plane2")
            or self.has("planeNext", "planeRight")
            or self.has("planeMid")
        ):
            self.check_continue("keep", 659)

    @cached_property
    def observation(self):
        return Observation.read(self)

    def locate(self, key):
        if not self.has(key) and (hit := nearby(self.rgb, PATTERNS[key])):
            self.w[key] = hit

    def check_continue(self, key, y):
        self.locate(key)
        if self.has(key) or not self.bright_weekly(640, y):
            return
        for off in (0, -8, 8):
            text = read_text(self.rgb, (409, y - 22 + off, 872, y + 20 + off), 0.94)
            if "".join(text.lower().split()) == "tapanywhereintheblankareatocontinue":
                self.w[key] = (1.0, (640, y))
                return

    def has(self, *keys):
        return all(self.w[k][0] >= 0.89 for k in keys)

    def target(self, step, plan, match):
        if self.decide(plan, match) != step:
            return None
        if step.kind == "box":
            current = self.rgb[553:609, step.x - 34 : step.x + 34]
            if (
                cv2.norm(
                    current,
                    np.frombuffer(step.portrait, dtype=np.uint8).reshape(current.shape),
                    cv2.NORM_L1,
                )
                / current.size
                > 16
            ):
                return None
        if not step.anchor:
            return step.x, step.y
        if not self.has(step.anchor):
            return None
        x, y = self.w[step.anchor][1]
        if abs(x - step.x) <= 34 and abs(y - step.y) <= 34 and self.bright_weekly(x, y):
            return x, y

    def bright_weekly(self, x, y):
        return self.rgb[y - 12 : y + 12, x - 20 : x + 20].max() > 180

    def light(self, x, y):
        return self.rgb[y - 9 : y + 9, x - 9 : x + 9].mean() > 180

    def universe(self, mode):
        h = self.has
        if mode == "simulated" and h("domain", "mapicon", "exit"):
            if h("enemy_lv"):
                return Move("Вступаю в бой", 1065, 547)
            # Fixed minimap. Only walk if an enemy is within the forward cone.
            im = self.rgb[53:198, 44:189].astype(int)
            r, g, b = im.transpose(2, 0, 1)
            mask = ((r > 120) & (r > g + 57) & (r > b + 25)).astype("uint8")
            _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
            # The cyan player arrow points left in this room.
            if self.w["left"][0] < 0.84:
                return
            for (_, _, width, height, size), (x, y) in zip(stats[1:], centers[1:]):
                if (
                    3 <= width <= 13
                    and 4 <= height <= 23
                    and 15 <= size <= 110
                    and 6 < x < 64
                    and abs(y - 73) < 12
                ):
                    return Move("Приближаюсь · бой", 246, 560, (246, 405), 1.25)
        if not any(h(k) for k in ("characters", "path", "bonus", "bless")):
            return
        src = measure(self.rgb, ROGUE)
        if mode == "simulated":
            if h("characters", "launch", "world9") and src["ROGUE_LAUNCH"][0] > 0.89:
                if src["CHARACTER_EMPTY"][0] > 0.85 or not all(
                    self.rgb[511:553, x - 20 : x + 20].mean() > 52
                    for x in (559, 646, 733, 822)
                ):
                    return Move(
                        "Выберите отряд из четырёх персонажей вручную и нажмите «Продолжить»"
                    )
                return Move("Запуск мира 9", 1050, 651)
            if h("path", "hunt") and src["PAGE_ROGUE_PATH"][0] > 0.79:
                return Move("Путь Охоты", 871, 375)
            if (
                h("path", "huntok")
                and src["CHECK_THE_HUNT"][0] > 0.89
                and src["CONFIRM_PATH"][0] > 0.9
                and self.light(1188, 651)
            ):
                return Move("Подтверждаю Охоту", 1095, 654)
            if h("bonus", "gift"):
                if h("giftok") and self.light(747, 650):
                    return Move("Принимаю бонус", 640, 650)
                return Move("Бонус · благословение", 972, 320)
        if h("bless", "resonance", "huntlabel") and src["COSMIC_FRAGMENT"][0] > 0.9:
            if h("blessok") and self.light(1190, 650):
                return Move("Подтверждаю резонанс", 1095, 650)
            return Move("Резонанс Охоты", 640, 320)
        if (
            h("bless", "reset")
            and src["COSMIC_FRAGMENT"][0] > 0.9
            and src["BOTTOM_WHITE_BAR"][0] > 0.66
        ):
            if h("blessok") and self.light(1190, 650):
                return Move("Подтверждаю благословение", 1095, 650)
            if h("huntlabel"):
                return Move("Благословение Охоты", self.w["huntlabel"][1][0], 320)
            return Move("Благословение в центре", 640, 320)

    def decide(self, plan, match=None):
        mode = plan.mode
        opening = plan.action == "open"
        h = self.has
        if match and match.outcome:
            if self.page in (GUIDE, INDEX, DAILY):
                return Move(match.outcome)
            return self.currency(opening, match)
        if h("rewards", "close"):
            return Move("Закрываю таблицу очков", 1191, 194, anchor="close")
        if h("points") and (h("cwname") or h("duname")):
            return Move("Обновление очков", 646, 574)
        if h("updated", "blank"):
            return Move("Обновление вселенной", 640, 617, anchor="blank")
        if (
            (
                h("cosmic")
                or (
                    self.page == GUIDE
                    and (h("currency", "ascending", "go") or h("du", "classic"))
                )
            )
            and self.bright("CLOSE")
            and self.hit("CLOSE", 0.83)
        ):
            if mode == "currency":
                if h("currency", "locked"):
                    return Move("Режим закрыт на этом аккаунте")
                if h("currency", "ascending", "go"):
                    return Move("Вход в Валютные войны", 1040, 616, anchor="go")
                if h("du"):
                    return Move("Раздел Валютных войн", 235, 213)
            else:
                if h("currency"):
                    return Move("Раздел вселенных", 275, 311)
                if h("du", "classic"):
                    if mode == "simulated":
                        return Move("Вход в Виртуальную вселенную", 518, 234)
                    if h("go"):
                        return Move(
                            "Вход в Расходящуюся вселенную", 1040, 616, anchor="go"
                        )
            return
        if self.page in (GUIDE, INDEX, DAILY) and h("tab"):
            return Move("Еженедельные режимы", 366, 111, anchor="tab")
        if mode == "currency":
            return self.currency(opening, match or Match(), plan.action == "resume")
        if mode == "simulated":
            if h("sim", "ability"):
                if opening:
                    return Move("Виртуальная вселенная открыта")
                if h("nine"):
                    return Move("Мир 9", 898, 370)
            if not opening and h("sim", "four", "download"):
                return Move("Загрузка персонажей", 1040, 654)
        if mode == "divergent":
            if h("duname", "dustart"):
                return (
                    Move("Расходящаяся вселенная открыта")
                    if opening
                    else Move("Выбор экстраполяции", 1005, 642)
                )
            if not opening and h("cycle", "ordinary"):
                return Move("Циклическая экстраполяция", 341, 409)
            if (
                not opening
                and h("week", "five", "threshold", "duready")
                and all(
                    self.rgb[629:663, x - 17 : x + 17].std() > 32
                    for x in (636, 713, 790, 868)
                )
            ):
                return Move("Циклическая экстраполяция · V", 1080, 644)
        if not opening and (step := self.universe(mode)):
            return step
        if not opening and self.page == FIGHT and self.auto is False:
            return Move("Включаю автобой", 1148, 40, kind="auto")


class WeeklyRoutine(Routine):
    view_type = WeeklyView
    tap_limit = 420

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.monitor = Monitor()

    def verify_economy(self):
        pending = self.monitor.pending
        deadline = self.clock() + 8
        previous = None
        while self.clock() < deadline:
            self.hold()
            view = self.frame()
            if view and pending.confirmed(view.observation):
                state = view.observation
                signature = (
                    state.phase,
                    state.stage,
                    state.gold,
                    state.level,
                    state.xp,
                    state.free,
                )
                if previous == signature:
                    self.monitor.observe(view, None)
                    self.monitor.pending = None
                    return
                previous = signature
            else:
                previous = None
                if view and self.monitor.last != (view.observation, "Ожидание"):
                    self.monitor.observe(view, None)
                    self.monitor.capture(view)
            self.stop.wait(0.16)
        raise Halt(
            f"Не подтверждено · {pending.step.description}. Проверьте баланс. Повтор отключён."
        )

    def summary(self):
        return "\n".join(
            [
                f"HSR Worker 0.6.5 · {self.started:%d.%m.%Y %H:%M}",
                MODES[self.plan.mode],
                *(self.match.report() if self.match else []),
                *self.steps,
                self.problem
                or ("Управление передано игроку" if not self.steps else ""),
            ]
        )

    def run(self):
        self.steps = []
        self.match = Match() if self.plan.mode == "currency" else None
        if not self.match:
            self.tap_limit = 220
        self.note(MODES[self.plan.mode])
        if self.match and self.plan.action != "open":
            self.note("0.6.5 · один матч A0 · без повтора")
        try:
            if self.plan.action != "resume":
                a = self.frame()
                if not a or (
                    a.page not in (GUIDE, INDEX, DAILY)
                    and not a.decide(self.plan, self.match)
                ):
                    self.login()
                    self.guide()
            self.play()
            return True
        except Halt as e:
            self.problem = str(e)
            self.note(self.problem)
            return False
        except Exception:
            self.problem = "Сеанс прерван"
            raise

    def verify_deployment(self, step):
        """Only retry the same drag on a stable, unchanged board."""
        used, _capacity = step.key
        for attempt in range(2):
            end = self.clock() + 4
            unchanged = 0
            while self.clock() < end:
                self.hold()
                a = self.frame()
                if a is None:
                    self.stop.wait(0.12)
                    continue
                started = time.monotonic()
                next_move = a.decide(self.plan, self.match)
                if a.field and a.field.stage == step.stage and a.field.used > used:
                    return
                if next_move and next_move != step:
                    # A modal or a changed board belongs to the main loop.
                    return
                unchanged = unchanged + 1 if next_move == step else 0
                if (
                    unchanged >= 3
                    and not self.pause.is_set()
                    and self.s.age + 1000 * (time.monotonic() - started) < 600
                ):
                    if attempt or self.count >= self.tap_limit:
                        self.note(
                            f"{step.stage} · перенос не засчитан · ищу другой вариант"
                        )
                        self.match.moves.add(
                            (step.stage, step.kind, (step.x, step.y), step.end)
                        )
                        return False
                    self.check()
                    self.note("Поле не изменилось · повторяю перенос медленнее")
                    self.s.drag((step.x, step.y), step.end, 0.85, self.stop)
                    self.count += 1
                    self.stop.wait(1.35)
                    break
                self.stop.wait(0.18)
            else:
                return

    def verify_lead(self, step):
        deadline = self.clock() + 6
        stable = 0
        while self.clock() < deadline:
            self.hold()
            a = self.frame()
            if a and a.has("prep", "store") and a.field and a.field.stage == step.stage:
                slot = next((s for s in a.field.field if s.point == step.end), None)
                if slot and a.roster.name(slot) == step.key[0]:
                    stable += 1
                    if stable >= 2:
                        self.match.record_team(a.roster)
                        return
                else:
                    stable = 0
            else:
                stable = 0
            self.stop.wait(0.15)
        raise Halt(
            f"{step.stage} · не удалось подтвердить выход {step.key[0]} на поле. Проверьте состав."
        )

    def play(self):
        last = None
        started = changed = self.clock()
        retries = 0
        rank_steps = 0
        walks = 0
        last_fight = -1000
        fight_start = None
        while (
            self.clock() - started < (3200 if self.match else 1800)
            and self.count < self.tap_limit
        ):
            self.hold()
            a = self.frame()
            step = a.decide(self.plan, self.match) if a else None
            if self.match and a:
                state = self.monitor.observe(a, step)
                if state.phase in ("Подготовка", "Переполнение") and step:
                    self.match.record_team(a.roster)
                if (step and step != last) or (
                    not step
                    and self.clock() - changed > 24
                    and self.clock() - changed < 25
                ):
                    self.monitor.capture(a)
            if self.match and a and self.plan.action != "open" and a.currency_combat():
                self.match.active = True
            if (
                a
                and (a.page == FIGHT or (self.match and a.currency_combat()))
                and self.plan.action != "open"
            ):
                walks = 0
                last_fight = self.clock()
                if self.match:
                    fight_start = fight_start or last_fight
                    if last_fight - fight_start > 600:
                        raise Halt("Бой длится более 10 минут. Проверьте автобой.")
            if (
                last
                and last.kind == "loot"
                and step
                and step.kind != "loot"
                and a.field
            ):
                status = "сферы собраны"
                if a.drops:
                    status = (
                        "часть сфер осталась"
                        if a.field.has_bench_space
                        else "запас полон, часть сфер осталась"
                    )
                if not self.steps[-1].endswith(status):
                    self.steps.append(f"{last.stage} · {status}")
            if (
                last
                and last.kind == "deploy"
                and step
                and a
                and a.field
                and a.field.stage == last.stage
            ):
                status = f"{last.stage} · на поле {a.field.used}/{a.field.capacity}"
                if self.steps[-1] != status:
                    self.steps.append(status)
            if step and step.kind in ("victory", "loss", "fight", "finish"):
                fight_start = None
            if self.clock() - max(changed, last_fight) > (
                55 if last and last.kind in ("fight", "shortConfirm", "auto") else 26
            ):
                if self.match and self.match.outcome:
                    raise Halt(
                        self.match.outcome + " · проверьте последнюю страницу итогов"
                    )
                if (
                    a
                    and self.match
                    and a.overflowing
                    and a.field
                    and a.field.used < a.field.capacity
                ):
                    raise Halt(
                        f"{a.field.stage} · состав {a.field.used}/{a.field.capacity} · не найден подходящий герой для свободного места."
                    )
                if a and self.match and (a.overflowing or self.match.sale_check):
                    raise Halt(
                        "Переполнение запаса · не удалось безопасно освободить место. Проверьте запас вручную."
                    )
                if a and self.match and a.has("hide"):
                    stage = a.shop_board.stage if a.shop_board else "этап не распознан"
                    raise Halt(
                        f"Магазин · {stage} · не подтверждён переход. Проверьте карты и нажмите «Продолжить»."
                    )
                if last and last == step:
                    raise Halt(
                        f"Экран не изменился · {last.description}. Автоповтор отключён."
                    )
                raise Halt(
                    "Нужен ручной шаг. Проверьте экран игры и нажмите «Продолжить» в режимах."
                )
            retry = bool(step and step == last and not step.end)
            if retry and step.anchor and self.clock() - changed >= 2.5:
                if retries >= 2:
                    raise Halt(
                        f"Экран не изменился · {step.label} · два повтора. Проверьте игру."
                    )
            elif not step or retry:
                self.stop.wait(0.26)
                continue
            if step.anchor and not a.target(step, self.plan, self.match):
                self.stop.wait(0.26)
                continue
            if not step.x:
                b = self.frame()
                if (
                    not b
                    or b.decide(self.plan, self.match) != step
                    or self.pause.is_set()
                ):
                    continue
                if self.match and self.match.active and not self.match.outcome:
                    raise Halt(
                        "Возврат в меню без подтверждения результата. Повтор отключён."
                    )
                self.steps.append(step.label)
                self.note(step.label)
                return
            if step.end:
                if step.duration == 1.25:
                    walks += 1
                    if walks > 4:
                        raise Halt("Проведите отряд к следующему противнику вручную")
                elif step == last and step.duration != 0.25:
                    raise Halt("Расстановка не изменилась. Проверьте поле вручную.")
                if step.duration == 0.25:
                    rank_steps += 1
                    if rank_steps > 18:
                        raise Halt("Выберите A0 вручную")
            if step.label in (
                "Выбор формата",
                "Выбор экстраполяции",
                "Мир 9",
            ) and self.steps.count(step.label):
                raise Halt("Возврат в меню режима. Повторный запуск отключён")
            if self.match and not retry:
                if self.monitor.cycle(state, step):
                    self.match.visited.add(state.stage)
                    self.note("Повтор входа в магазин · продолжаю без покупок")
                    continue
                if step.kind == "sellReserve" and step.balance is None:
                    raise Halt("Баланс перед продажей не распознан")
            try:
                if step.end:
                    b = self.wait(a.page, timeout=4)
                    checked = time.monotonic()
                    if (
                        b.decide(self.plan, self.match) != step
                        or self.pause.is_set()
                        or self.s.age + 1000 * (time.monotonic() - checked) > 600
                    ):
                        continue
                    self.note(step.label)
                    self.check()
                    self.s.drag((step.x, step.y), step.end, step.duration, self.stop)
                    self.count += 1
                    self.stop.wait(1.35)
                    if step.kind == "upgrade" and step.key:
                        self.verify_lead(step)
                    if (
                        step.kind == "deploy"
                        and step.key
                        and self.verify_deployment(step) is False
                    ):
                        continue
                else:
                    self.tap(
                        a,
                        lambda v, step=step: v.target(step, self.plan, self.match),
                        step.description
                        if not retry
                        else f"{step.description} · повтор {retries + 1}/2",
                        hold_ms=200 if step.kind == "box" else 100 if retry else 0,
                    )
            except TargetChanged:
                continue
            if retry:
                retries += 1
                self.steps.append(f"{step.description} · повтор {retries}/2")
                changed = self.clock()
                continue
            if self.match:
                self.monitor.sent(state, step)
                if step.kind in ECONOMY:
                    self.verify_economy()
            retries = 0
            if step.kind == "loot":
                if last is None or last.kind != "loot":
                    self.steps.append(step.description)
            else:
                self.steps.append(step.description)
            if self.match:
                self.match.commit(step)
                if step.kind in ("victory", "loss") or step.label in (
                    "Применяю стратегию",
                    "Переход между планами",
                    "Получаю снабжение",
                ):
                    self.stop.wait(2.4)
                if step.kind in ("shop", "box", "boxChoice"):
                    self.stop.wait(0.68)
            last = step
            changed = self.clock()
        raise Halt("Лимит сеанса. Для продолжения проверьте игру.")
