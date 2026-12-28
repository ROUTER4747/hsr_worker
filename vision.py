"""Read SRC's generated button definitions as data, not executable modules."""

import ast
import json
from pathlib import Path

import cv2

SRC = Path(__file__).parent / "vendor/src"
cv2.setNumThreads(2)


def load_templates(rogue=False):
    templates = {}
    for file in sorted((SRC / "tasks").rglob("assets_*.py")):
        if ("rogue" in file.parts) != rogue:
            continue
        for call in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not (
                isinstance(call, ast.Call) and getattr(call.func, "id", "") == "Button"
            ):
                continue
            fields = {
                kw.arg: ast.literal_eval(kw.value)
                for kw in call.keywords
                if kw.arg in ("file", "area", "search")
            }
            path = SRC / fields["file"]
            if rogue and path.stem not in {
                "ROGUE_LAUNCH",
                "CHARACTER_EMPTY",
                "PAGE_ROGUE_PATH",
                "CONFIRM_PATH",
                "CHECK_THE_HUNT",
                "CHOOSE_RIGHT",
                "CHOOSE_LEFT",
                "BLESSING_CONFIRM",
                "PAGE_CHOOSE_BUFF",
                "PAGE_CHOOSE_CURIO",
                "FLAG_UNRECORD",
                "BLESSING_RESET",
                "COSMIC_FRAGMENT",
                "CURIO_SELECTED",
                "BOTTOM_WHITE_BAR",
                "PATH_LOADED_CHECK",
            }:
                continue
            if not path.is_file() or path.stem == "REPORT":
                continue
            x, y, r, b = fields["area"]
            raw = cv2.imread(str(path), cv2.IMREAD_COLOR)
            part = cv2.cvtColor(raw[y:b, x:r], cv2.COLOR_BGR2GRAY)
            name = path.stem
            if name == "CLAIM_ALL":
                name = "MAIL_ALL" if "/mail/" in path.as_posix() else "ASSIGN_ALL"
            templates[name] = (part, fields["search"], (x, y, r, b))
    if rogue:
        return templates
    for key, area in {
        "DAILY_EN": (86, 37, 223, 63),
        "DAILY_RU": (86, 37, 326, 63),
        "START_EN": (537, 500, 753, 539),
        "TAP_EN": (570, 653, 710, 673),
    }.items():
        x, y, r, b = area
        path = SRC.parents[1] / "calibration" / (key + ".png")
        templates[key] = (
            cv2.imread(str(path), cv2.IMREAD_GRAYSCALE),
            (x - 6, y - 6, r + 6, b + 6),
            area,
        )
    base = SRC.parents[1] / "calibration"
    for key, (area, search) in json.loads(
        (base / "bounds.json").read_text(encoding="utf-8")
    ).items():
        templates[key] = (
            cv2.imread(str(base / (key + ".png")), 0),
            tuple(search),
            tuple(area),
        )
    for key, search in {
        "monthly_card_claim": (470, 204, 820, 530),
        "monthly_card_reward": (500, 210, 780, 480),
        "item_reward": (580, 45, 700, 221),
    }.items():
        pic = cv2.imread(
            str(SRC.parent / "m7a/assets/touch_720/images/screen" / (key + ".png")), 0
        )
        x, y = search[:2]
        templates[key] = (pic, search, (x, y, x + pic.shape[1], y + pic.shape[0]))
    return templates


TEMPLATES = load_templates()
FARM_TEMPLATES = {
    k: TEMPLATES.pop(k)
    for k in list(TEMPLATES)
    if k.startswith(
        ("COMBAT_", "TEAM_", "WAVE_", "SUPPORT_CHECK", "SUPPORT_CLICK", "SUPPORT_EMPTY")
    )
}
base = SRC.parents[1] / "calibration"
for key, (area, search) in json.loads(
    (base / "farm_bounds.json").read_text(encoding="utf-8")
).items():
    FARM_TEMPLATES[key] = (
        cv2.imread(str(base / (key + ".png")), 0),
        tuple(search),
        tuple(area),
    )
for key, search in {
    "quick_refill_off": (1180, 496, 1253, 545),
    "pause": (1205, 18, 1256, 65),
    "victory": (485, 64, 796, 253),
}.items():
    img = cv2.imread(
        str(SRC.parent / "m7a/assets/touch_720/images/power" / (key + ".png")), 0
    )
    FARM_TEMPLATES[key] = (img, search, search)


def measure(rgb, templates=TEMPLATES):
    if rgb.shape != (720, 1280, 3):
        raise ValueError("Expected RGB-frame 1280 × 720")
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    result = {}
    for key, (target, (x, y, r, b), area) in templates.items():
        heat = cv2.matchTemplate(gray[y:b, x:r], target, cv2.TM_CCOEFF_NORMED)
        low, score, (lx, ly), (dx, dy) = cv2.minMaxLoc(heat)
        if key.startswith("nav_") and low < -0.89:
            result["selected_" + key[4:]] = (
                -low,
                (x + lx + target.shape[1] // 2, y + ly + target.shape[0] // 2),
            )
        # Recover small translations outside tight calibration boxes. Keep the
        # original hit unless the expanded search has strong evidence.
        ax, ay, ar, ab = area
        if (
            score < 0.89
            and target.shape[1] >= 24
            and target.shape[0] >= 10
            and min(ax - x, ay - y, r - ar, b - ab) < 10
        ):
            left, top = max(0, min(x, ax - 10)), max(0, min(y, ay - 10))
            right, bottom = min(1280, max(r, ar + 10)), min(720, max(b, ab + 10))
            wider = cv2.matchTemplate(
                gray[top:bottom, left:right], target, cv2.TM_CCOEFF_NORMED
            )
            _, strong, _, point = cv2.minMaxLoc(wider)
            if strong >= 0.93:
                x, y, score, (dx, dy) = left, top, strong, point
        result[key] = (
            round(score, 3),
            (x + dx + target.shape[1] // 2, y + dy + target.shape[0] // 2),
        )
    return result


WORLD = "Overworld"
GUIDE = "Guide"
LOGIN = "Login"
UNKNOWN = "Unknown"


def classify(scores):
    def found(key, threshold=0.86):
        return scores.get(key, (0,))[0] >= threshold

    if found("TOS_AGREE_CHECKBOX", 0.75) or found("HSR_TERMS", 0.94):
        return "Terms • Open it on your phone"
    if found("ITEMS_EN") and (
        found("GET_REWARD") or found("GET_REWARD.2") or found("item_reward")
    ):
        return "Items obtained"
    if found("GUIDE_CHECK") and found("GUIDE_CLOSE"):
        return GUIDE
    if all(found(k) for k in ("MAIN_GOTO_MENU", "MAIN_GOTO_GUIDE", "MAIN_GOTO_ITEM")):
        return WORLD
    for key, label in (
        ("MAIL_CHECK", "Mail"),
        ("IN_PROFILE", "Profile"),
        ("EVENT_CHECK", "Events"),
        ("CALENDAR", "calendar"),
        ("ASSIGNMENT_CHECK", "Assignments"),
        ("BATTLE_PASS_CHECK", "Nameless Honor"),
        ("MAP_CHECK", "Map"),
        ("CHARACTER_CHECK", "Characters"),
        ("ITEM_CHECK", "Inventory"),
        ("MISSION_CHECK", "Tasks"),
        ("MENU_CHECK", "menu"),
        ("MONTHLY_CARD_REWARD", "Express Supply Pass"),
        ("LOGIN_LOADING", "Downloading"),
        ("LOGIN_CONFIRM", LOGIN),
        ("LOGIN_CONFIRM.2", LOGIN),
    ):
        if found(key, 0.89):
            return label
    return UNKNOWN


def next_step(scores, expected):
    if classify(scores) != expected or expected not in (WORLD, GUIDE):
        raise RuntimeError("The screen has changed, the action has been cancelled.")
    return scores["MAIN_GOTO_GUIDE" if expected == WORLD else "GUIDE_CLOSE"][1]


def describe(scores):
    screen = classify(scores)
    if screen == GUIDE:
        if scores.get("INDEX_EN", (0,))[0] > 0.89:
            return "Survival Index · EN"
        for lang in ("EN", "RU"):
            if scores["DAILY_" + lang][0] >= 0.86:
                return "Daily Training · " + lang
    if screen == LOGIN:
        if scores["START_EN"][0] > 0.80:
            return "Start Game · EN"
        if scores["TAP_EN"][0] > 0.80:
            return "Tap to Start · EN"
    return screen
