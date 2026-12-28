"""English 720p touch layout, verified navigation and exact dungeon selection."""

import hashlib
import re
from functools import cached_property

import cv2
import numpy as np

from farm_rules import classify_combat_button, normalize_instance_name, parse_power
from ornaments import OE, OrnamentView
from planner import ROMAN
from routine import Halt
from screens import DAILY, INDEX, WORLD, View, read_text
from vision import FARM_TEMPLATES, UNKNOWN, measure

PREP = "Test preparation"
TEAM = "Selection of squad"
BORROW = "Support character"
FIGHT = "Fight"
VICTORY = "Victory"
DEFEAT = "Defeat"


def clean(text):
    return normalize_instance_name(text).casefold()


def same(rgb, boxes, wanted):
    return any(clean(read_text(rgb, box, 0.82)) == clean(wanted) for box in boxes)


def victory_title(rgb):
    # Read the EN result heading. The M7A image is a Chinese title.
    patch = rgb[72:242, 360:920]
    r, g, b = np.moveaxis(patch.astype(np.int16), -1, 0)
    gold = ((r > 169) & (g > 145) & (b > 81) & (r - b > 29) & (r >= g)).astype("uint8")
    runs = np.flatnonzero(gold.sum(axis=1) > 18)
    for group in np.split(runs, np.where(np.diff(runs) > 4)[0] + 1):
        if not 14 <= len(group) <= 68:
            continue
        y = max(0, group[0] - 7)
        bot = min(len(gold), group[-1] + 8)
        cols = np.flatnonzero(gold[y:bot].sum(axis=0) > 4)
        if not len(cols):
            continue
        x = max(0, cols[0] - 8)
        right = min(560, cols[-1] + 9)
        if clean(read_text(patch, (x, y, right, bot), 0.8)) in (
            "victory",
            "challengecompleted",
            "challengesuccess",
            "challengesuccessful",
            "challengecomplete",
            "battlevictory",
        ):
            return True
    return False


def meter(rgb, icon_x, right):
    # The plus button stays fixed. Shorter balances move both icons right.
    end = 1132 if right else 992
    values = [
        parse_power(read_text(rgb, (icon_x + 18, y, end, b)).replace(" ", ""))
        for y, b in [(21, 54), (23, 52)]
    ]
    if None not in values and values[0] == values[1] and 0 <= values[0] <= 300:
        return values[0]


class FarmView(OrnamentView, View):
    def detect(self):
        page = super().detect()
        if page not in (INDEX, UNKNOWN):
            return page
        self.s.update(measure(self.rgb, FARM_TEMPLATES))
        if page == INDEX:
            return page
        if oe := self.ornament_page():
            return oe
        if self.hit("CLOSE", 0.83) and self.bright("CLOSE"):
            if self.hit("support_tab", 0.92) and self.hit("support_ok", 0.9):
                return BORROW
            if (
                self.hit("start_fight", 0.92)
                and self.bright("start_fight")
                and self.hit("team_label", 0.86)
                # Characters can obscure either side arrow. Only require an
                # arrow when navigating, never as evidence of the selected team.
                and self.hit("team_bar", 0.9)
                and (
                    self.hit("choose_support", 0.91)
                    or self.hit("COMBAT_TEAM_DISMISSSUPPORT", 0.9)
                )
            ):
                return TEAM
            if (
                self.hit("challenge", 0.91)
                and self.bright("challenge")
                and self.hit("attempts", 0.89)
                and self.hit("refill_label", 0.89)
                and self.hit("meter_right", 0.91)
            ):
                return PREP
        if (
            self.hit("pause", 0.91)
            and self.hit("COMBAT_PAUSE", 0.85)
            and self.bright("pause")
        ):
            return FIGHT
        if (
            self.hit("COMBAT_EXIT", 0.84)
            and self.bright("COMBAT_EXIT")
            and self.hit("COMBAT_AGAIN", 0.82)
        ) and (self.hit("victory", 0.88) or victory_title(self.rgb)):
            return VICTORY
        return UNKNOWN

    @cached_property
    def uid(self):
        if self.page != WORLD:
            return None
        values = [
            read_text(self.rgb, (0, 690, w, 720), 0.90).replace(" ", "")
            for w in (160, 174, 180)
        ]
        values = [v for v in values if re.fullmatch(r"UID:[0-9]{9,10}", v)]
        if len(values) >= 2 and len(set(values)) == 1:
            return values[0]

    @cached_property
    def account(self):
        if self.uid:
            return hashlib.sha256(
                ("HSR Hybrid Europe " + self.uid).encode()
            ).hexdigest()

    @cached_property
    def reset_minutes(self):
        if self.page != DAILY:
            return None
        for x in (935, 1072, 1068):
            v = read_text(self.rgb, (x, 636, 1178, 669), 0.87).replace(" ", "")
            m = re.fullmatch(r"(?:Refreshesin)?(\d{1,2})h(\d{1,2})m", v)
            if m and int(m[1]) < 24 and int(m[2]) < 60:
                return int(m[1]) * 60 + int(m[2])

    @cached_property
    def training_counts(self):
        if self.page != DAILY:
            return {}
        # A visible goal is informational only. Never follow Go or infer progress
        # from a missing card. Cards can move after a reward is claimed.
        counters = {}
        for key, label, cap in (
            ("training_power", "Power spent", 120),
            ("training_kills", "Defeated by opponents", 20),
        ):
            scores = measure(self.rgb, {key: FARM_TEMPLATES[key]})
            score, (x, y) = scores[key]
            if score < 0.92:
                continue
            left = x - 103
            values = [
                read_text(
                    self.rgb, (left + offset, y - top, left + 186, y - bot), 0.90
                ).replace(" ", "")
                for offset, top, bot in ((2, 79, 43), (3, 76, 47))
            ]
            m = re.fullmatch(r"Progress([0-9]{1,3})/" + str(cap), values[0])
            if values[0] == values[1] and m and int(m[1]) <= cap:
                counters[label] = (int(m[1]), cap)
        return counters

    @cached_property
    def completed(self):
        if self.page != VICTORY:
            return None
        values = [
            read_text(self.rgb, box, 0.90).replace(" ", "")
            for box in ((695, 570, 997, 605), (700, 575, 992, 600))
        ]
        m = re.fullmatch(r"ChallengesinthelastCycle:([1-9][0-9]?)", values[0])
        if m and values[0] == values[1] and int(m[1]) <= 24:
            return int(m[1])

    @cached_property
    def clear_time(self):
        if self.page != VICTORY:
            return None
        box = (
            (540, 152, 742, 192)
            if self.hit("oe_rewards", 0.92)
            else (540, 144, 740, 181)
        )
        value = read_text(self.rgb, box, 0.9).replace(" ", "")
        m = re.fullmatch(r"ClearTime([0-9]{1,2})m([0-5][0-9])s", value)
        if m:
            return f"{m[1]}:{m[2]}"

    @cached_property
    def balance(self):
        if self.page == OE:
            return self.oe_balance()
        if self.page not in (INDEX, PREP):
            return None
        right = self.hit("meter_right", 0.91)
        if not right and not self.hit("ENERGY", 0.87):
            return None
        icon_x = self.s["meter_right" if right else "ENERGY"][1][0]
        return meter(self.rgb, icon_x, right)

    @cached_property
    def reserve_balance(self):
        if self.page == OE:
            return self.oe_reserve()
        if self.page not in (INDEX, PREP):
            return None
        right = self.hit("meter_right", 0.91)
        if not right and not self.hit("ENERGY", 0.87):
            return None
        x = self.s["meter_right" if right else "ENERGY"][1][0] - 122
        values = []
        for left in (0, 4, 8, 12):
            t = read_text(self.rgb, (x + left, 21, x + 88, 54), 0.9)
            if re.fullmatch(r"\d{1,4}", t):
                values.append(int(t))
        if len(values) >= 2 and len(set(values)) == 1 and values[0] <= 2400:
            return values[0]

    @cached_property
    def rows(self):
        if self.page != INDEX:
            return []
        patch, (x, y, r, b), _ = FARM_TEMPLATES["enter_row"]
        gray = cv2.cvtColor(self.rgb, cv2.COLOR_RGB2GRAY)
        heat = cv2.matchTemplate(gray[y:b, x:r], patch, cv2.TM_CCOEFF_NORMED)
        points = []
        for _ in range(6):
            _, score, _, (u, v) = cv2.minMaxLoc(heat)
            if score < 0.9:
                break
            heat[max(0, v - 40) : v + 41, :] = -1
            cy = y + v + patch.shape[0] // 2
            if 199 <= cy <= 593:
                points.append((x + u + patch.shape[1] // 2, cy))
        return sorted(points, key=lambda p: p[1])

    def selected(self, kind):
        return self.page == INDEX and self.s.get("selected_" + kind, (0,))[0] > 0.89

    def entry(self, d):
        if not self.selected(d.kind):
            return None
        if d.kind == "ornament":
            return self.oe_entry(d)
        # Like M7A's find_instance_entry, associate the button, label and price by row.
        for x, y in self.rows:
            if not same(
                self.rgb, [(566, y - 29, end, y + 4) for end in (798, 844, 855)], d.name
            ):
                continue
            place = [(598, y + 4, end, y + 32) for end in (800, 850, 785, 730)]
            if not same(self.rgb, place, d.place):
                parts = [
                    read_text(self.rgb, (598, y + delta, 797, y + delta + 17), 0.77)
                    for delta in (-1, 15)
                ]
                # Short final lines lose OCR confidence in a full-width crop.
                if not parts[0]:
                    continue
                if clean("".join(parts)) != clean(d.place) and not any(
                    clean(
                        parts[0]
                        + read_text(self.rgb, (598, y + 15, edge, y + 33), 0.83)
                    )
                    == clean(d.place)
                    for edge in (703, 748)
                ):
                    continue
            region = cv2.cvtColor(
                self.rgb[y - 18 : y + 18, 864:904], cv2.COLOR_RGB2GRAY
            )
            if (
                max(
                    cv2.matchTemplate(
                        region, FARM_TEMPLATES[k][0], cv2.TM_CCOEFF_NORMED
                    ).max()
                    for k in ("cost", "cost_alt")
                )
                < 0.88
            ):
                continue
            if read_text(self.rgb, (898, y - 17, 934, y + 16), 0.86) == str(d.price):
                return x, y

    @cached_property
    def difficulty(self):
        if self.page != PREP or not self.hit("difficulty", 0.88):
            return None
        y = self.s["difficulty"][1][1]
        label = read_text(self.rgb, (815, y - 15, 959, y + 15), 0.88).replace(" ", "")
        if not label.startswith("Difficulty"):
            return None
        level = label[10:]
        return ROMAN.index(level) if level in ROMAN[1:] else None

    def matches(self, d):
        if self.page != PREP or not self.difficulty:
            return False
        y = self.s["difficulty"][1][1]
        first = read_text(self.rgb, (808, 79, 1256, 115), 0.83)
        if not first:
            return False
        if abs(y - 135) < 4:
            return clean(first) == clean(d.title)
        if abs(y - 170) < 4:
            return any(
                clean(first + read_text(self.rgb, (808, 114, x, 151), 0.81))
                == clean(d.title)
                for x in (1045, 1150, 1255, 995)
            )
        return False

    @cached_property
    def refill(self):
        if self.page != PREP:
            return None
        toggle = self.rgb[508:533, 1192:1242]
        orange = (
            (toggle[:, :, 0] > 210) & (toggle[:, :, 1] > 140) & (toggle[:, :, 2] < 160)
        ).mean()
        if self.hit("refill_on", 0.91) and orange > 0.22:
            return True
        if self.hit("quick_refill_off", 0.87) and orange < 0.06:
            return False

    @cached_property
    def attempts(self):
        if self.page != PREP:
            return None
        text = read_text(self.rgb, (963, 541, 1110, 574), 0.86).replace(" ", "")
        digits = read_text(self.rgb, (1060, 543, 1106, 571), 0.88)
        if re.fullmatch("[1-9][0-9]?", digits) and text == "Attempts:" + digits:
            return int(digits)

    @cached_property
    def price(self):
        if self.page != PREP or not self.hit("cost_prep", 0.91):
            return None
        x, y = self.s["cost_prep"][1]
        values = []
        if not 645 <= y <= 665:
            return None
        for w in (60, 70, 62):
            val = read_text(self.rgb, (x + 27, y - 17, x + w, y + 17), 0.9)
            if re.fullmatch(r"[1-9]\d{1,2}", val):
                values.append(int(val))
        if len(values) >= 2 and len(set(values)) == 1:
            return values[0]

    def prepared(self, t, n, off=True, *, reducing_to=None):
        return (
            self.page == PREP
            and self.difficulty == t.difficulty == t.dungeon.max_tier
            and type(n) is int
            and 1 <= n <= t.dungeon.maximum
            and self.matches(t.dungeon)
            and self.attempts == n
            and self.price == n * t.dungeon.price
            and self.balance is not None
            and (
                self.balance >= self.price
                or (
                    reducing_to is not None
                    and 1 <= reducing_to < n
                    and self.balance >= reducing_to * t.dungeon.price
                )
            )
            and (self.refill is False or not off and self.refill is True)
        )

    @cached_property
    def team(self):
        if self.page != TEAM or not self.hit("team_bar", 0.9):
            return None
        x = self.s["team_bar"][1][0]
        value = read_text(self.rgb, (x - 29, 14, x + 32, 61), 0.9)
        if (
            re.fullmatch(r"0[1-9]|1[0-2]", value)
            and self.rgb[61:71, x - 35 : x + 35].mean() > 70
        ):
            return int(value)

    def team_step(self, number):
        if not self.team or not 1 <= number <= 12 or abs(number - self.team) != 1:
            return None
        delta = number - self.team
        arrow = self.point("TEAM_NEXT" if delta > 0 else "TEAM_PREV", 0.86)
        if arrow:
            return arrow
        # M7A select_preset uses numbered tabs. The spacing only defines a crop,
        # never a tap until the requested number has been read in both crops.
        x = self.s["team_bar"][1][0] + delta * 100
        if not 385 <= x <= 890:
            return None
        if all(
            read_text(self.rgb, (x - w, y, x + w, bottom), 0.94) == f"{number:02d}"
            for w, y, bottom in ((30, 14, 61), (28, 16, 58))
        ):
            return (x, 38)

    @cached_property
    def borrowed(self):
        if self.page != TEAM:
            return None
        if self.hit("COMBAT_TEAM_DISMISSSUPPORT", 0.9):
            return True
        if self.hit("choose_support", 0.91) and self.hit("COMBAT_TEAM_SUPPORT", 0.85):
            return False

    @cached_property
    def auto(self):
        if self.page == FIGHT:
            return classify_combat_button(self.rgb[22:58, 1113:1183])


class Navigation:
    def index(self):
        self.guide_tab(self.guide(), INDEX)
        return self.wait(INDEX, when=lambda v: v.balance is not None)

    def scroll(self, kind, category=False, reverse=False):
        a, b = ((237, 549), (239, 295)) if category else ((735, 541), (735, 312))
        self.wait(
            INDEX,
            when=lambda v: v.hit("nav_shade", 0.88) if category else v.selected(kind),
        )
        self.check()
        if self.pause.is_set():
            raise Halt("Pause before scrolling")
        self.s.drag(*((b, a) if reverse else (a, b)), 0.55, self.stop)
        self.stop.wait(0.96)

    def locate(self, t):
        d = t.dungeon
        kind = d.kind
        a = self.index()
        key = "nav_" + kind
        if kind == "ornament" and not a.selected(kind) and not a.hit(key, 0.89):
            self.scroll(kind, category=True, reverse=True)
            a = self.wait(INDEX, when=lambda v: v.hit(key, 0.89) or v.selected(kind))
        if kind == "cave" and not a.hit(key, 0.88):
            self.scroll(kind, category=True)
            a = self.wait(INDEX, when=lambda v: v.hit(key, 0.88))
        if not a.selected(kind):
            self.tap(a, lambda v: v.point(key, 0.89), "Open the category · " + d.name)
        seen = set()
        for _ in range(23):
            a = self.wait(INDEX, when=lambda v: v.selected(kind) and bool(v.rows))
            if a.entry(d):
                self.tap(
                    a,
                    lambda v: v.entry(d),
                    "Name, location and price checked · " + d.label,
                )
                if kind == "ornament":
                    return self.wait(OE, timeout=27, when=lambda v: v.oe_matches(d))
                return self.wait(PREP, timeout=27, when=lambda v: v.matches(d))
            row = a.rows[0][1]
            fingerprint = (
                tuple(y // 5 for x, y in a.rows),
                read_text(a.rgb, (566, row - 29, 798, row + 4), 0.76),
            )
            if fingerprint in seen:
                break
            seen.add(fingerprint)
            if kind == "ornament":
                self.check()
                if self.pause.is_set():
                    raise Halt("Pause before scrolling")
                self.s.drag((765, 553), (765, 355), 0.62, self.stop)
                self.stop.wait(1.2)
            else:
                self.scroll(kind)
        raise Halt("No confirmed target line · " + d.label)

    def back_from_prep(self, a):
        if a.page == TEAM:
            self.tap(a, lambda v: v.point("CLOSE", 0.83), "Back from squad selection")
            a = self.wait(PREP, INDEX, WORLD)
        if a.page in (PREP, OE):
            self.tap(a, lambda v: v.point("CLOSE", 0.83), "Closing training")
            a = self.wait(INDEX, WORLD, timeout=16)
        if a.page == INDEX and self.plan.collect:
            return self.home()
        return a
