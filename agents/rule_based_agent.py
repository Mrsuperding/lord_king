"""规则 Agent：基础行为逻辑（刷野/进攻/撤退），返回引擎动作字典。"""
from __future__ import annotations

import random
from typing import Any

from entities import Hero, dist
from engine.game_engine import GameEngine


class RuleBasedAgent:
    """简单但合理的策略：
    - 血量低 → 撤退回基地
    - 附近有可击杀敌方英雄 → 技能+普攻
    - 附近有野怪 → 攻击野怪（明确指定目标类型）
    - 否则 → 前往最近野怪营地
    - 无野怪 → 推线
    """

    def __init__(self, seed: int | None = None, low_hp_ratio: float = 0.3):
        self.rng = random.Random(seed)
        self.low_hp_ratio = low_hp_ratio

    def _next_item(self, eng, hero) -> str | None:
        """按预设出装顺序返回下一件买得起的装备。"""
        from environment.action_space import BUILD_ORDER
        for iid in BUILD_ORDER:
            if iid in hero.inventory:
                continue
            item = eng.items_cfg.get(iid, {})
            price = item.get("price", item.get("total_price", 0))
            # 合成件需先有小件
            recipe = item.get("recipe", [])
            if recipe and any(c not in hero.inventory for c in recipe):
                continue
            if hero.gold >= price:
                return iid
            return None  # 攒钱买下一件
        return None

    def reset(self) -> None:
        pass

    def act(self, env) -> dict[str, Any]:
        eng = env._engine
        hero = eng.player
        if not hero.alive:
            return {"type": "wait"}
        # 0. 有技能点先加点
        if hero.skill_points > 0:
            return {"type": "upgrade_skill", "skill": None}
        # 0.5 金币够下一件装备且在基地附近 → 购买
        next_item = self._next_item(eng, hero)
        if next_item is not None:
            base = next(b for b in eng.state.bases if b.team == hero.team)
            if dist(hero.x, hero.y, base.x, base.y) < 5.0:
                return {"type": "buy", "item": next_item}
            return {"type": "retreat"}
        # 1. 低血撤退
        if hero.hp / hero.max_hp < self.low_hp_ratio:
            return {"type": "retreat"}
        # 2. 附近低血敌方英雄 → 技能+普攻
        for e in eng.state.heroes:
            if e.team != hero.team and e.alive:
                d = dist(hero.x, hero.y, e.x, e.y)
                if d < 10 and e.hp < hero.effective_attack * 3:
                    if eng.combat.can_cast(hero, "ultimate") and d < 8:
                        return {"type": "skill", "skill": "ultimate",
                                "target": (e.x, e.y)}
                    if eng.combat.can_cast(hero, "skill1") and d > hero.attack_range:
                        return {"type": "skill", "skill": "skill1",
                                "target": (e.x, e.y)}
                    if eng.combat.can_cast(hero, "skill2"):
                        return {"type": "skill", "skill": "skill2",
                                "target": (e.x, e.y)}
                    if d <= hero.attack_range:
                        return {"type": "attack", "target_id": e.hero_id}
                    return {"type": "move", "target": (e.x, e.y)}
        # 3. 攻击范围内野怪；惩戒可用且野怪残血时优先惩戒
        in_range = [m for m in eng.state.monsters if m.alive
                    and dist(hero.x, hero.y, m.x, m.y) <= hero.attack_range + 1]
        if in_range:
            target = min(in_range, key=lambda m: m.hp)
            if eng.combat.can_smite(hero) and target.hp <= 1500:
                return {"type": "smite", "target_id": target.camp_id}
            return {"type": "attack", "target_kind": "monster"}
        # 4. 前往最近野怪
        alive = [m for m in eng.state.monsters if m.alive]
        if alive:
            target = min(alive, key=lambda m: dist(hero.x, hero.y, m.x, m.y))
            return {"type": "move", "target": (target.x, target.y)}
        # 5. 推线（攻击敌方塔）
        return {"type": "attack", "target_kind": "tower"}
