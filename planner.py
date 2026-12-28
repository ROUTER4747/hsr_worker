"""Pure queue planning. All amounts are in regular Trailblaze Power."""

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from farm_rules import plan_paid_batch
from vendor.m7a.module.instance_limits import (
    CAVERN,
    CRIMSON_CALYX,
    GOLDEN_CALYX,
    INSTANCE_LIMITS,
    ORNAMENT,
    STAGNANT_SHADOW,
)

if sys.platform == "win32":
    _support = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
elif sys.platform == "darwin":
    _support = Path.home() / "Library/Application Support"
else:
    _support = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
# Reuse the same ledger and file lock on upgrades.
HOME = (
    _support / "HSR Hybrid"
    if (_support / "HSR Hybrid").is_dir()
    else _support / "HSR Worker"
)
CONFIG = HOME / "farm.json"
QUICK_CONFIG = HOME / "quick-farm.json"
# Highest tier on the EN preparation screens for each category.
MAX_TIER = {"gold": 5, "red": 6, "shade": 4, "cave": 6, "ornament": 5}
QUICK_MODES = {"all": "Вся энергия", "runs": "По количеству"}
CATEGORIES = {
    "gold": "Calyx (Golden)",
    "red": "Calyx (Crimson)",
    "shade": "Stagnant Shadow",
    "cave": "Cavern of Corrosion",
    "ornament": "Planar Ornament Extraction",
}
LIMITS = {
    k: INSTANCE_LIMITS[v]
    for k, v in zip(
        CATEGORIES,
        (GOLDEN_CALYX, CRIMSON_CALYX, STAGNANT_SHADOW, CAVERN, ORNAMENT),
        strict=True,
    )
}
ROMAN = ("", "I", "II", "III", "IV", "V", "VI")
QUEUE_MODES = {"daily": "До 500", "queue": "По плану"}
MODES = {**QUEUE_MODES, **QUICK_MODES}


@dataclass(frozen=True)
class Dungeon:
    id: int
    kind: str
    name: str
    place: str

    @property
    def label(self):
        return self.name + " · " + self.place

    @property
    def price(self):
        return LIMITS[self.kind][0]

    @property
    def maximum(self):
        return LIMITS[self.kind][1]

    @property
    def max_tier(self):
        return MAX_TIER[self.kind]

    @property
    def title(self):
        return CATEGORIES[self.kind] + ": " + self.name


CATALOG = {
    row[0]: Dungeon(*row)
    for row in json.loads(
        (Path(__file__).parent / "calibration/catalog.json").read_text()
    )
}


def integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"Нужно целое число от {lo} до {hi}")
    return value


@dataclass(frozen=True)
class Target:
    id: int
    count: int = 1
    difficulty: int = 5
    team: int = 1
    enabled: bool = True
    support: str = ""

    def __post_init__(self):
        if type(self.id) is not int or self.id not in CATALOG:
            raise ValueError("Неизвестное подземелье")
        integer(self.count, 1, 540 // self.dungeon.price)
        integer(self.difficulty, 1, 6)
        integer(self.team, 1, 12)
        if self.dungeon.kind == "ornament" and self.support:
            raise ValueError("Для планарок выберите свой пресет без поддержки")
        if type(self.enabled) is not bool:
            raise ValueError("Проверьте отметку цели")
        if (
            type(self.support) is not str
            or len(self.support) > 32
            or self.support
            and (
                not self.support.isascii()
                or not self.support.isprintable()
                or not any(c.isalpha() for c in self.support)
            )
        ):
            raise ValueError(
                "Укажите английское имя персонажа поддержки или оставьте поле пустым"
            )

    @property
    def dungeon(self):
        return CATALOG[self.id]

    @property
    def label(self):
        return (
            f"{self.dungeon.label} · {ROMAN[self.difficulty]} · отряд {self.team:02d}"
            + (f" · +{self.support}" if self.support else "")
        )


@dataclass(frozen=True)
class Settings:
    targets: tuple[Target, ...] = ()
    session: int = 0
    day: int = 0
    keep: int = 0
    mode: str = "daily"

    @property
    def quick(self):
        return self.mode in QUICK_MODES

    @classmethod
    def single(cls, dungeon, team, count=None):
        d = CATALOG[dungeon]
        limit = 300 // d.price
        n = limit if count is None else integer(count, 1, limit)
        t = Target(d.id, n, d.max_tier, team)
        return cls(
            (t,),
            300 if count is None else n * d.price,
            540,
            0,
            "all" if count is None else "runs",
        )

    def __post_init__(self):
        integer(self.session, 0, 300)
        integer(self.day, 0, 540)
        integer(self.keep, 0, 300)
        if self.mode not in MODES:
            raise ValueError("Выберите режим")
        if (
            not isinstance(self.targets, tuple)
            or len(self.targets) > 20
            or any(not isinstance(t, Target) for t in self.targets)
        ):
            raise ValueError("Допустимо до 20 целей")
        if len({t.id for t in self.targets}) != len(self.targets):
            raise ValueError(
                "Эта цель уже есть в плане. Измените количество в её строке"
            )

        # No plan, including one saved by an older build, can launch a lower tier.
        object.__setattr__(
            self,
            "targets",
            tuple(
                replace(t, difficulty=t.dungeon.max_tier)
                if t.difficulty != t.dungeon.max_tier
                else t
                for t in self.targets
            ),
        )
        if self.quick:
            if len(self.targets) != 1 or not self.targets[0].enabled:
                raise ValueError("Для быстрого фарма выберите одну цель")
            t = self.targets[0]
            if (
                t.support
                or self.keep
                or self.day != 540
                or t.count > 300 // t.dungeon.price
            ):
                raise ValueError("Проверьте параметры быстрого фарма")
            if self.mode == "all" and (
                t.count != 300 // t.dungeon.price or self.session != 300
            ):
                raise ValueError("Неверный расчёт доступной энергии")
            if self.mode == "runs" and self.session != t.count * t.dungeon.price:
                raise ValueError("Неверное количество прохождений")

    def save(self, path=None):
        if path is None:
            path = QUICK_CONFIG if self.quick else CONFIG
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", dir=path.parent, delete=False, encoding="utf-8"
        ) as f:
            json.dump(asdict(self), f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, path)

    @classmethod
    def load(cls, path=CONFIG):
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text())
            data["targets"] = tuple(Target(**row) for row in data["targets"])
            return cls(**data)
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            raise ValueError(
                "План повреждён. Расход заблокирован до сохранения нового плана"
            ) from e


@dataclass(frozen=True)
class Batch:
    target: Target
    count: int

    @property
    def cost(self):
        return self.target.dungeon.price * self.count

    def __post_init__(self):
        integer(self.count, 1, min(self.target.count, self.target.dungeon.maximum))


@dataclass(frozen=True)
class Usage:
    spent: int = 0
    counts: tuple[tuple[int, int], ...] = ()

    def used(self, t):
        return dict(self.counts).get(t.id, 0)


@dataclass(frozen=True)
class Quote:
    config: Settings
    day: str
    account: str
    power: int
    activity: int
    batches: tuple[Batch, ...]

    @property
    def total(self):
        return sum(b.cost for b in self.batches)

    def description(self):
        rows = [
            f"{MODES[self.config.mode]} · {self.activity}/500 · энергия {self.power}/300"
        ]
        for t in self.config.targets:
            if not t.enabled:
                continue
            groups = [b for b in self.batches if b.target == t]
            runs = " + ".join(str(b.count) for b in groups) if groups else "0"
            if len(groups) > 1:
                runs = f"({runs})"
            rows.append(
                f"{t.label} · {runs} × {t.dungeon.price} = {sum(b.cost for b in groups)}"
            )
        rows.append(
            f"До {self.total} энергии · останется не менее {self.power - self.total} при исходном балансе"
        )
        if self.config.mode == "daily":
            rows.append(
                "При 500/500 следующие серии отменяются. Число очков зависит от игры."
            )
        return "\n".join(rows)


def allowed(cfg, usage, balance, session_used, target):
    integer(balance, 0, 300)
    integer(session_used, 0, 300)
    if not target.enabled or target not in cfg.targets:
        return 0
    if cfg.quick:
        # A fresh explicit run is independent of the advanced queue's quotas.
        # The immutable quote still caps subsequent batches in this run.
        energy = max(0, min(balance, cfg.session - session_used))
        requested = max(0, target.count - session_used // target.dungeon.price)
    else:
        energy = max(
            0,
            min(balance - cfg.keep, cfg.session - session_used, cfg.day - usage.spent),
        )
        requested = max(0, target.count - usage.used(target))
    return plan_paid_batch(requested, energy, target.dungeon.price)[0]


def schedule(cfg, usage, balance, activity):
    integer(balance, 0, 300)
    integer(activity, 0, 500)
    if cfg.mode == "daily" and activity >= 500:
        return ()
    result = []
    used = 0
    for t in cfg.targets:
        left = allowed(cfg, usage, balance - used, used, t)
        # Short batches let the game update its training meter between fights.
        cap = (
            t.dungeon.maximum
            if cfg.mode != "daily"
            else (3 if t.dungeon.price == 10 else 1)
        )
        while left:
            batch = Batch(t, min(left, cap))
            result.append(batch)
            used += batch.cost
            left -= batch.count
    return tuple(result)
