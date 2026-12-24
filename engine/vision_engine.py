"""视野引擎：区分真实状态与 AI 可观测状态。"""
from __future__ import annotations

from typing import Any

from entities import Hero, dist
from engine.map_engine import GameMap


class VisionEngine:
    def __init__(self, game_map: GameMap, vision_cfg: dict[str, Any]):
        self.map = game_map
        self.hero_vision = vision_cfg.get("hero", 20.0)
        self.tower_vision = vision_cfg.get("tower", 15.0)

    def visible_to_hero(self, observer: Hero, tx: float, ty: float,
                        target_in_bush: bool) -> bool:
        """英雄视野：距离 + 草丛规则（目标在草丛且观察者不在同一草丛则不可见）。"""
        if not observer.alive:
            return False
        d = dist(observer.x, observer.y, tx, ty)
        if d > self.hero_vision:
            return False
        if target_in_bush:
            # 同草丛才可见
            if self.map.in_bush(observer.x, observer.y):
                ob = next((b for b in self.map.bushes
                           if dist(observer.x, observer.y, b["x"], b["y"]) <= b["radius"]), None)
                tg = next((b for b in self.map.bushes
                           if dist(tx, ty, b["x"], b["y"]) <= b["radius"]), None)
                return ob is not None and tg is not None and ob is tg
            return False
        return True

    def visible_to_team(self, team: str, tx: float, ty: float,
                        target_in_bush: bool, heroes: list[Hero],
                        towers: list[Any], bases: list[Any]) -> bool:
        for h in heroes:
            if h.team == team and self.visible_to_hero(h, tx, ty, target_in_bush):
                return True
        for t in towers:
            if t.team == team and t.alive and dist(t.x, t.y, tx, ty) <= self.tower_vision \
                    and not (target_in_bush and not self.map.in_bush(t.x, t.y)):
                return True
        for b in bases:
            if b.team == team and b.alive and dist(b.x, b.y, tx, ty) <= self.tower_vision:
                return True
        return False
