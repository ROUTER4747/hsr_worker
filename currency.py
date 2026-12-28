"""Currency Wars on English 1280x720 mobile frames. Only in-match coins."""

import re
from dataclasses import dataclass, field, replace
from functools import cached_property

import cv2
import numpy as np

from dungeons import FIGHT
from perception import card_row
from roster import NAMES, Roster, offer_name
from screens import read_text
from vendor.m7a.tasks.weekly.currency_wars_strategy import (
    Board,
    Offer,
    Slot,
    Unit,
    default_deployment,
    default_front_offer,
    interest_tier,
    should_buy_exp,
)


@dataclass(frozen=True)
class Move:
    label: str
    x: int = 0
    y: int = 0
    end: tuple = ()
    duration: float = 0.54
    kind: str = ""
    stage: str = ""
    key: tuple = ()
    # Explicit opt-in for reversible navigation only. Identity is independent
    # of animation jitter. Resolve actual coordinates on each fresh frame.
    anchor: str = ""
    price: int = 4
    balance: int | None = None
    portrait: bytes = field(default=b"", compare=False, repr=False)

    @property
    def description(self):
        if self.kind != "finish" or not self.key:
            return self.label
        if self.key[0] == "rating":
            return "Оценка матча · " + (self.key[1] or "—")
        if self.key[0] == "boss":
            return "Финальный бой · " + (
                "победа" if self.key[1] == "victory" else "поражение"
            )
        if self.key[0] == "rewards":
            return (
                "Материалы · "
                + (self.key[2] or "—")
                + " · очки возвышения · "
                + (self.key[3] or "—")
            )
        if self.key[0] == "stats":
            return "Очки матча · " + (self.key[2] or "—")
        if self.key[-1] in RETURN:
            return "Возвращаюсь в Валютные войны"
        if self.key[-1] in FORWARD:
            return "Следующая страница итогов"
        return self.label


@dataclass
class Match:
    active: bool = False
    rejected: int = 0
    visited: set = field(default_factory=set)
    moves: set = field(default_factory=set)
    battles: list = field(default_factory=list)
    outcome: str = ""
    grade: str = ""
    points: str = ""
    materials: str = ""
    ascension: str = ""
    stats_seen: bool = False
    stage: str = ""
    bought: set = field(default_factory=set)
    equipped: set = field(default_factory=set)
    boxes: set = field(default_factory=set)
    free_rolls: dict = field(default_factory=dict)
    refreshes: dict = field(default_factory=dict)
    purchases: int = 0
    experience: int = 0
    sale_check: tuple = ()
    sold_stages: set = field(default_factory=set)
    short_stage: str = ""
    reviewed: set = field(default_factory=set)

    last_team: str = ""
    last_focus: str = ""

    def record_team(self, roster):
        if roster and roster.field:
            self.last_team = roster.summary()
            self.last_focus = (
                f"{roster.focus} ({roster.focus_position})" if roster.focus else ""
            )

    def report(self):
        if not (self.stage or self.outcome or self.battles):
            return []
        return [
            self.outcome or "Матч не завершён",
            *([f"Оценка · {self.grade}"] if self.grade else []),
            *([f"Очки матча · {self.points}"] if self.points else []),
            *([f"Материалы · {self.materials}"] if self.materials else []),
            *([f"Очки возвышения · {self.ascension}"] if self.ascension else []),
            *([f"Распознаны на поле · {self.last_team}"] if self.last_team else []),
            *([f"Приоритет состава · {self.last_focus}"] if self.last_focus else []),
            f"Последний этап · {self.stage or '—'}",
            f"Бои за сеанс · побед {self.battles.count('victory')} · поражений {self.battles.count('loss')}",
            f"Подтверждено · карт {self.purchases} · опыта {self.experience} · обновлений {sum(self.refreshes.values())} платных и {sum(self.free_rolls.values())} бесплатных",
            "",
        ]

    def commit(self, step):
        if (
            step.kind
            in (
                "begin",
                "resume",
                "fight",
                "hide",
                "victory",
                "loss",
                "finish",
                "xp",
                "deploy",
                "recruit",
                "gear",
            )
            or step.stage
        ):
            self.active = True
        if step.kind == "box":
            self.boxes.add((step.stage, step.x))
        if step.kind == "inspectReserve":
            self.sale_check = (step.stage, step.x, step.portrait, step.balance)
        elif step.kind == "sellReserve":
            self.sold_stages.add(step.stage)
            self.sale_check = ()
        else:
            self.sale_check = ()
        if step.kind == "gear":
            self.equipped.add((step.stage, step.key[0]))
        if step.kind == "cancelArmor":
            self.rejected += 1
        self.short_stage = (
            step.stage
            if step.kind == "fight" and step.key and step.key[0] == "short"
            else ""
        )
        if step.kind == "reviewTeam":
            self.reviewed.add(self.stage)
            self.visited.discard(self.stage)
        if step.kind == "fight":
            self.rejected = 0
        if step.stage:
            self.stage = step.stage
        if step.kind == "hide":
            self.visited.add(step.stage)
        if step.kind == "recruit":
            self.purchases += 1
            self.bought.add((step.stage, step.key[1]))
        if step.kind in ("refresh", "freeRefresh"):
            rolls = self.refreshes if step.kind == "refresh" else self.free_rolls
            rolls[step.stage] = rolls.get(step.stage, 0) + 1
            self.bought.clear()
        if step.kind == "xp":
            self.experience += 1
        if step.kind in ("victory", "loss"):
            self.battles.append(step.kind)
        if step.kind == "finish":
            if not self.outcome and step.key and step.key[0] == "boss":
                self.battles.append(step.key[1])
            if step.key and step.key[0] == "rating":
                self.grade = step.key[1]
            if step.key and step.key[0] == "stats":
                self.grade = step.key[1] or self.grade
                self.points = step.key[2]
            if step.key and step.key[0] in ("stats", "rewards"):
                self.stats_seen = True
                self.outcome = step.label
                if step.key[0] == "rewards":
                    self.grade = step.key[1] or self.grade
                    self.materials, self.ascension = step.key[2:]
            else:
                self.outcome = self.outcome or step.label
        if step.kind == "deploy":
            # A unit left the bench. Drops blocked by a full bench can fit now.
            self.moves = {
                move for move in self.moves if move[:2] != (step.stage, "loot")
            }
        if step.end:
            self.moves.add((step.stage, step.kind, (step.x, step.y), step.end))


def number(im, box):
    t = read_text(im, box, 0.86)
    if re.fullmatch(r"[0-9]{1,3}", t):
        return int(t)


PALETTE = np.array(
    [[128, 131, 148], [44, 130, 121], [89, 112, 226], [143, 109, 248], [209, 170, 79]]
)


def cost(im, x, y):
    # March7thAssistant card_cost, scaled to the two different Android card sizes.
    hits = []
    for offset in (-30, 19):
        strip = np.median(im[y - 2 : y + 3, x + offset : x + offset + 11], axis=1)
        hits.append(abs(strip[:, None] - PALETTE).sum(axis=2) <= 52)
    counts = (hits[0] & hits[1]).sum(axis=0)
    if max(counts) >= 2 and (counts == max(counts)).sum() == 1:
        return int(counts.argmax()) + 1


def same(im, source, target):
    if source.unit.cost and target.unit.cost and source.unit.cost != target.unit.cost:
        return False
    x, y = source.point
    u, v = target.point
    crop = im[y - 24 : y + 24, x - 24 : x + 24]
    area = im[v - 39 : v + 39, u - 39 : u + 39]
    return any(
        cv2.matchTemplate(area, cv2.resize(crop, (n, n)), cv2.TM_CCOEFF_NORMED).max()
        > 0.72
        for n in (42, 44, 40)
    )


def swappable(im, x, y):
    # Only a single orange star. Avoid blue stars, equipped cards and Plot Armor.
    p = im[y + 18 : y + 35, x - 24 : x + 24].astype(int)
    mask = (p[:, :, 0] > 224) & (p[:, :, 1] > 166) & (p[:, :, 0] - p[:, :, 2] > 44)
    stars = np.flatnonzero(mask.sum(axis=0) >= 3)
    if not (3 <= len(stars) <= 8 and stars[-1] - stars[0] < 9):
        return False
    if im[y - 64 : y - 42, x - 12 : x + 12, 1].max() > 215:
        return False
    corner = im[y - 44 : y - 26, x - 39 : x - 23].astype(int)
    if (
        np.count_nonzero(
            (corner[:, :, 0] - corner[:, :, 2] > 65) & (corner[:, :, 0] > 150)
        )
        > 5
    ):
        return False
    below = im[y + 44 : y + 69, x - 40 : x + 40]
    return cv2.cvtColor(below, cv2.COLOR_RGB2GRAY).std() < 12


def character_badge(im, x):
    # A character has white row indicators on a black badge. Items can glow
    # in both sample windows without having the surrounding badge.
    badge = im[549:575, x + 20 : x + 40]
    return (badge.max(axis=2) < 60).mean() > 0.25 and badge.std() > 55


def slots_for(im):
    slots = []
    for zone, count, left, delta, y in (
        ("front", 4, 489, 100, 265),
        ("back", 6, 390, 100, 449),
        ("bench", 9, 205, 104, 598),
    ):
        for i in range(count):
            x = left + delta * i
            busy = bool(im[y - 34 : y + 34, x - 34 : x + 34].std() > 40)
            unit = None
            if busy and (zone != "bench" or character_badge(im, x)):
                front, back = zone == "front", zone == "back"
                if zone == "bench":
                    front = bool(im[554:560, x + 26 : x + 36].mean() > 130)
                    back = bool(im[564:570, x + 26 : x + 36].mean() > 130)
                unit = Unit(
                    zone + str(i),
                    front,
                    back,
                    cost=cost(im, x, y + (46 if zone == "bench" else 38)),
                    equipment=0 if zone != "bench" and swappable(im, x, y) else None,
                )
            slot = Slot(zone, i, (x, y), busy, unit)
            if zone == "bench" and unit:
                for other in slots[:10]:
                    if other.unit and same(im, slot, other):
                        slot = replace(slot, unit=replace(unit, name=other.unit.name))
                        break
            slots.append(slot)
    return tuple(slots)


class CurrencyView:
    @cached_property
    def roster(self):
        if self.field:
            return Roster.read(self.rgb, self.field)

    @cached_property
    def store_team(self):
        if self.shop_board:
            return Roster.read(self.rgb, self.shop_board, shop=True)

    @cached_property
    def field(self):
        im = self.rgb
        stage = read_text(im, (316, 30, 370, 63))
        amounts = read_text(
            im, (564, 135, 733, 189) if self.has("maxLevel") else (589, 135, 694, 189)
        )
        if self.has("maxLevel") and not re.fullmatch(r"[0-9]{1,2}/10", amounts):
            amounts = read_text(im, (584, 135, 733, 189))
        if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage) or not re.fullmatch(
            r"\d{1,2}/\d{1,2}", amounts
        ):
            return
        used, cap = map(int, amounts.split("/"))
        if not 0 <= used <= cap <= 10:
            return
        slots = slots_for(im)
        if sum(s.occupied for s in slots[:10]) != used:
            return
        gold = number(im, (1195, 580, 1242, 620))
        lv = read_text(im, (43, 584, 122, 614), 0.83) or read_text(
            im, (48, 584, 119, 615), 0.80
        )
        level = int(lv[3:]) if re.fullmatch(r"Lv\.\d{1,2}", lv) else None
        xp = None
        for box in (
            (60, 612, 126, 644),
            (66, 611, 128, 639),
            (62, 611, 116, 639),
            (54, 611, 112, 641),
            (58, 611, 112, 641),
            (54, 611, 119, 641),
        ):
            raw = read_text(im, box, 0.85)
            if re.fullmatch(r"\d{1,3}/\d{1,3}", raw):
                cur, total = map(int, raw.split("/"))
                if 0 <= cur < total <= 200:
                    xp = cur, total
                    break
        return Board(
            stage, gold, number(im, (911, 30, 963, 65)), used, cap, level, xp, slots
        )

    @cached_property
    def tray_right(self):
        # The equipment grid grows LEFT as rewards accumulate. Find its
        # long vertical separators before looking for circular drops.
        band = cv2.cvtColor(self.rgb[158:281], cv2.COLOR_RGB2GRAY).astype(np.int16)
        borders = (np.abs(band[:, 4:] - band[:, :-4]) > 46).sum(0)
        edge = 1058
        for center in (1184, 1119, 1054, 989, 924, 859):
            if borders[center - 7 : center + 7].max() < 70:
                break
            edge = min(edge, center - 3)
        return edge

    @cached_property
    def drops(self):
        # Only the tray between the lineup and equipment, never the bench.
        tray = self.rgb[68:306, 834:1102]
        gray = cv2.cvtColor(tray, cv2.COLOR_RGB2GRAY)
        circles = cv2.HoughCircles(
            gray,
            cv2.HOUGH_GRADIENT,
            1,
            21,
            param1=65,
            param2=16,
            minRadius=10,
            maxRadius=32,
        )
        points = []
        if circles is None:
            return points
        for x, y, r in np.rint(circles[0]).astype(int):
            if not (12 <= x <= 224 and 15 <= y <= 222 and x + 834 < self.tray_right):
                continue
            red, green, blue = tray[y - 6 : y + 6, x - 6 : x + 6].mean(axis=(0, 1))
            if (
                red < 120
                and green > 71
                and blue > 226
                and 16 <= r <= 26
                or red > 180
                and green > 118
                and blue < 150
                and r >= 23
                or 100 < red < 185
                and abs(red - green) < 20
                and 140 < blue < 217
                and r <= 17
            ):
                points.append((int(x + 834), int(y + 68)))
        return points

    @cached_property
    def overflowing(self):
        red, green, blue = self.rgb[143:185, 550:690].astype(int).transpose(2, 0, 1)
        return (
            self.has("fullBench", "prep")
            and ((red > 195) & (red - green > 75) & (red - blue > 65)).mean() > 0.035
        )

    @cached_property
    def xp_price(self):
        if self.has("price4") or self.has("priceAlt"):
            return 4
        if self.has("exp") or self.has("expTop"):
            price = number(self.rgb, (89, 650, 117, 678))
            if price in (1, 2, 3, 4) and price == number(self.rgb, (94, 650, 124, 679)):
                return price

    def buy_xp(self, b):
        return Move(
            f"{b.stage} · опыт {b.exp[0]}/{b.exp[1]} · {b.gold} мон.",
            82,
            569,
            kind="xp",
            stage=b.stage,
            key=(b.level, b.gold, b.exp),
            price=self.xp_price,
        )

    def reserve_action(self, m):
        if not self.overflowing:
            return
        stage = read_text(self.rgb, (316, 30, 370, 63))
        if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
            return
        if m.sale_check:
            if stage in m.sold_stages:
                return
            if m.sale_check[0] != stage or not self.has(
                "benchSell", "singleStar", "detailCoin", "emptyGear"
            ):
                return
            portrait = np.frombuffer(m.sale_check[2], dtype=np.uint8).reshape(88, 82, 3)
            detail = self.rgb[49:130, 846:922]
            if (
                max(
                    cv2.matchTemplate(
                        detail,
                        cv2.resize(portrait, (n, n + 4), interpolation=cv2.INTER_AREA),
                        cv2.TM_CCOEFF_NORMED,
                    ).max()
                    for n in range(49, 70, 2)
                )
                < 0.76
                # Trial labels obscure the top of a portrait in the details panel.
                and max(
                    cv2.matchTemplate(
                        detail[18:],
                        cv2.resize(portrait, (n, n + 4), interpolation=cv2.INTER_AREA)[
                            19:-3, 4:-4
                        ],
                        cv2.TM_CCOEFF_NORMED,
                    ).max()
                    for n in range(49, 70, 2)
                )
                < 0.90
            ):
                return
            price = number(self.rgb, (1206, 46, 1236, 87))
            if (
                price in (1, 2)
                and read_text(self.rgb, (1053, 641, 1093, 672)) == f"+{price}"
                and read_text(self.rgb, (1120, 637, 1190, 675)) == "Sell"
            ):
                return Move(
                    f"{stage} · продажа запасной карты за {price}",
                    1152,
                    655,
                    kind="sellReserve",
                    stage=stage,
                    key=(*m.sale_check[:2], price),
                    balance=m.sale_check[3] if len(m.sale_check) > 3 else None,
                )
            return
        b = self.field
        if not self.has("battle", "store", "overflow") or not b or b.stage != stage:
            return
        # A level-up creates a vacancy without clearing the overflow warning.
        # Resolve vacancies before considering any sale, including after a sale.
        if b.used < b.capacity:
            return self.deployment(m, overflow=True)
        if (
            b.has_bench_space
            or b.level is None
            or (b.level < 10 and (not b.exp or b.gold is None))
        ):
            return
        # A forced overflow has priority over the ordinary interest reserve.
        if (
            b.level == b.capacity
            and b.level < 10
            and b.exp
            and b.gold is not None
            and self.xp_price
            and 0 < b.purchases_to_level * self.xp_price <= b.gold
        ):
            return self.buy_xp(b)
        if stage in m.sold_stages:
            return
        # Prefer a spare without a deployed copy. Never drag a card to sell.
        candidates = []
        for slot in self.field.slots[10:]:
            x = slot.point[0]
            if not slot.unit or not (slot.unit.front or slot.unit.back):
                continue
            red, green, blue = self.rgb[642:647, x - 35 : x - 20].mean(axis=(0, 1))
            if not (green > red + 10 and green >= blue and blue < 145):
                continue
            r, g, b = self.rgb[623:644, x - 24 : x + 24].astype(int).transpose(2, 0, 1)
            stars = np.flatnonzero(((r > 224) & (g > 166) & (r - b > 44)).sum(0) >= 3)
            if not (
                3 <= len(stars) <= 8
                and stars[-1] - stars[0] < 9
                and self.rgb[654:675, x - 20 : x + 20].std(axis=(0, 1)).max() < 14
            ):
                continue
            if self.roster.protected(slot):
                continue
            candidates.append((not slot.unit.name.startswith("bench"), x))
        if candidates:
            _, x = min(candidates)
            return Move(
                f"{stage} · проверяю карту в запасе",
                x,
                598,
                kind="inspectReserve",
                stage=stage,
                balance=self.field.gold,
                portrait=self.rgb[552:640, x - 41 : x + 41].tobytes(),
            )

    @cached_property
    def box_choice(self):
        if not self.has("boxSelect", "boxDetails"):
            return
        if (
            normalized(read_text(self.rgb, (580, 12, 811, 48), 0.93))
            != "basicweaponbox"
        ):
            return
        if (
            read_text(self.rgb, (612, 47, 784, 80), 0.94).replace(" ", "").lower()
            != "pleaseselect1"
        ):
            return
        # A free pick only. Never click View Details, rerolls or inventory.
        choices = []
        for x in (334, 576, 817, 1060):
            r, g, b = self.rgb[244:278, x - 96 : x + 96].mean(axis=(0, 1))
            if (
                g - r < 24
                or b - r < 30
                or self.rgb[135:204, x - 33 : x + 33].std() < 26
            ):
                return
            name = read_text(self.rgb, (x - 109, 239, x + 109, 281), 0.84)
            label = normalized(name)
            if len(label) < 3:
                continue
            order = (
                "luckystar",
                "photoncell",
                "rollerskates",
                "starfaringboots",
                "foldingknife",
                "peacepistol",
                "floweroflife",
            )
            choices.append(
                (order.index(label) if label in order else len(order), x, label)
            )
        if choices:
            _, x, label = min(choices)
            return Move(
                "Награда · Basic Weapon Box · карта " + str((x - 334) // 240 + 1),
                x,
                172,
                kind="boxChoice",
                key=(label,),
            )

    def box_action(self, m):
        # March7thAssistant _settled_box/_open_box: restrict to the bench
        # and re-check both label and thumbnail before holding the button.
        b = self.field
        if (
            not b
            or b.has_bench_space
            or not self.drops
            or b.stage in m.sold_stages
            or self.overflowing
        ):
            return
        for slot in b.slots[10:]:
            x = slot.point[0]
            if not slot.occupied or (b.stage, x) in m.boxes:
                continue
            red, green, blue = self.rgb[624:644, x - 38 : x + 38].mean(axis=(0, 1))
            if green - red < 60 or green < 175 or blue < 215:
                continue
            if read_text(self.rgb, (x - 44, 613, x + 44, 650), 0.94) == "Activate":
                return Move(
                    f"{b.stage} · открываю награду в запасе · место {slot.index + 1}",
                    x,
                    632,
                    kind="box",
                    stage=b.stage,
                    portrait=self.rgb[553:609, x - 34 : x + 34].tobytes(),
                )

    def collect_drops(self, m):
        if not self.field:
            return
        stage = self.field.stage
        if stage in m.sold_stages or not self.field.has_bench_space:
            return
        # Follow visible orbs, with at most two sweeps per cluster. Never
        # touch the equipment column or the reserve row.
        done = [start[1] for st, k, start, _ in m.moves if st == stage and k == "loot"]
        if len(done) >= 12:
            return
        right = min(1048, self.tray_right - 6)
        if right < 861:
            return
        for attempt in (0, 1):
            for y in sorted({int(y) for _, y in self.drops}):
                near = [row for row in done if abs(row - y) <= 18]
                if len(near) != attempt:
                    continue
                row = max(82, min(292, round(y / 8) * 8))
                if near:
                    row = near[0] + (8 if near[0] < 282 else -8)
                if row in done:
                    continue
                return Move(
                    f"{stage} · собираю сферы",
                    845,
                    row,
                    (right, row),
                    0.52,
                    kind="loot",
                    stage=stage,
                )

    def deployment_inputs(self, m):
        b = self.field
        stage = b.stage
        copies = {
            s: t
            for s in b.slots[10:]
            for t in b.field
            if s.unit and s.unit.name == t.unit.name
        }
        for src in b.slots[10:]:
            if src.unit and (name := self.roster.name(src)):
                for dest in b.field:
                    if self.roster.name(dest) == name:
                        copies[src] = dest
                        break
        skipped = {
            (start, "front" if end[1] == 265 else "back")
            for st, k, start, end in m.moves
            if k == "deploy" and st == stage
        }
        return copies, skipped

    def deployment(self, m, overflow=False):
        b = self.field
        stage = b.stage
        copies, skipped = self.deployment_inputs(m)
        if overflow and self.rgb[435:505, 974:1032].std() > 50:
            # Read the two row markers on the extra card beside the back row.
            badge = self.rgb[436:454, 1021:1031]
            front = self.rgb[441:445, 1023:1027].mean() > 190
            back = self.rgb[448:451, 1023:1027].mean() > 190 or self.has("pendingRear")
            if (badge.max(axis=2) < 65).mean() > 0.2:
                for zone, allowed in (("back", back), ("front", front)):
                    if (
                        not allowed
                        or (zone == "back" and not b.front_count)
                        or ((1003, 471), zone) in skipped
                    ):
                        continue
                    dest = next(
                        (
                            t
                            for t in b.slots[:10]
                            if t.zone == zone and not t.occupied and not t.blocked
                        ),
                        None,
                    )
                    if dest:
                        return Move(
                            f"{stage} · переношу лишнюю карту ({b.used}/{b.capacity})",
                            1003,
                            471,
                            dest.point,
                            kind="deploy",
                            stage=stage,
                            key=(b.used, b.capacity),
                        )
        # If the extra card is incompatible, try freeing a bench slot instead.
        if (
            b.used < b.capacity
            and (
                move := self.roster.placement(copies, skipped)
                or default_deployment(b, copies, skipped, overflow=overflow)
            )
            and not move[1].occupied
        ):
            src, dest = move
            return Move(
                f"{stage} · выставляю {self.roster.name(src) or 'героя'} ({b.used}/{b.capacity} до хода)",
                *src.point,
                dest.point,
                kind="deploy",
                stage=stage,
                key=(b.used, b.capacity),
            )

    def board(self, m):
        b = self.field
        if not b:
            return
        stage = b.stage
        if loot := self.collect_drops(m):
            return loot
        if b.used < b.capacity and (move := self.deployment(m)):
            return move
        copies, skipped = self.deployment_inputs(m)
        if (
            b.level == b.capacity
            and b.exp
            and self.xp_price
            and (
                should_buy_exp(b, 4)
                or (
                    self.xp_price < 4
                    and b.level < 10
                    and b.front_count
                    and b.used == b.capacity
                    and b.gold is not None
                    and 0
                    < b.purchases_to_level * self.xp_price
                    <= b.gold - interest_tier(b.gold)
                )
            )
        ):
            return self.buy_xp(b)
        if (
            stage not in m.visited
            and b.has_bench_space
            and b.gold
            and (b.used < b.capacity or b.gold >= 10)
        ):
            return Move(
                stage + " · открыть магазин", 1194, 643, kind="shop", stage=stage
            )
        replaced = {
            (start, end)
            for st, k, start, end in m.moves
            if k == "upgrade" and st == stage
        }
        if len(replaced) < 3 and (lead := self.roster.lead_swap(replaced)):
            src, dest = lead
            return Move(
                f"{stage} · в передний ряд · {self.roster.name(dest)} → {self.roster.focus}",
                *src.point,
                dest.point,
                kind="upgrade",
                stage=stage,
                key=(self.roster.focus,),
            )
        if len(replaced) < 3 and (
            swap := default_deployment(b, copies, skipped, replaced=replaced)
        ):
            src, dest = swap
            if (
                dest.unit
                and src.unit.cost
                and dest.unit.cost
                and src.unit.cost >= dest.unit.cost + 2
                and not self.roster.protected(dest)
                and (
                    not self.roster.lineup
                    or self.roster.rank(src, dest.zone)
                    >= self.roster.rank(dest, dest.zone)
                )
            ):
                return Move(
                    f"{stage} · усиление {dest.unit.cost} → {src.unit.cost}",
                    *src.point,
                    dest.point,
                    kind="upgrade",
                    stage=stage,
                )
        # Replace a weak card before assigning it gear. Gear can lock a slot.
        for key, y, label in (
            ("cell", 192, "Photon Cell"),
            ("star", 192, "Lucky Star"),
            ("boots", 189, "Roller Skates"),
            ("speedBoot", 189, "Starfaring Boots"),
            ("star2", 252, "Lucky Star"),
        ):
            if self.has(key) and (stage, key) not in m.equipped:
                for i in sorted(
                    (1, 2, 3, 0),
                    key=lambda i: self.roster.gear_rank(b.slots[i]),
                    reverse=True,
                ):
                    dest = b.slots[i]
                    if (
                        dest.occupied
                        and (stage, "gear", (1216, y), dest.point) not in m.moves
                    ):
                        return Move(
                            (f"{stage} · " if stage else "")
                            + label
                            + (
                                f" → {name}" if (name := self.roster.name(dest)) else ""
                            ),
                            1216,
                            y,
                            dest.point,
                            kind="gear",
                            stage=stage,
                            key=(key,),
                        )
        if b.front_count:
            return Move(
                stage + " · начать бой",
                1193,
                479,
                kind="fight",
                stage=stage,
                key=("short", b.used, b.capacity) if b.used < b.capacity else (),
            )

    def currency_combat(self):
        return self.has("rewardCross", "rewardHeart") or (
            self.has("cwHealth") and (self.has("cwCross") or self.has("bossCross"))
        )

    @cached_property
    def settlement(self):
        if self.currency_combat() or self.page == FIGHT or self.has("proceed"):
            return
        buttons = list(result_buttons(self.rgb))
        if not buttons:
            return
        for box in (
            (345, 67, 935, 132),
            (305, 105, 975, 176),
            (296, 133, 982, 193),
            (260, 85, 750, 150),
        ):
            title = normalized(read_text(self.rgb, box, 0.82))
            if title in FINAL_TITLES:
                return title, buttons
        return "", buttons

    @cached_property
    def mentor_cards(self):
        cards = []
        centers, dy = card_row(self.rgb, (293, 527, 761, 995), 109, 223, 194)
        for x in centers:
            # Require the top and bottom edges of a full card and a portrait.
            def edge(y, x=x):
                return (
                    self.rgb[y + dy - 5 : y + dy + 6, x - 85 : x + 85]
                    .mean(axis=(1, 2))
                    .max()
                )

            if (
                edge(110) < 165
                or edge(301) < 165
                or self.rgb[143 + dy : 239 + dy, x - 42 : x + 42].std() < 35
            ):
                continue
            r, g, b = (
                self.rgb[217 + dy : 235 + dy, x - 34 : x + 34]
                .astype(int)
                .transpose(2, 0, 1)
            )
            gold = ((r > 234) & (g > 166) & (r - b > 58)).astype("uint8")
            stats = cv2.connectedComponentsWithStats(gold)[2][1:]
            stars = sum(
                1
                for _, _, width, height, n in stats
                if 4 <= width <= 13 and 5 <= height <= 14 and n >= 14
            )
            cards.append((stars, x, edge(301) > 235))
        return cards

    @cached_property
    def garden_choice(self):
        # Only scan the three free cards, never the adjacent Refresh control.
        waiting = self.has("gardenWait")
        confirm = self.has("gardenConfirm") and self.light(965, 482)
        if waiting == confirm:
            return
        cards = []
        centers, dy = card_row(self.rgb, (371, 711, 1051), 135, 321, 163)
        for x in centers:
            top = self.rgb[131 + dy : 136 + dy, x - 146 : x + 146].mean()
            bottom = (
                self.rgb[334 + dy : 342 + dy, x - 145 : x + 145].mean(axis=(1, 2)).max()
            )
            if (
                top < 65
                or bottom < 95
                or self.rgb[145 + dy : 191 + dy, x - 42 : x + 42].std() < 35
            ):
                return
            text = read_text(
                self.rgb, (x - 157, 235 + dy, x + 154, 267 + dy), 0.87
            ).lower()
            priority, label = 1, "химера"
            if "letthechimerawork" in text or (x == 1051 and self.has("gardenGold")):
                priority, label = 6, "монеты"
            elif "spdamplification" in text:
                priority, label = 5, "скорость"
            elif "initialenergy" in text:
                priority, label = 4, "начальная энергия"
            elif "luckystrike" in text:
                priority, label = 3, "удачный удар"
            elif "healing" in text:
                priority, label = 2, "лечение"
            cards.append((priority, x, label, bottom > 210))
        _, x, label, _ = max(cards, key=lambda c: c[0])
        selected = [pos for _, pos, _, lit in cards if lit]
        if waiting and not selected:
            return Move(
                f"Сад зверей · {label} · карта {centers.index(x) + 1}",
                x,
                209 + dy,
                kind="chimera",
            )
        if confirm and selected == [x]:
            return Move(
                f"Сад зверей · подтверждаю · {label}",
                1081,
                482,
                kind="chimeraConfirm",
                key=(x,),
            )

    def mentor(self):
        if not self.has("apprentice", "shifu") or not self.mentor_cards:
            return
        selected = [x for _, x, lit in self.mentor_cards if lit]
        if self.has("needShifu") and not selected and not self.has("confirmShifu"):
            _, x, _ = max(self.mentor_cards, key=lambda card: card[0])
            return Move("Наставник · выбор персонажа", x, 190, kind="mentor")
        if (
            len(selected) == 1
            and self.has("bondActive", "confirmShifu")
            and not self.has("needShifu")
            and self.light(965, 430)
        ):
            return Move(
                "Наставник · подтверждаю выбор",
                1082,
                428,
                kind="mentorConfirm",
                key=tuple(selected),
            )

    def currency(self, opening, m, resume=False):
        h = self.has
        exp = h("exp") or h("expTop") or h("price4") or h("priceAlt") or h("maxLevel")
        if h("cwname", "cwstart") and self.rgb[648, 853, 2] > 130:
            return (
                Move(m.outcome or "Валютные войны открыты")
                if opening or m.active or resume
                else Move("Выбор формата", 1004, 647)
            )
        if opening:
            return
        if (
            not m.outcome
            and h("finalize", "challengeBar")
            and (h("won") or h("lost"))
            and self.light(505, 653)
        ):
            stage = read_text(self.rgb, (420, 129, 475, 166))
            if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
                stage = m.stage
            hp = number(self.rgb, (595, 494, 673, 557))
            winner = h("won")
            title = "Матч завершён · ожидаются итоги"
            return Move(
                title + (f" · {hp} HP" if hp is not None else ""),
                640,
                655,
                kind="finish",
                stage=stage,
                key=("boss", "victory" if winner else "loss"),
            )
        if not m.grade and h("battleRating", "ratingNext") and self.light(517, 655):
            title = normalized(read_text(self.rgb, (345, 67, 935, 132), 0.85))
            if title not in FINAL_TITLES and not m.outcome:
                return
            grade = read_text(self.rgb, (566, 289, 713, 470), 0.9)
            if not re.fullmatch("SSS|SS|[SABCD]", grade):
                grade = ""
            hp = number(self.rgb, (679, 142, 723, 174))
            label = m.outcome or (
                FINAL_TITLES[title] + (f" · {hp} HP" if hp is not None else "")
            )
            return Move(
                label, 640, 655, kind="finish", stage=m.stage, key=("rating", grade)
            )
        if (
            not m.stats_seen
            and h(
                "resultsOver",
                "resultsIron",
                "outcomeLineup",
                "resultsNext",
            )
            and self.light(508, 656)
        ):
            title = normalized(read_text(self.rgb, (219, 73, 326, 115), 0.85))
            if title not in FINAL_TITLES and not m.outcome:
                return
            grade = read_text(self.rgb, (221, 153, 329, 281), 0.90)
            if not re.fullmatch("SSS|SS|[SABCD]", grade):
                grade = ""
            hp = number(self.rgb, (1144, 58, 1184, 98))
            stage = read_text(self.rgb, (480, 58, 530, 97))
            if not re.fullmatch("[1-4]-[0-9]{1,2}", stage):
                stage = m.stage
            label = (
                FINAL_TITLES[title] + (f" · {hp} HP" if hp is not None else "")
                if title in FINAL_TITLES
                else m.outcome
            )
            if not h("scoreLabel"):
                if (
                    normalized(read_text(self.rgb, (88, 451, 333, 500)))
                    != "materialsobtained"
                    or normalized(read_text(self.rgb, (87, 501, 326, 549)))
                    != "ascensionpoints"
                    or read_text(self.rgb, (601, 642, 679, 676)) != "Next"
                ):
                    return

                def amount(box):
                    val = read_text(self.rgb, box, 0.94)
                    return val if re.fullmatch(r"[0-9]{1,6}", val) else ""

                return Move(
                    label,
                    640,
                    657,
                    kind="finish",
                    stage=stage,
                    key=(
                        "rewards",
                        grade,
                        amount((400, 456, 461, 497)),
                        amount((394, 502, 463, 550)),
                    ),
                )
            points = read_text(self.rgb, (370, 454, 462, 502), 0.9)
            if not re.fullmatch("[0-9]{1,6}", points):
                points = ""
            return Move(
                label,
                640,
                657,
                kind="finish",
                stage=stage,
                key=("stats", grade, points),
            )
        if m.outcome:
            if h("standard", "over") or h("enter", "hurry"):
                return Move(m.outcome)
            if self.settlement:
                return result_action(*self.settlement, m)
            return
        if (
            self.page == FIGHT
            and self.currency_combat()
            and h("cwPause", "autoGrey")
            and self.auto is False
            and self.has("cwSpeed")
            and self.rgb[31:49, 1133:1163, 0].max() < 196
        ):
            return Move("Включаю автобой", 1148, 40, kind="auto")
        if h("boxSelect") or h("boxDetails"):
            return self.box_choice
        if h("shortTeam") or h("proceedShort"):
            if (
                not h("shortTeam", "proceedShort", "shortCancel", "shortConfirm")
                or not self.light(520, 470)
                or not self.light(870, 470)
            ):
                return
            if m.short_stage and m.short_stage == m.stage and m.stage in m.reviewed:
                return Move(
                    "Свободное место · продолжаю доступным составом",
                    814,
                    470,
                    kind="shortConfirm",
                    stage=m.stage,
                )
            return Move(
                "Проверяю неполный отряд", 466, 470, kind="reviewTeam", stage=m.stage
            )
        if self.overflowing or h("benchSell"):
            return self.reserve_action(m)
        if h("apprentice") or h("shifu"):
            return self.mentor()
        if h("garden", "chimera"):
            return self.garden_choice
        if h("progress"):
            if m.active or not h("hurry", "resume") or not self.light(1188, 640):
                return
            if not (h("blackiron") or h("ironBoss")):
                return
            box = (1034, 544, 1083, 578) if h("ironBoss") else (998, 543, 1058, 578)
            stage = read_text(self.rgb, box)
            if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
                stage = ""
            return Move(
                "Продолжаю матч A0" + (" · " + stage if stage else ""),
                1092,
                638,
                kind="resume",
                stage=stage,
            )
        if m.active and (
            h("standard", "over") or h("enter", "hurry") or h("rank", "match", "speed")
        ):
            return Move(m.outcome or "Возврат в меню режима")
        if (
            resume
            and not m.active
            and (
                h("standard", "over")
                or h("enter", "hurry")
                or h("rank", "match", "speed")
            )
        ):
            return Move("Нет активного матча A0. Для нового матча нажмите «Начать».")
        if h("standard", "over"):
            return Move("Ускоренный формат", 214, 336)
        if h("enter", "hurry"):
            return Move("Список сложностей", 1044, 635, anchor="enter")
        if h("rank", "match", "speed"):
            if h("iron", "one", "bottom"):
                return Move("Overclock Gambit · A0 · 1", 1081, 645, kind="begin")
            if not h("one", "iron"):
                return Move("Снижаю сложность", 261, 505, (258, 143), 0.25)
        if h("dance"):
            if h("pairL", "pairR"):
                if not h("danceL"):
                    return Move("Танец · первый участник", 612, 200)
                if not h("danceR"):
                    return Move("Танец · второй участник", 810, 201)
                if h("danceOK") and self.light(1010, 461):
                    return Move("Танец · подтвердить пару", 1082, 462)
            return
        if h("escape", "continue1"):
            return Move("Событие матча", 637, 496)
        if h("prep", "store") and self.rgb[623:632, 1203:1215].mean() < 185:
            # Rejoining the boss locks the shop and lineup. Only Battle is usable.
            if (
                h("bossNode", "battle")
                and self.field
                and self.field.stage
                and self.bright_weekly(1193, 479)
                and self.field.used == self.field.capacity
                and self.field.front_count
            ):
                return Move(
                    f"{self.field.stage} · начать бой",
                    1193,
                    479,
                    kind="fight",
                    stage=self.field.stage,
                )
            return
        if (
            exp
            and h("prep", "store")
            and (h("battle") or h("battleBlue") or h("choose") or h("breaktime"))
            and (box := self.box_action(m))
        ):
            return box
        if (
            exp
            and h("prep", "store")
            and (h("choose") or h("breaktime"))
            and (loot := self.collect_drops(m))
        ):
            return loot
        if exp and h("prep", "store", "choose") and self.field:
            return Move("Выбор главного героя", 1193, 479)
        if h("replaceArmor", "cancelArmor") and self.light(373, 470):
            return Move("Сохраняю прежнюю броню", 468, 469, kind="cancelArmor")
        if h("armor", "absent"):
            return Move("Сюжетная броня", 185, 299)
        if h("armor", "missing") or (
            h("armor", "apply")
            and m.rejected
            and not any(
                k == "armor" + str(m.rejected) and st == m.stage
                for st, k, _, _ in m.moves
            )
        ):
            for x in (603, 674, 746, 532)[m.rejected :]:
                if self.rgb[402:455, x - 24 : x + 24].std() > 43:
                    return Move(
                        "Назначаю главного героя",
                        x,
                        427,
                        (640, 306),
                        kind="armor" + str(m.rejected),
                        stage=m.stage,
                    )
            return
        if h("armor", "apply") and self.light(718, 655):
            return Move("Подтверждаю героя", 637, 654)
        if h("enemy", "foe"):
            return Move("Сведения о боссе", 640, 572, anchor="foe")
        if exp and h("prep", "store", "breaktime") and self.field:
            return Move("Чайная пауза", 1192, 480)
        if h("tea", "jostle"):
            return Move("Отдых команды", 1050, 605)
        if h("enjoy", "restore"):
            return Move("Восстановление HP", 850, 301)
        if h("enjoy", "restored", "restok"):
            return Move("Подтверждаю лечение", 1140, 310)
        if h("hat", "activate"):
            return Move("Завершаю чаепитие", 640, 656)
        if h("boss", "next"):
            return Move("Состав противников", 1005, 656, anchor="next")
        if h("keep") and (
            h("plane") or h("plane2") or h("planeNext", "planeRight") or h("planeMid")
        ):
            return Move("Переход между планами", 637, 655, anchor="keep")
        if h("invest", "icons"):
            if h("accept") and self.light(866, 654):
                return Move("Применяю условия", 775, 658)
            choices = []
            for x in (256, 640, 1024):
                title = read_text(self.rgb, (x - 155, 239, x + 155, 271), 0.74).lower()
                text = read_text(self.rgb, (x - 155, 270, x + 155, 302), 0.74).lower()
                if not title or re.search(
                    "sell|discard|sacrifice|lose|remove", title + text
                ):
                    continue
                score = (
                    5
                    if "indexfund" in title or "startwith" in text
                    else 3
                    if "budget" in title or "equipment" in text
                    else 1
                )
                choices.append((score, x))
            if choices:
                return Move("Выбор условий", max(choices)[1], 188)
            return
        if (
            h("strategy", "refresh")
            or h("strategy2", "confirm")
            or h("strategy2", "refresh2")
        ):
            if h("confirm") and self.light(720, 657):
                return Move("Применяю стратегию", 640, 654)
            choices = []
            for x in (268, 640, 1012):
                y = 342 if h("strategy2") else 375
                name = read_text(self.rgb, (x - 143, y, x + 143, y + 29), 0.72).lower()
                desc = read_text(
                    self.rgb, (x - 143, y + 31, x + 143, y + 62), 0.72
                ).lower()
                if len(name + desc) < 6 or re.search(
                    "layoff|sell|lose|remove|discard|transform|randomiz|sacrifice",
                    name + desc,
                ):
                    continue
                choices.append(
                    (
                        6
                        if re.search("justintime|threesandfives|luckystar", name)
                        else 3
                        if re.search(
                            "emblem|lucky|talentpool|equipment|goldcoin", name + desc
                        )
                        else 1
                        if re.search("gain|obtain", desc)
                        else 0,
                        -x,
                    )
                )
            if choices:
                return Move("Выбор стратегии", -max(choices)[1], 225)
            return
        if h("supply", "take") and self.light(1158, 658):
            return Move("Получаю снабжение", 1095, 654)
        if h("supply", "pick"):
            # Android supply shares the same rarity colours as bench portraits.
            choices = []
            for x in (149, 394, 640, 886, 1131):
                band = np.median(self.rgb[371:387, x + 32 : x + 78], axis=(0, 1))
                distance = abs(PALETTE - band).sum(axis=1)
                if distance.min() < 65:
                    choices.append((int(distance.argmin()), x))
            if choices:
                return Move("Снабжение", max(choices)[1], 306)
            return
        if (h("won") or h("lost", "squad")) and h("proceed") and self.light(505, 653):
            stage = read_text(self.rgb, (550, 131, 605, 166))
            if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
                stage = read_text(self.rgb, (562, 131, 614, 166))
            if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
                stage = read_text(self.rgb, (410, 132, 461, 166))
            hp = number(
                self.rgb, (491, 314, 530, 345) if h("squad") else (509, 314, 560, 345)
            )
            label = "Победа" if h("won") else "Поражение"
            if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
                stage = m.stage
            return Move(
                (f"{stage} · " if stage else "")
                + label
                + (f" · {hp} HP" if hp is not None else ""),
                640,
                653,
                kind="victory" if h("won") else "loss",
                stage=stage,
            )
        if exp and h("hide") and self.shop_visible:
            return self.market(m)
        if exp and h("prep", "store") and (h("battle") or h("battleBlue")):
            return self.board(m)
        if self.settlement:
            return result_action(*self.settlement, m)

    @cached_property
    def free_refresh(self):
        if (
            self.has("hide")
            and self.shop_visible
            and read_text(self.rgb, (1122, 370, 1244, 406), 0.94)
            .replace(" ", "")
            .lower()
            == "freerefresh"
        ):
            count = number(self.rgb, (1170, 401, 1212, 453))
            return count if count is not None and 1 <= count <= 9 else 0

    @cached_property
    def shop_visible(self):
        # Refresh can show a free counter or a different price. Its label
        # must not gate access to the cards. Keep the old template fast path.
        if self.has("shop") and self.rgb[376:382, 1170:1208].mean() > 180:
            return True
        return (
            self.light_shop
            and read_text(self.rgb, (22, 13, 138, 41)) == "Preparation"
            and read_text(self.rgb, (37, 35, 113, 65)) == "Phase"
            and self.shop_board is not None
        )

    @cached_property
    def light_shop(self):
        return (
            self.rgb[641:670, 1163:1219].max() > 160
            and read_text(self.rgb, (1140, 635, 1230, 674)) == "Hide"
        )

    def paired(self, o):
        x = o.point[0]
        return self.rgb[32:35, x - 75 : x + 75].mean() > 85

    @cached_property
    def offers(self):
        result = []
        for i, x in enumerate(range(247, 1150, 224)):
            price = number(self.rgb, (x + 71, 219, x + 99, 254))
            if price not in range(1, 6):
                continue
            front, back = (
                bool(self.rgb[y : y + 7, x + 74 : x + 81].mean() > 180)
                for y in (48, 61)
            )
            if not (front or back):
                continue
            # A golden frame marks an owned pair ready to merge.
            rim = self.rgb[33:36, x - 75 : x + 75].mean(axis=(0, 1))
            upgrade = bool(rim[0] > 65 and rim[0] - rim[2] > 27)
            result.append(
                Offer(
                    offer_name(self.rgb, x) or str(i),
                    price,
                    (x, 121),
                    i,
                    front,
                    back,
                    2 if upgrade else 1,
                )
            )
        return result

    @cached_property
    def shop_board(self):
        stage = read_text(self.rgb, (50, 56, 105, 87))
        if not re.fullmatch(r"[1-4]-[0-9]{1,2}", stage):
            return
        lv = read_text(self.rgb, (43, 584, 122, 614), 0.82)
        level = int(lv[3:]) if re.fullmatch(r"Lv\.\d{1,2}", lv) else None
        slots = []
        for zone, count, left, y in (
            ("front", 4, 518, 329),
            ("back", 6, 440, 473),
            ("bench", 9, 205, 598),
        ):
            for i in range(count):
                x = left + (104 if zone == "bench" else 80) * i
                occupied = bool(self.rgb[y - 24 : y + 24, x - 24 : x + 24].std() > 36)
                card = None
                if occupied and zone == "bench" and character_badge(self.rgb, x):
                    card = Unit(
                        f"bench{i}",
                        bool(self.rgb[554:560, x + 26 : x + 36].mean() > 130),
                        bool(self.rgb[564:570, x + 26 : x + 36].mean() > 130),
                    )
                slots.append(Slot(zone, i, (x, y), occupied, card))
        return Board(
            stage,
            number(self.rgb, (1195, 580, 1242, 620)),
            None,
            sum(s.occupied for s in slots[:10]),
            level or 0,
            level,
            None,
            tuple(slots),
        )

    def market(self, m):
        b = self.shop_board
        if not b:
            return
        if b.gold and b.has_bench_space and b.level and b.stage not in m.visited:
            offers = tuple(
                o
                for o in self.offers
                if o.cost <= b.gold and (b.stage, o.column) not in m.bought
            )
            free = sum(not s.occupied for s in b.slots[10:])
            reason = ""
            pick = default_front_offer(b, offers)
            if (
                not pick
                and offers
                and not any(o.stars == 2 for o in offers)
                and (advice := self.store_team.buy(offers))
            ):
                pick, reason = advice
            if (
                not pick
                and b.used < b.capacity
                and not any(
                    s.occupied and character_badge(self.rgb, s.point[0])
                    for s in b.slots[10:]
                )
            ):
                compatible = [
                    o
                    for o in offers
                    if (o.back and b.used - b.front_count < 6)
                    or (o.front and b.front_count < 4)
                ]
                if compatible:
                    pick = min(compatible, key=lambda o: (o.cost, o.column))
            if not pick and offers:
                need = max(0, b.capacity - b.used) + int(b.level < 10 and b.gold >= 10)
                choices = [
                    o
                    for o in offers
                    if (o.stars == 2 and (o.cost > 1 or b.stage[0] < "3" or free >= 2))
                    or (free >= 3 and self.paired(o) and b.gold >= 8)
                    or (
                        free >= 3
                        and (
                            9 - free < need
                            or (
                                o.cost >= 4
                                and free >= 6
                                and (
                                    b.gold - o.cost >= interest_tier(b.gold)
                                    or (o.cost == 5 and b.stage[0] >= "3")
                                )
                            )
                        )
                        and (
                            o.back
                            or b.front_count < 4
                            or (o.cost == 5 and b.stage[0] >= "3")
                        )
                    )
                ]
                if choices:
                    pick = max(
                        choices, key=lambda o: (o.stars, self.paired(o), o.cost, o.back)
                    )
            if pick:
                return Move(
                    f"{b.stage} · {pick.name if pick.name in NAMES else 'карта ' + str(pick.column + 1)} за {pick.cost} · {b.gold} мон."
                    + (f" · {reason}" if reason else ""),
                    *pick.point,
                    kind="recruit",
                    stage=b.stage,
                    key=(b.gold, pick.column, pick.cost),
                )
            if (
                self.free_refresh
                and len(self.offers) >= 3
                and m.free_rolls.get(b.stage, 0) < 3
            ):
                return Move(
                    f"{b.stage} · бесплатное обновление · осталось {self.free_refresh}",
                    1189,
                    390,
                    kind="freeRefresh",
                    stage=b.stage,
                    key=(b.gold, self.free_refresh),
                    price=0,
                )
            if (
                self.free_refresh is None
                and b.stage[0] >= "2"
                and free >= 2
                and b.gold >= 16
                and len(self.offers) >= 3
                and m.refreshes.get(b.stage, 0) < (4 if b.stage[0] >= "3" else 2)
                and self.has("refreshShop")
                and (price := number(self.rgb, (1196, 411, 1222, 443))) in (1, 2)
            ):
                return Move(
                    f"{b.stage} · обновление за {price} · {b.gold} мон.",
                    1189,
                    390,
                    kind="refresh",
                    price=price,
                    stage=b.stage,
                    key=(b.gold,),
                )
        return Move(
            b.stage + " · скрыть магазин", 1194, 643, kind="hide", stage=b.stage
        )


# Same ordering as March7thAssistant._result_page. Never consider Continue
# Challenge a result action, even when it is the only readable button.
FINAL_TITLES = {
    "matchvictory": "Победа в матче",
    "matchwon": "Победа в матче",
    "matchfailed": "Поражение в матче",
    "matchdefeat": "Поражение в матче",
    "matchlost": "Поражение в матче",
    "matchincomplete": "Матч не пройден",
    "challengecompleted": "Победа в матче",
    "challengefailed": "Поражение в матче",
    "challengesuccessful": "Победа в матче",
    "victory": "Победа в матче",
    "defeat": "Поражение в матче",
}
RETURN = {"returntocurrencywars", "backtocurrencywars"}
FORWARD = {
    "nextpage",
    "nextstep",
    "proceedtosettlement",
    "proceedtoresults",
    "viewresults",
    "gotoresults",
}


def normalized(t):
    return re.sub("[^a-z]", "", t.lower())


def result_buttons(im):
    # Isolate the pale pill first so recognition runs on individual labels.
    mask = cv2.inRange(im[490:704, 210:1260], (198, 198, 198), (255, 255, 255))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if not (
            175 <= w <= 430 and 34 <= h <= 69 and cv2.contourArea(c) > 0.77 * w * h
        ):
            continue
        x += 210
        y += 490
        for margin in (16, 32):
            label = normalized(
                read_text(im, (x + margin, y + 4, x + w - margin, y + h - 4), 0.86)
            )
            if label in RETURN | FORWARD:
                yield label, x + w // 2, y + h // 2
                break


def result_action(title, buttons, m, stage=""):
    options = [b for b in buttons if b[0] in FORWARD]
    if not options:
        options = [b for b in buttons if b[0] in RETURN]
    if len(options) != 1:
        return
    label, x, y = options[0]
    outcome = m.outcome or FINAL_TITLES.get(title)
    if not outcome:
        if label not in RETURN:
            return
        outcome = "Матч завершён · результат не распознан"
    return Move(
        outcome, x, y, kind="finish", stage=stage or m.stage, key=(title, label)
    )
