"""EN touch adaptation of March7thAssistant/tasks/touch/ornament.py (7c91d18).
Use the selected save, an explicitly checked preset and regular power only.
"""

import re
from functools import cached_property

import numpy as np

from routine import Halt
from screens import read_text

OE = "Извлечение планарных украшений"
ARENA = "Арена планарных украшений"
OE_TEAM = "Персонажи для извлечения"
OE_LIST = "Пресеты для извлечения"


def normalized(text):
    return "".join(c for c in text.casefold() if c.isalnum())


def double_read(rgb, x, r, regex, top=21, bottom=54):
    values = [
        read_text(rgb, (x, top + i, r, bottom - i)).replace(" ", "") for i in (0, 2)
    ]
    match = re.fullmatch(regex, values[0])
    if match and values[0] == values[1]:
        return int(match[1])


class OrnamentView:
    def ornament_page(self):
        if (
            self.hit("oe_arena", 0.76)
            and self.hit("oe_exit", 0.76)
            and self.hit("oe_lv", 0.77)
            and normalized(read_text(self.rgb, (42, 6, 225, 38))) == "divergentuniverse"
        ):
            return ARENA
        if not self.hit("oe_start", 0.94) or not self.hit("oe_refill", 0.91):
            return None
        if self.hit("oe_back", 0.92):
            if self.hit("oe_list", 0.92):
                return OE_LIST
            if self.hit("oe_presets", 0.92):
                return OE_TEAM
        if (
            self.hit("oe_header", 0.92)
            and self.hit("CLOSE", 0.88)
            and self.bright("CLOSE")
            and self.bright("oe_start")
        ):
            return OE

    def oe_result(self, expected, before):
        # The EN result may lack the standard challenge count.
        if (
            before is None
            or expected not in range(1, 7)
            or before < expected * 40
            or not self.hit("oe_rewards", 0.92)
            or not self.hit("oe_stock", 0.91)
            or not self.hit("ENERGY", 0.91)
        ):
            return False
        actual = double_read(
            self.rgb, self.s["ENERGY"][1][0] + 18, 992, r"(\d{1,3})/300"
        )
        return actual is not None and 0 <= actual - (before - expected * 40) <= 6

    def oe_entry(self, d):
        for x, y in self.rows:
            if y < 285:
                continue
            if normalized(
                read_text(self.rgb, (565, y - 22, 791, y + 19), 0.82)
            ) != normalized(d.name):
                continue
            if read_text(self.rgb, (899, y - 18, 935, y + 16), 0.86) == "40":
                return x, y

    def oe_matches(self, d):
        if self.page != OE or d.kind != "ornament" or d.max_tier != 5:
            return False
        # The divider follows the localized boss title, independent of title width.
        bar = self.rgb[86:111, 550:960].astype(int)
        cols = np.flatnonzero(
            (((bar[:, :, 0] - bar[:, :, 2]) > 30) & (bar[:, :, 0] > 90)).sum(axis=0)
            >= 22
        )
        for x in cols + 550:
            if normalized(
                read_text(self.rgb, (500, 77, x - 4, 119), 0.86)
            ) != normalized(d.name):
                continue
            if (
                normalized(read_text(self.rgb, (x + 5, 77, x + 118, 117), 0.85))
                == "difficultyv"
            ):
                return True
        return False

    def oe_balance(self):
        if self.hit("oe_power", 0.91):
            val = double_read(
                self.rgb, self.s["oe_power"][1][0] + 18, 1012, r"(\d{1,3})/300"
            )
            if val is not None and val <= 300:
                return val

    def oe_reserve(self):
        if self.hit("oe_power", 0.91):
            x = self.s["oe_power"][1][0] - 122
            v = read_text(self.rgb, (x, 21, x + 88, 54))
            if re.fullmatch(r"\d{1,4}", v):
                return int(v)

    @cached_property
    def immersifiers(self):
        if self.page == OE and self.hit("oe_stock", 0.92):
            return double_read(
                self.rgb, self.s["oe_stock"][1][0] + 18, 1157, r"(\d{1,2})/12"
            )

    @cached_property
    def oe_count(self):
        a = read_text(self.rgb, (1000, 549, 1126, 577)).replace(" ", "")
        b = read_text(self.rgb, (1096, 550, 1129, 577))
        if a == "Attempts:" + b and re.fullmatch("[1-6]", b):
            return int(b)

    @cached_property
    def oe_cost(self):
        if not self.hit("oe_price", 0.91):
            return None
        x = self.s["oe_price"][1][0]
        return double_read(self.rgb, x + 24, 965, r"(\d{2,3})", 641, 675)

    def oe_ready(self, t, n, reserve):
        return (
            self.oe_matches(t.dungeon)
            and self.hit("oe_save", 0.9)
            and self.immersifiers == 0
            and self.hit("quick_refill_off", 0.91)
            and self.reserve_balance == reserve
            and reserve is not None
            and self.balance is not None
            and self.oe_count == n
            and n in range(1, 7)
            and self.oe_cost == n * 40
        )

    def oe_start(self, batch, balance, reserve):
        if (
            self.oe_ready(batch.target, batch.count, reserve)
            and self.balance == balance
            and balance >= batch.cost
            and self.full_lineup()
        ):
            return self.point("oe_start", 0.94)

    def full_lineup(self):
        return all(
            self.rgb[502:538, x - 17 : x + 17].std() > 32 for x in (548, 624, 701, 778)
        )

    def preset_position(self, team):
        if self.page != OE_LIST:
            return None
        thumb = np.flatnonzero(self.rgb[89:679, 479, 0] > 155)
        if len(thumb) < 40:
            return None
        offset = round(thumb[0] * 590 / len(thumb))
        return 111 + 172 * (team - 1) - offset

    def preset_y(self, team):
        y = self.preset_position(team)
        if y is None:
            return
        if 92 <= y <= 515:
            return y

    def enabled(self, team):
        y = self.preset_y(team)
        return bool(
            y
            and self.hit("oe_enabled", 0.93)
            and abs(self.s["oe_enabled"][1][1] - y) < 10
        )


class OrnamentRun:
    def prepare_ornament(self, a, batch):
        t = batch.target
        if a.immersifiers != 0:
            raise Halt(
                "Планарки · нужен подтверждённый нулевой запас погружателей. Расход предметов отключён"
            )
        if not a.hit("quick_refill_off", 0.91):
            raise Halt("Отключите быстрое пополнение на экране планарок")
        if not a.hit("oe_save", 0.90):
            raise Halt("Нужно активное сохранение Расходящейся вселенной")

        def valid(v, n):
            return v.oe_ready(t, n, self.initial_reserve)

        if not valid(a, a.oe_count):
            raise Halt("Не подтверждены цена, сложность V или энергия для извлечения")
        self.tap(
            a,
            lambda v: (547, 521) if valid(v, a.oe_count) else None,
            "Проверяю пресет планарок",
        )
        screen = self.wait(OE_TEAM, OE_LIST)
        if screen.page == OE_TEAM:
            self.tap(screen, lambda v: v.point("oe_presets", 0.93), "Открываю пресеты")
            screen = self.wait(OE_LIST)
        for _ in range(10):
            y = screen.preset_y(t.team)
            if y:
                break
            self.check()
            if self.pause.is_set():
                raise Halt("Пауза при выборе пресета")
            top, bottom = (327, 210), (327, 523)
            pos = screen.preset_position(t.team)
            if pos is None:
                raise Halt("Не удалось прочитать список пресетов")
            self.s.drag(
                *((top, bottom) if pos < 92 else (bottom, top)), 0.62, self.stop
            )
            self.stop.wait(1.3)
            screen = self.wait(OE_LIST)
        if not y:
            raise Halt("Не найден пресет планарок")
        if not screen.enabled(t.team):
            self.tap(
                screen,
                lambda v: (204, pos + 70) if (pos := v.preset_y(t.team)) else None,
                f"Выбираю пресет {t.team:02d}",
            )
            screen = self.wait(OE_LIST, when=lambda v: v.enabled(t.team))
        self.tap(
            screen,
            lambda v: v.point("oe_back", 0.92) if v.enabled(t.team) else None,
            "Пресет подтверждён",
        )
        a = self.wait(OE, when=lambda v: valid(v, v.oe_count) and v.full_lineup())
        step = 1 if batch.count > a.oe_count else -1
        for n in range(a.oe_count, batch.count, step):
            self.tap(
                a,
                lambda v, n=n: (
                    v.point("oe_plus" if step == 1 else "oe_minus", 0.91)
                    if valid(v, n)
                    else None
                ),
                f"Планарки · попыток {n + step}",
            )
            a = self.wait(OE, when=lambda v, n=n: valid(v, n + step))
        if not a.oe_start(batch, a.balance, self.initial_reserve):
            raise Halt("Не подтверждён старт извлечения")
        return a

    def engage_ornament(self):
        from dungeons import FIGHT

        # M7A _engage_boss, scaled from 1920x1080 to mobile 1280x720.
        a = self.wait(ARENA, FIGHT, timeout=52)
        for i in range(3):
            if a.page == FIGHT:
                return
            self.check()
            if self.pause.is_set():
                raise Halt("Пауза на арене планарок")
            self.note("Подхожу к боссу · планарные украшения")
            self.s.drag((246, 560), (246, 405), 1.25, self.stop)
            self.stop.wait(0.42)
            a = self.wait(ARENA, FIGHT, timeout=12)
            if a.page == FIGHT:
                return
            self.tap(
                a,
                lambda v: (1065, 547) if v.page == ARENA else None,
                "Начинаю бой с боссом",
            )
            self.stop.wait(2.4)
            a = self.wait(ARENA, FIGHT, timeout=30)
        if a.page != FIGHT:
            raise Halt("Не удалось войти в бой на арене")
