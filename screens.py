"""Recognize only known English touch layouts. All coordinates refer to 1280 × 720."""

import re
from functools import cached_property
from pathlib import Path

import cv2
import numpy as np

from ocr import recognize
from vision import GUIDE, LOGIN, TEMPLATES, UNKNOWN, WORLD, classify, measure

ROOT = Path(__file__).resolve().parent
GLYPH = cv2.imread(
    str(ROOT / "vendor/m7a/assets/touch_720/images/reward/gift_shape.png"), 0
)
START = "Start · Europe"
TAP = "Tap to Start"
TERMS = "Terms of Service"
SERVER = "Check the server"
MENU = "menu"
ACH = "Achievements"
ACH_RESULTS = "Achievement rewards"
OPTIONS = "Profile menu"
ASSIGN = "Assignments"
MAIL = "Mail"
SUPPORT_REWARD = "Support credits"
PROFILE = "Support"
EVENTS = "Events"
CALENDAR = "calendar"
DAILY = "Daily Training"
INDEX = "Survival Index"
XP = "Nameless Honor missions"
PASS = "Nameless Honor rewards"
RECEIPT = "Items obtained"
SUPPLY = "Express pass"
JADE = "Express Supply Pass reward"


def read_text(pixels, box, threshold=0.90):
    x, y, r, b = box
    text, score = recognize(pixels[y:b, x:r])
    return text if score >= threshold else ""


def power(pixels, icon_x=886):
    values = []
    for box in ((icon_x + 18, 21, 992, 54), (icon_x + 18, 23, 992, 52)):
        line = read_text(pixels, box)
        m = re.fullmatch(r"(\d{1,3})/300", line.replace(" ", ""))
        if m and int(m[1]) <= 300:
            values.append(int(m[1]))
    return values[0] if len(values) == 2 and len(set(values)) == 1 else None


def receipt_text(pixels):
    # The standard single row is centered with 156 px between item centers.
    # Require both a readable quantity and a label. Ignore multi-row layouts.
    items = []
    for x in range(172, 1110, 78):
        digits = read_text(pixels, (x - 38, 393, x + 38, 413))
        if not digits:
            narrow = read_text(pixels, (x - 19, 393, x + 19, 413), 0.96)
            if len(narrow) == 1:
                digits = narrow
        if not re.fullmatch(r"[1-9][0-9]{0,6}", digits):
            continue
        rows = []
        for t in (417, 439):
            label = read_text(pixels, (x - 77, t, x + 77, t + 22), 0.78).lstrip("+- ")
            if not re.fullmatch(r"[a-zA-Z][a-zA-Z .’'\-]{1,28}", label):
                break
            label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", label)
            rows.append(label.replace("Tattersof", "Tatters of"))
        if rows:
            items.append(" ".join(rows) + " × " + digits)
    return ", ".join(items)


def gold(a):
    red, green, blue = np.moveaxis(a, -1, 0)
    return float(((red > 180) & (green > 125) & (blue < 155)).mean())


def support_gift(frame):
    # Adapted from March7thAssistant/tasks/touch/rewards.py::find_support_gift.
    x0, y0 = 700, 110
    r, g, b = np.moveaxis(frame[y0:270, x0:1278].astype(np.int16), -1, 0)
    mask = (
        (r >= 223) & (g >= 208) & (b >= 136) & (g - b >= 21) & (r - g <= 24)
    ).astype(np.uint8) * 255
    best, point = 0.74, None
    for scale in (0.8, 0.95, 1, 1.1, 1.25, 1.4, 1.55, 1.7, 1.85, 2, 2.15):
        img = cv2.resize(GLYPH, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = img.shape
        if h > mask.shape[0] or w > mask.shape[1]:
            break
        _, score, _, (x, y) = cv2.minMaxLoc(
            cv2.matchTemplate(mask, img, cv2.TM_CCOEFF_NORMED)
        )
        if score > best:
            best, point = score, (x0 + x + w // 2, y0 + y + h // 2)
    return point


class View:
    def __init__(self, rgb):
        self.rgb = rgb
        self.s = measure(rgb)
        self.page = self.detect()

    def hit(self, key, cut=0.87):
        return self.s[key][0] >= cut

    def point(self, key, cut=0.87):
        return self.s[key][1] if self.hit(key, cut) else None

    def bright(self, key):
        x, y = self.s[key][1]
        return int(self.rgb[y - 14 : y + 14, x - 15 : x + 15].max(axis=2).max()) > 218

    def detect(self):
        hit = self.hit
        label = classify(self.s)
        if label.startswith("Terms"):
            return TERMS
        if (
            hit("SUP_TITLE", 0.93)
            and hit("SUP_TOTAL", 0.91)
            and hit("SUP_NEXT", 0.90)
            and self.bright("SUP_NEXT")
        ):
            return SUPPORT_REWARD
        if label == RECEIPT and hit("BLANK", 0.80):
            return RECEIPT
        if hit("monthly_card_claim", 0.90) or hit("MONTHLY_CARD_REWARD", 0.93):
            return SUPPLY
        if hit("MONTHLY_CARD_GET_ITEM", 0.91) and hit("monthly_card_reward", 0.83):
            return JADE
        if hit("ACH_RESULTS", 0.90) and hit("ACH_TOTAL", 0.88) and hit("ACH_OK", 0.92):
            return ACH_RESULTS
        if label == LOGIN:
            if hit("START_EN", 0.87) and self.bright("START_EN"):
                return START if hit("EUROPE", 0.92) else SERVER
            if hit("TAP_EN", 0.80) and self.bright("TAP_EN"):
                return TAP
        if label == WORLD and all(
            self.bright(k)
            for k in ("MAIN_GOTO_MENU", "MAIN_GOTO_GUIDE", "MAIN_GOTO_ITEM")
        ):
            return WORLD
        # A modal can leave a perfectly correlated but darkened page behind it.
        if not hit("CLOSE", 0.83) or not self.bright("CLOSE"):
            return UNKNOWN
        if hit("ACH_TITLE", 0.89) and hit("ACH_FOOT", 0.87):
            return ACH
        if hit("MENU_CHECK", 0.90):
            if hit("PROFILE_EN", 0.9):
                return OPTIONS
            if hit("MENU_TO_PROFILE", 0.82) and hit("MENU_GOTO_MAIL", 0.79):
                return MENU
        if hit("MAIL_CHECK") and hit("MAIL_EN"):
            return MAIL
        if hit("ASSIGNMENT_CHECK") and hit("ASSIGN_EN"):
            return ASSIGN
        if hit("IN_PROFILE") and hit("SUPPORT_EN"):
            return PROFILE
        if hit("EVENT_CHECK") and hit("EVENTS_EN"):
            if self.odyssey:
                return CALENDAR
            return EVENTS
        if hit("CALENDAR") and hit("AHA", 0.82) and hit("DAYS"):
            return CALENDAR
        if label == GUIDE:
            if hit("DAILY_EN") and hit("TRAIN_TAB"):
                return DAILY
            if hit("INDEX_EN"):
                return INDEX
            return GUIDE
        if hit("BATTLE_PASS_CHECK") and hit("PASS_TITLE"):
            if hit("PASS_MISSIONS") and (
                hit("MISSIONS_CHECK", 0.82) or hit("MISSIONS_CHECK.2", 0.82)
            ):
                return XP
            if hit("PASS_REWARDS") and hit("REWARDS_CHECK", 0.84):
                return PASS
        return UNKNOWN

    def yellow(self, pt):
        if not pt:
            return False
        x, y = pt
        return gold(self.rgb[y - 16 : y + 16, x - 44 : x + 44]) > 0.46

    def mail(self):
        if self.page != MAIL:
            return None
        pt = self.point("MAIL_ACTION", 0.91)
        if pt and self.hit("MAIL_ALL", 0.92) and self.yellow(pt):
            return pt
        if self.hit("CLAIM_ALL_DONE", 0.91) and not self.yellow((367, 658)):
            return False

    def assignments(self):
        if self.page != ASSIGN or not (
            self.hit("HOURLY")
            or (self.hit("ASSIGN_HEADER2", 0.92) and self.hit("ASSIGN_RUNNING", 0.92))
        ):
            return None
        pt = self.point("ASSIGN_CLAIM", 0.91)
        if pt and self.yellow(pt):
            return pt
        if self.hit("ASSIGN_EMPTY", 0.86) and self.hit("ASSIGN_RUNNING"):
            return False

    def card(self):
        if self.page == DAILY:
            pt = self.point("CARD", 0.91)
            if pt and self.yellow(pt):
                return pt

    @cached_property
    def stages(self):
        if self.page != DAILY:
            return None
        stages = []
        for i in range(1, 6):
            key = f"ACTIVE_POINTS_{i}_"
            scores = sorted(
                [
                    (self.s[key + name][0], name)
                    for name in ("LOCKED", "UNLOCK", "CHECKED")
                ],
                reverse=True,
            )
            score, state = scores[0]
            if score < 0.81 or score - scores[1][0] < 0.055:
                return None
            if state == "UNLOCK":
                x, y = self.s[key + state][1]
                if gold(self.rgb[y - 18 : y + 18, x - 18 : x + 18]) < 0.37:
                    return None
            stages.append(state)
        if stages != sorted(stages, key=("CHECKED", "UNLOCK", "LOCKED").index):
            return None
        return tuple(stages)

    def milestone(self):
        if self.stages and "UNLOCK" in self.stages:
            i = 5 - self.stages[::-1].index("UNLOCK")
            return self.point(f"ACTIVE_POINTS_{i}_UNLOCK", 0.81)

    @property
    def activity(self):
        if self.stages:
            return 500 - 100 * self.stages.count("LOCKED")

    def gift(self):
        if self.page == PROFILE:
            return support_gift(self.rgb)

    @cached_property
    def odyssey(self):
        return self.hit("ODYSSEY", 0.90) and self.hit("OD_SEVEN", 0.86)

    @cached_property
    def od_buttons(self):
        # Three columns in two rows, with a double-height seventh card.
        positions = [(x, y) for y in (409, 610) for x in (684, 822, 960)] + [
            (1130, 610)
        ]
        gray = cv2.cvtColor(self.rgb, cv2.COLOR_RGB2GRAY)
        buttons = {}
        for day, (x, y) in enumerate(positions, 1):
            crop = gray[y - 20 : y + 20, x - 60 : x + 60]
            if (
                cv2.matchTemplate(
                    crop, TEMPLATES["OD_DONE"][0], cv2.TM_CCOEFF_NORMED
                ).max()
                > 0.89
            ):
                buttons[day] = None
            elif (
                cv2.matchTemplate(
                    crop, TEMPLATES["OD_CLAIM"][0], cv2.TM_CCOEFF_NORMED
                ).max()
                > 0.86
                and crop.mean() > 135
                and read_text(self.rgb, (x - 34, y - 18, x + 47, y + 16)) == "Claim"
            ):
                buttons[day] = (x, y)
        return buttons

    def days(self):
        if self.page != CALENDAR:
            return ()
        if self.odyssey:
            return tuple(i for i, p in self.od_buttons.items() if p is None)
        gray = cv2.cvtColor(self.rgb, cv2.COLOR_RGB2GRAY)
        done = []
        for i in range(7):
            x = 322 + round(i * 142.2)
            score = cv2.matchTemplate(
                gray[586:640, x - 48 : x + 48],
                TEMPLATES["CLAIMED"][0],
                cv2.TM_CCOEFF_NORMED,
            ).max()
            if score > 0.88:
                done.append(i + 1)
        return tuple(done)

    def calendar_claim(self):
        if self.page != CALENDAR:
            return None
        if self.odyssey:
            claims = [p for p in self.od_buttons.values() if p]
            return claims[0] if len(claims) == 1 else None
        done = self.days()
        for i in range(7):
            x = 322 + round(i * 142.2)
            if i + 1 in done or not self.yellow((x, 615)):
                continue
            if read_text(self.rgb, (x - 45, 602, x + 45, 628)) == "Claim":
                return x, 615

    def pass_claim(self):
        # Only match on a loaded EN page. Exclude both purchase regions.
        if self.page == XP:
            box = (973, 646, 1204, 701)
            key = "EXP_CLAIM_ALL"
        elif (
            self.page == PASS
            and self.hit("FREE_TIER", 0.87)
            and self.hit("REWARDS_LOADED", 0.87)
        ):
            box = (770, 646, 969, 699)
            key = "REWARDS_CLAIM_ALL"
        else:
            return None
        l, t, r, b = box
        if gold(self.rgb[t:b, l:r]) < 0.15:
            return False
        if not self.hit(key, 0.82):
            return None
        x, y = self.point(key, 0.82)
        if self.page == XP:
            x += 75
        if not (l + 48 <= x <= r - 48 and t + 12 <= y <= b - 12) or not self.yellow(
            (x, y)
        ):
            return None
        # The animated outline sometimes reads as punctuation at the right edge.
        # Require the exact phrase from a tight crop, never accept a partial label.
        sizes = ((46, 12), (48, 12)) if self.page == PASS else ((53, 13), (48, 12))
        for w, h in sizes:
            word = read_text(self.rgb, (x - w, y - h, x + w, y + h))
            if word.replace(" ", "") == "ClaimAll":
                return (x, y)
        return None
