"""Small bounded checks explicitly initiated by the operator."""

import time

from vision import GUIDE, WORLD, classify, measure, next_step


def verify(s, expected, stop, timeout=6):
    deadline = time.monotonic() + timeout
    previous = -1
    while time.monotonic() < deadline and not stop.is_set():
        scores = measure(s.read())
        if s.age < 400 and classify(scores) == expected:
            if previous >= 0 and s.seq > previous:
                return scores
            previous = s.seq
        else:
            previous = -1
        stop.wait(0.09)
    raise RuntimeError(
        "Проверка остановлена"
        if stop.is_set()
        else "Не подтверждён экран «" + expected + "»"
    )


def tour(s, stop, report=print, rounds=5):
    if not 1 <= rounds <= 5:
        raise ValueError("Допустимо от 1 до 5 циклов.")
    current = WORLD
    for i in range(rounds * 2):
        scores = verify(s, current, stop, timeout=3)
        xy = next_step(scores, current)
        if stop.is_set():
            return
        s.input("tap", *xy)
        current = GUIDE if current == WORLD else WORLD
        stop.wait(0.65)
        verify(s, current, stop)
        report(f"{i + 1}/{rounds * 2}   {current}")


def dual(s, stop):
    verify(s, WORLD, stop, timeout=2)
    if stop.is_set():
        return
    try:
        s.input("down", 248, 560, 1)
        s.input("down", 812, 382, 0)
        for n in range(1, 8):
            if stop.wait(0.025):
                return
            s.input("move", 248, 560 - 5 * n, 1)
            s.input("move", 812 + 9 * n, 382, 0)
        s.input("up", 875, 382, 0)
        s.input("up", 248, 525, 1)
    finally:
        s.release()
