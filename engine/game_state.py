"""游戏状态容器：聚合所有实体与全局状态。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from entities import Hero, Monster, Minion, Tower, Base


@dataclass
class GameState:
    game_time: float = 0.0
    tick: float = 0.1
    heroes: list[Hero] = field(default_factory=list)
    monsters: list[Monster] = field(default_factory=list)
    minions: list[Minion] = field(default_factory=list)
    towers: list[Tower] = field(default_factory=list)
    bases: list[Base] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    winner: str | None = None
    end_reason: str | None = None
    rng_seed: int | None = None

    def heroes_of(self, team: str) -> list[Hero]:
        return [h for h in self.heroes if h.team == team]

    def alive_enemies_of(self, team: str) -> list[Hero]:
        return [h for h in self.heroes if h.team != team and h.alive]

    def push_event(self, ev: dict[str, Any]) -> None:
        ev["t"] = self.game_time
        self.events.append(ev)
