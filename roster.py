"""English mobile Currency Wars cards mapped to March7thAssistant S2 lineups."""

import json
import re
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from pathlib import Path

import cv2
import numpy as np

from screens import read_text
from vendor.m7a.tasks.weekly import currency_wars_strategy as m7

ASSETS = Path(__file__).parent / "vendor/m7a/assets"
NAMES = json.loads((ASSETS / "config/character_names.json").read_text())
EN = {zh: en for en, zh in NAMES.items()}
BY_NAME = {name.lower(): name for name in NAMES}
PRESETS = (m7.HIGH_ANAXA, m7.HIGH_FIREFLY, m7.HIGH_SERVAL)


def offer_name(rgb, x):
    # Read only the left part of the label, excluding currency and cost.
    for r in (47, 69):
        raw = read_text(rgb, (x - 95, 220, x + r, 253), 0.9)
        key = re.sub(r"[ .·-]", "", raw).lower()
        if key in BY_NAME:
            return BY_NAME[key]
    return ""


@lru_cache(maxsize=3)
def atlas(zone):
    sizes = {"small": (26, 28), "bench": (40, 42), "field": (34, 36)}[zone]
    result = []
    for name in NAMES:
        path = ASSETS / "images/share/character" / f"{name}.png"
        if not path.is_file():
            continue
        im = cv2.imread(str(path), 0)
        if im is None:
            continue
        result.append(
            (
                name,
                tuple(
                    cv2.resize(im[24:76, 24:76], (s, s), interpolation=cv2.INTER_AREA)
                    for s in sizes
                ),
            )
        )
    return result


def portrait(gray, slot, shop):
    x, y = slot.point
    zone = "bench" if slot.zone == "bench" else "small" if shop else "field"
    r = {"bench": 31, "field": 30, "small": 24}[zone]
    area = gray[y - r - 4 : y + r - 4, x - r : x + r]
    if area.std() < 32:
        return ""
    return match_face(zone, area.tobytes())


@lru_cache(maxsize=256)
def match_face(zone, data):
    width = {"small": 48, "field": 60, "bench": 62}[zone]
    area = np.frombuffer(data, np.uint8).reshape(width, width)
    best = second = 0.0
    result = ""
    for name, variants in atlas(zone):
        score = max(
            cv2.minMaxLoc(cv2.matchTemplate(area, t, cv2.TM_CCOEFF_NORMED))[1]
            for t in variants
        )
        if score > best:
            second, best, result = best, score, name
        elif score > second:
            second = score
    return result if best >= 0.81 and best - second >= 0.075 else ""


@dataclass(frozen=True)
class Roster:
    board: m7.Board
    names: tuple[str, ...]

    @classmethod
    def read(cls, rgb, board, shop=False):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        names = []
        for s in board.slots:
            if not s.occupied or (s.zone == "bench" and not s.unit):
                names.append("")
            else:
                names.append(portrait(gray, s, shop))
        return cls(board, tuple(names))

    @cached_property
    def field(self):
        return {NAMES[n] for n in self.names[:10] if n}

    @cached_property
    def bench(self):
        return {NAMES[n] for n in self.names[10:] if n}

    @cached_property
    def lineup(self):
        ranked = []
        for preset in PRESETS:
            team = m7.LINEUPS[preset]
            support = set(team.preferences) - set(team.cores)
            if team.core not in self.field | self.bench:
                continue
            partners = len(self.field & support)
            if not partners:
                continue
            score = (
                partners * 2
                + len((self.bench - self.field) & support)
                + 4 * (team.core in self.field)
            )
            ranked.append((score, preset))
        ranked.sort(reverse=True)
        if not ranked or len(ranked) > 1 and ranked[0][0] == ranked[1][0]:
            return None
        return m7.LINEUPS[ranked[0][1]]

    @property
    def focus(self):
        return EN[self.lineup.core] if self.lineup else ""

    def name(self, s):
        return self.names[{"front": 0, "back": 4, "bench": 10}[s.zone] + s.index]

    @cached_property
    def tactical(self):
        slots = []
        for s, name in zip(self.board.slots, self.names):
            if not name:
                slots.append(s)
                continue
            u = s.unit or m7.Unit(name, s.zone == "front", s.zone == "back")
            slots.append(replace(s, unit=replace(u, name=NAMES[name])))
        return replace(self.board, slots=tuple(slots), lineup=self.lineup)

    def protected(self, slot):
        name = NAMES.get(self.name(slot))
        return bool(
            name
            and (
                name in m7.SPECIAL
                or self.lineup
                and name in self.lineup.cores
                or name in m7.HIGH_SUSTAIN
                and len(self.field & m7.HIGH_SUSTAIN) <= 1
            )
        )

    def rank(self, slot, zone):
        name = NAMES.get(self.name(slot))
        if not name:
            return 0
        if not self.lineup or not slot.unit:
            return 0
        unit = replace(slot.unit, name=name)
        return m7.slot_priority(self.tactical, unit, zone)

    @property
    def focus_position(self):
        if not self.focus:
            return ""
        return "на поле" if self.focus in self.names[:10] else "в запасе"

    def display(self):
        rows = {"front": [], "back": [], "bench": []}
        for s, n in zip(self.board.slots, self.names):
            if s.occupied:
                rows[s.zone].append(n or "—")
        return dict(
            rows, stage=self.board.stage, focus=self.focus, position=self.focus_position
        )

    def summary(self):
        cards = self.display()
        return " · ".join(cards["front"] + cards["back"])

    def placement(self, copies, skipped):
        """Only fill open seats. A preset must also respect mobile row markers."""
        if not self.lineup:
            return
        options = []
        for s, t in zip(self.board.slots[10:], self.tactical.slots[10:]):
            if not s.unit or s in copies or t.unit.name not in self.lineup.preferences:
                continue
            for dest in self.board.slots[:10]:
                if dest.zone == "back" and not self.board.front_count:
                    continue
                if (s.point, dest.zone) in skipped or not getattr(s.unit, dest.zone):
                    continue
                if not m7.can_move(self.tactical, t, dest):
                    continue
                score = self.rank(s, dest.zone)
                if score >= 55:
                    options.append((score, s, dest))
        if options:
            _, src, dest = max(options, key=lambda x: x[0])
            return src, dest

    def buy(self, offers):
        # The gold border in the Android shop indicates a merge, not
        # the level of a unit for sale. These use the existing merge path.
        b = self.board
        if not b.gold or not b.has_bench_space or b.used > b.capacity:
            return
        legal = [
            o
            for o in offers
            if o.name in NAMES
            and NAMES[o.name] not in m7.SPECIAL
            and o.stars == 1
            and 0 < o.cost <= b.gold
            and (o.front and b.front_count < 4 or o.back and b.used - b.front_count < 6)
        ]
        if not legal:
            return
        free = len(b.empty_bench)
        if (
            b.used < b.capacity
            and not (self.field & m7.HIGH_SUSTAIN or self.bench & m7.HIGH_SUSTAIN)
            and len(self.field) >= 3
        ):
            sustain = [
                o for o in legal if NAMES[o.name] in m7.HIGH_SUSTAIN and o.cost <= 2
            ]
            if sustain and b.gold >= 5 and free >= 2:
                return min(sustain, key=lambda o: o.cost), "защита отряда"
        if free < 3 or b.gold < 6:
            return
        if not self.lineup:
            # Recruit a missing lead only with at least two deployed partners.
            for o in legal:
                team = next(
                    (
                        m7.LINEUPS[k]
                        for k in PRESETS
                        if m7.LINEUPS[k].core == NAMES[o.name]
                    ),
                    None,
                )
                if (
                    team
                    and o.front
                    and team.core not in self.field | self.bench
                    and len(self.field & set(team.preferences)) >= 2
                    and o.cost <= 2
                    and b.gold - o.cost >= m7.interest_tier(b.gold)
                ):
                    return o, "два союзника на поле"
            return
        named = tuple(
            replace(o, name=NAMES[o.name])
            for o in legal
            if NAMES[o.name] in self.lineup.preferences
            and (b.used < b.capacity or b.gold - o.cost >= m7.interest_tier(b.gold))
            and (NAMES[o.name] not in self.bench or NAMES[o.name] in self.field)
        )
        if named and (choice := m7.shop_purchase(self.tactical, named)):
            return next(
                o for o in legal if o.column == choice.column
            ), f"команда {self.focus}"

    def lead_swap(self, replaced):
        """A known lead can replace a cheaper, unequipped off-plan front card."""
        b = self.board
        if (
            not self.lineup
            or self.focus_position != "в запасе"
            or b.used != b.capacity
            or b.front_count != 4
            or len(self.field & set(self.lineup.preferences)) < 2
        ):
            return
        for src in b.slots[10:]:
            if (
                self.name(src) != self.focus
                or not src.unit
                or not src.unit.front
                or not src.unit.cost
            ):
                continue
            options = [
                s
                for s in b.slots[:4]
                if s.occupied
                and s.unit
                and s.unit.equipment == 0
                and not s.unit.has_halo
                and s.unit.cost
                and s.unit.cost < src.unit.cost
                and not s.blocked
                and not self.protected(s)
                and self.name(s)
                and NAMES[self.name(s)] not in self.lineup.preferences
                and (src.point, s.point) not in replaced
            ]
            if options:
                return src, min(options, key=lambda s: s.unit.cost)

    def gear_rank(self, slot):
        if not slot.unit:
            return (-1, 0, 0)
        name = NAMES.get(self.name(slot))
        carry = bool(self.lineup and self.lineup.core == name)
        preferred = bool(self.lineup and name in self.lineup.front)
        return (int(carry), int(preferred), slot.unit.cost or 1)
