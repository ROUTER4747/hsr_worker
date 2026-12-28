"""Mobile menu links. Reverse BFS as in StarRailCopilot's Page.init_connection.
https://github.com/LmeSzinc/StarRailCopilot/blob/16f49e3192099f51e1be064289857a6c043d7018/tasks/base/page.py
Only navigation belongs here. Rewards, combat and confirmations are not edges.
"""

from collections import deque
from dataclasses import dataclass

from screens import (
    ACH,
    ASSIGN,
    CALENDAR,
    DAILY,
    EVENTS,
    GUIDE,
    INDEX,
    MAIL,
    MENU,
    OPTIONS,
    PASS,
    PROFILE,
    WORLD,
    XP,
)


@dataclass(frozen=True)
class Link:
    key: str
    destination: str
    cut: float = 0.87
    # Alternative landing screens are observed, never assumed to be shortcuts.
    alternatives: tuple[str, ...] = ()


def back(page, *alternatives):
    return Link("CLOSE", page, 0.83, alternatives)


GUIDE_TABS = (DAILY, INDEX, GUIDE)
TRAIN = Link("TO_TRAIN", DAILY, 0.83)
SURVIVAL = Link("TO_INDEX", INDEX, 0.83)
LINKS = {
    WORLD: (
        Link("MAIN_GOTO_MENU", MENU),
        Link("MAIN_GOTO_EVENT", EVENTS, alternatives=(CALENDAR,)),
        Link("MAIN_GOTO_GUIDE", GUIDE, 0.86, alternatives=(DAILY, INDEX)),
        Link("MAIN_GOTO_BATTLE_PASS", PASS, alternatives=(XP,)),
    ),
    ACH: (back(MENU, WORLD),),
    MENU: (
        Link("ACH_MENU", ACH, 0.91),
        Link("MENU_GOTO_MAIL", MAIL, 0.79),
        Link("MENU_GOTO_ASSIGNMENT", ASSIGN, 0.88),
        Link("MENU_EVENTS_EN", EVENTS, 0.94, alternatives=(CALENDAR,)),
        Link("MENU_PASS_EN", PASS, 0.94, (XP,)),
        Link("MENU_TO_PROFILE", OPTIONS, 0.82),
        back(WORLD),
    ),
    OPTIONS: (Link("PROFILE_EN", PROFILE),),
    MAIL: (back(MENU, WORLD),),
    ASSIGN: (back(MENU, WORLD),),
    PROFILE: (back(MENU, WORLD),),
    EVENTS: (Link("GIFTS", CALENDAR, 0.84), back(WORLD, MENU)),
    CALENDAR: (back(EVENTS, WORLD, MENU),),
    GUIDE: (TRAIN, SURVIVAL, back(WORLD)),
    DAILY: (SURVIVAL, back(WORLD)),
    INDEX: (TRAIN, back(WORLD)),
    PASS: (Link("MISSIONS_CLICK", XP, 0.82), back(WORLD, MENU)),
    XP: (Link("REWARDS_CLICK", PASS, 0.82), back(WORLD, MENU)),
}


def next_link(source, goals, *, unavailable=()):
    """First tap on a shortest path to any goal. Recompute after each landing."""
    queue = deque(goals)
    seen = set(goals)
    if source in seen:
        return None
    while queue:
        dest = queue.popleft()
        for page, links in LINKS.items():
            if page in seen:
                continue
            for link in links:
                if link.destination != dest or (
                    page == source and link.key in unavailable
                ):
                    continue
                if page == source:
                    return link
                seen.add(page)
                queue.append(page)
                break
    raise ValueError(f"No route from “{source}”")
