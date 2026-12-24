"""奖励模块：独立于游戏核心逻辑，参数全部可配置。"""
from __future__ import annotations

from typing import Any

from entities import Hero


class RewardCalculator:
    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg

    def reset(self, hero: Hero) -> None:
        self._last_gold = hero.gold
        self._last_xp = hero.xp
        self._last_kills = hero.kills
        self._last_deaths = hero.deaths
        self._last_monster_kills = hero.monster_kills
        self._last_minion_kills = hero.minion_kills
        self._last_tower_kills = hero.tower_kills

    def compute(self, hero: Hero, events: list[dict[str, Any]],
                done: bool, winner: str | None, dt: float) -> float:
        c = self.cfg
        r = 0.0
        # 击杀/死亡差分
        r += (hero.kills - self._last_kills) * c["kill"]
        r += (hero.deaths - self._last_deaths) * c["death"]
        r += (hero.monster_kills - self._last_monster_kills) * c["monster_kill"]
        r += (hero.minion_kills - self._last_minion_kills) * c["minion_kill"]
        r += (hero.tower_kills - self._last_tower_kills) * c["tower_destroy"]
        # 经济/经验增长
        r += max(0.0, hero.gold - self._last_gold) * c["gold_delta"]
        r += max(0.0, hero.xp - self._last_xp) * c["xp_delta"]
        # 无意义死亡：死亡时等级落后且无击杀
        if hero.deaths > self._last_deaths and hero.kills == 0 \
                and hero.monster_kills < 3:
            r += c["meaningless_death"]
        # 无效移动惩罚由 env 层根据位置变化判断
        # 终局
        if done and winner is not None:
            r += c["win"] if winner == hero.team else c["lose"]
        r += c.get("time_penalty", 0.0) * dt
        # 更新基线
        self._last_gold = hero.gold
        self._last_xp = hero.xp
        self._last_kills = hero.kills
        self._last_deaths = hero.deaths
        self._last_monster_kills = hero.monster_kills
        self._last_minion_kills = hero.minion_kills
        self._last_tower_kills = hero.tower_kills
        return r
