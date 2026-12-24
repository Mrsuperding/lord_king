"""敌方 AI：驱动红方英雄的基础行为逻辑。"""
from __future__ import annotations

import random
from typing import Any

from entities import Hero, dist
from engine.game_engine import GameEngine


class EnemyAgent:
    """红方英雄行为：分路活动、攻击附近目标、反击、低血撤退、推塔。"""

    def __init__(self, seed: int | None = None, low_hp_ratio: float = 0.3):
        self.rng = random.Random(seed)
        self.low_hp_ratio = low_hp_ratio
        self.lane = "mid"

    def reset(self) -> None:
        pass

    def act(self, engine: GameEngine, hero: Hero) -> dict[str, Any]:
        if not hero.alive:
            return {"type": "wait"}
        # 低血撤退
        if hero.hp / hero.max_hp < self.low_hp_ratio:
            return {"type": "retreat"}
        # 附近敌方英雄（含韩信）→ 攻击/技能
        for e in engine.state.heroes:
            if e.team != hero.team and e.alive:
                d = dist(hero.x, hero.y, e.x, e.y)
                if d < 12:
                    if engine.combat.can_cast(hero, "skill1") and d > hero.attack_range:
                        return {"type": "skill", "skill": "skill1",
                                "target": (e.x, e.y)}
                    if engine.combat.can_cast(hero, "skill2") and d < 8:
                        return {"type": "skill", "skill": "skill2",
                                "target": (e.x, e.y)}
                    if d <= hero.attack_range:
                        return {"type": "attack", "target_id": e.hero_id}
                    return {"type": "move", "target": (e.x, e.y)}
        # 攻击范围内敌方小兵/野怪
        for m in engine.state.minions:
            if m.team != hero.team and m.alive \
                    and dist(hero.x, hero.y, m.x, m.y) <= hero.attack_range + 1:
                return {"type": "attack", "target_id": None}
        for m in engine.state.monsters:
            if m.alive and dist(hero.x, hero.y, m.x, m.y) <= hero.attack_range + 1:
                return {"type": "attack", "target_id": None}
        # 沿分路推进（攻击沿途塔）
        wps = list(reversed(engine.map.lane_waypoints(self.lane)))
        for wp in wps:
            if dist(hero.x, hero.y, wp[0], wp[1]) > 3.0:
                return {"type": "move", "target": wp}
        return {"type": "wait"}
