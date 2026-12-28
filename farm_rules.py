"""Selected functions from moesnow/March7thAssistant (GPL-3.0).

Revision 7c91d18668e3647aa157977548961c3f51e490f8. Extracted for offline use
without importing the upstream GUI, input or resource refill handlers.
See vendor/m7a/{module/instance_limits.py,tasks/power/{policy,battle}.py}.
"""

import re
import unicodedata

import cv2
import numpy as np

_POWER_METER = re.compile(r"\+*\s*(?:满\s*)?(\d{1,4})\s*/\s*300\s*[+十]*")


def normalize(text):
    return "".join(unicodedata.normalize("NFKC", text or "").split())


def normalize_instance_name(text):
    """副本名称只比较稳定主体；商标必须在 NFKC 展开成 TM 之前去掉。"""
    value = normalize((text or "").replace("™", ""))
    return "".join(char for char in value if char.isalnum())


def _parse_meter(text, pattern):
    value = unicodedata.normalize("NFKC", text or "").strip()
    if match := pattern.fullmatch(value):
        return int(match[1])
    readings = {
        int(match[1])
        for box in value.splitlines()
        if (match := pattern.fullmatch(box.strip()))
    }
    return readings.pop() if len(readings) == 1 else None


def parse_power(text):
    return _parse_meter(text, _POWER_METER)


def plan_paid_batch(requested, available, cost_per_wave, *, immersifiers=0):
    """先使用沉浸器，其余波次由可用开拓力支付。"""
    waves = min(requested, immersifiers + available // cost_per_wave)
    immersifier_cost = min(waves, immersifiers)
    return waves, (waves - immersifier_cost) * cost_per_wave, immersifier_cost


def classify_combat_button(pixels):
    """按战斗开关上下亮边框判断状态；不完整的边框返回未知。"""
    if pixels.shape != (36, 70, 3):
        return None
    luma = cv2.cvtColor(pixels, cv2.COLOR_RGB2YUV)[:, :, 0]
    rows = cv2.reduce(luma, 1, cv2.REDUCE_AVG).ravel().astype(float)

    # 沿用 StarRailCopilot tasks/combat/state.py 的行亮度峰值条件。
    # 只有 36 行，直接计算，避免给 Android 增加 SciPy 依赖。
    candidates = []
    index = 1
    while index < len(rows) - 1:
        end = index
        if rows[index] > rows[index - 1]:
            while end + 1 < len(rows) and rows[end + 1] == rows[index]:
                end += 1
            if end + 1 < len(rows) and rows[end] > rows[end + 1] and rows[index] >= 96:
                candidates.append((index + end) // 2)
        index = end + 1

    spaced = []
    for candidate in np.argsort(rows[candidates])[::-1]:
        peak = candidates[candidate]
        if all(abs(peak - other) >= 7 for other in spaced):
            spaced.append(peak)

    borders = 0
    for peak in spaced:
        left = right = peak
        while left > 0 and rows[left - 1] <= rows[peak]:
            left -= 1
        while right + 1 < len(rows) and rows[right + 1] <= rows[peak]:
            right += 1
        prominence = rows[peak] - max(
            rows[left : peak + 1].min(), rows[peak : right + 1].min()
        )
        if prominence < 35:
            continue
        half = rows[peak] - prominence / 2
        left = right = peak
        while rows[left] > half:
            left -= 1
        while rows[right] > half:
            right += 1
        left_edge = left + (half - rows[left]) / (rows[left + 1] - rows[left])
        right_edge = right - (half - rows[right]) / (rows[right - 1] - rows[right])
        if 0 < right_edge - left_edge <= 7:
            borders += 1
    return True if borders == 2 else False if borders == 0 else None


# tasks/touch/support.py
def _portrait_rows(pixels, template):
    """返回与 PC 头像同源的触屏列表位置，裁掉等级、命途和入队角标所在的边缘。"""
    height, width = template.shape[:2]
    face = template[
        round(height * 0.20) : round(height * 0.87),
        round(width * 0.24) : round(width * 0.88),
    ]
    candidates = []
    for percent in range(66, 94, 2):
        scale = percent / 100
        portrait = cv2.resize(
            face, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
        )
        h, w = portrait.shape[:2]
        if h > pixels.shape[0] or w > pixels.shape[1]:
            continue
        scores = cv2.matchTemplate(pixels, portrait, cv2.TM_CCOEFF_NORMED)
        while True:
            _, score, _, (_, y) = cv2.minMaxLoc(scores)
            if score < 0.79:
                break
            candidates.append((score, y + h // 2))
            scores[max(0, y - 40) : y + 41] = -1
    rows = []
    for _, y in sorted(candidates, reverse=True):
        if all(abs(y - existing) > 45 for existing in rows):
            rows.append(y)
    return rows
