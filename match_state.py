"""Observations, postconditions and bounded recovery for one Currency Wars run."""

import json
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2

from bridge import m7
from routine import Halt

ECONOMY = {"xp", "sellReserve", "recruit", "refresh", "freeRefresh"}


@dataclass(frozen=True)
class Observation:
    phase: str
    stage: str = ""
    gold: int | None = None
    level: int | None = None
    xp: tuple | None = None
    used: int | None = None
    capacity: int | None = None
    spare: int | None = None
    drops: int | None = None
    free: int | None = None
    offers: tuple = ()
    slots: tuple = ()
    focus: str = ""
    position: str = ""

    @classmethod
    def read(cls, v):
        h = v.has
        if h("boxSelect", "boxDetails"):
            return cls("Выбор награды")
        if h("benchSell"):
            return cls("Карточка")
        if h("shortTeam") or h("chimera") or h("shifu") or h("armor"):
            return cls("Выбор")
        if v.currency_combat():
            return cls("Бой")
        if h("won") or h("lost") or h("resultsOver"):
            return cls("Итоги")
        shop = h("hide") and v.shop_visible
        board = v.shop_board if shop else v.field if h("prep", "store") else None
        if not board:
            return cls(v.page)
        phase = "Магазин" if shop else "Переполнение" if v.overflowing else "Подготовка"
        return cls(
            phase,
            board.stage,
            board.gold,
            board.level,
            board.exp,
            board.used,
            board.capacity,
            sum(s.occupied for s in board.slots[10:]),
            None if shop else len(v.drops),
            v.free_refresh if shop else None,
            tuple((o.column, o.cost, o.stars) for o in v.offers) if shop else (),
            tuple(i for i, s in enumerate(board.slots) if s.occupied),
            (v.store_team if shop else v.roster).focus,
            (v.store_team if shop else v.roster).focus_position,
        )

    def line(self):
        values = [self.stage, self.phase]
        if self.focus:
            values.append(f"Цель {self.focus} ({self.position})")
        if self.level is not None:
            values.append(f"Ур. {self.level}")
        if self.capacity:
            values.append(f"Поле {self.used}/{self.capacity}")
        if self.spare is not None:
            values.append(f"Запас {self.spare}/9")
        if self.gold is not None:
            values.append(f"{self.gold} мон.")
        if self.drops:
            values.append("Есть сферы")
        return "  ·  ".join(x for x in values if x)


@dataclass
class Pending:
    step: object
    before: Observation

    def confirmed(self, after):
        s = self.step
        if after.stage != s.stage or after.gold is None:
            return False
        if s.kind == "xp":
            level, gold, xp = s.key
            return (
                after.phase in ("Подготовка", "Переполнение")
                and after.gold == gold - s.price
                and (
                    after.level == level + 1
                    or (
                        after.level == level
                        and after.xp
                        and after.xp[1] == xp[1]
                        and after.xp[0] > xp[0]
                    )
                )
            )
        if s.kind == "sellReserve":
            return (
                after.phase == "Подготовка"
                and s.balance is not None
                and after.gold == s.balance + s.key[-1]
            )
        if after.phase != "Магазин":
            return False
        if s.kind == "recruit":
            gold, col, cost = s.key
            return after.gold == gold - cost and not any(
                i == col for i, _, _ in after.offers
            )
        if s.kind == "freeRefresh":
            return after.gold == self.before.gold and (
                (after.free is not None and after.free == self.before.free - 1)
                or (
                    self.before.free == 1
                    and after.free is None
                    and after.offers
                    and after.offers != self.before.offers
                )
            )
        return (
            s.kind == "refresh"
            and after.gold == s.key[0] - s.price
            and bool(after.offers)
        )


class Monitor:
    def __init__(self):
        self.history = deque(maxlen=24)
        self.frames = deque(maxlen=4)
        self.decisions = deque(maxlen=15)
        self.last = None
        self.pending = None
        self.block_shop = set()
        self.match_signal = None
        self.last_line = None
        self.roster_signal = None
        self.last_team = None

    def observe(self, v, step):
        state = v.observation
        if (
            self.roster_signal
            and state.phase in ("Подготовка", "Переполнение")
            and step
        ):
            team = v.roster.display()
            if team != self.last_team:
                self.roster_signal(team)
                self.last_team = team
        label = step.description if step else "Ожидание"
        if (state, label) != self.last:
            self.last = state, label
            self.history.append(
                {
                    "state": asdict(state),
                    "action": label,
                    "markers": [k for k in v.w if v.has(k)],
                }
            )
            line = state.line() if state.phase != "Не определён" else ""
            if self.match_signal and line != self.last_line:
                self.match_signal(line)
                self.last_line = line
        return state

    def capture(self, v):
        # Keep only in-game screens with known anchors. Never record login or profile.
        if not any(
            v.has(k)
            for k in (
                "boxSelect",
                "prep",
                "cwHealth",
                "armor",
                "hide",
                "invest",
                "strategy",
                "resultsOver",
                "boss",
                "garden",
                "shifu",
                "won",
                "lost",
                "battleRating",
                "shortTeam",
            )
        ):
            return
        rgb = v.rgb.copy()
        for x, y, r, b in m7.UID_MASKS_720P:
            rgb[y:b, x:r] = 0
        self.frames.append(
            cv2.imencode(".jpg", rgb[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 83])[
                1
            ].tobytes()
        )

    def cycle(self, state, step):
        # Detect repeated decision sequences with no resource or board progress.
        sig = (state, step.kind or step.anchor or step.label, step.x, step.y, step.end)
        chain = [*self.decisions, sig]
        for n in range(2, 6):
            if len(chain) >= 3 * n and chain[-3 * n :] == chain[-n:] * 3:
                if (
                    step.kind == "shop"
                    and state.stage
                    and state.stage not in self.block_shop
                ):
                    self.block_shop.add(state.stage)
                    self.decisions.clear()
                    return True
                raise Halt(
                    f"Повтор переходов без прогресса · {step.description}. Последняя команда отменена."
                )
        return False

    def sent(self, state, step):
        self.decisions.append(
            (state, step.kind or step.anchor or step.label, step.x, step.y, step.end)
        )
        if step.kind in ECONOMY:
            self.pending = Pending(step, state)

    def save(self, root, reason):
        if not self.history:
            return
        root = Path(root)
        root.mkdir(parents=True, mode=0o700, exist_ok=True)
        data = {
            "reason": reason,
            "events": list(self.history),
            "unverified": self.pending.step.description if self.pending else "",
        }
        (root / "events.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2)
        )
        for i, frame in enumerate(self.frames):
            (root / f"{i + 1}.jpg").write_bytes(frame)
