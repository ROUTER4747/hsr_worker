"""Geometry recovery confined to known Currency Wars dialogs."""

import cv2


def card_row(rgb, expected, top, width, height):
    # Only accept a jointly translated row with intact borders. A cropped
    # carousel entry at the edge must never become another choice.
    y0 = top - 32
    gray = cv2.cvtColor(rgb[y0 : top + height + 33], cv2.COLOR_RGB2GRAY)
    edges = cv2.morphologyEx(
        cv2.Canny(gray, 50, 140),
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)),
    )
    hits = []
    for contour in cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv2.boundingRect(contour)
        if abs(w - width) <= 7 and abs(h - height) <= 7 and abs(y - 32) <= 24:
            hits.append((x + w // 2, y - 32))
    row = []
    for center in expected:
        possible = [(x - center, dy) for x, dy in hits if abs(x - center) <= 46]
        if possible:
            row.append(min(possible, key=lambda d: abs(d[0]) + abs(d[1])))
    if len(row) < len(expected) - 1:
        return expected, 0
    dx, dy = [sorted(values)[len(row) // 2] for values in zip(*row)]
    if any(abs(x - dx) > 5 or abs(y - dy) > 5 for x, y in row):
        return expected, 0
    return tuple(x + (dx if abs(dx) > 3 else 0) for x in expected), dy if abs(
        dy
    ) > 3 else 0


def nearby(rgb, pattern):
    template, _, (x, y, r, b) = pattern
    left, top = max(0, x - 32), max(0, y - 32)
    gray = cv2.cvtColor(rgb[top : b + 32, left : r + 32], cv2.COLOR_RGB2GRAY)
    best = (0.93, None)
    for scale in (1.0, 0.96, 1.04, 0.92, 1.08):
        t = cv2.resize(template, None, fx=scale, fy=scale)
        h, w = t.shape
        if h > gray.shape[0] or w > gray.shape[1]:
            continue
        _, score, _, (dx, dy) = cv2.minMaxLoc(
            cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
        )
        if score > best[0]:
            best = (score, (left + dx + w // 2, top + dy + h // 2))
    if best[1]:
        return best
