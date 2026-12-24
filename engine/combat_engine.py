"""战斗引擎：技能释放、伤害结算、控制效果。"""
from __future__ import annotations

from typing import Any

from entities import Hero, Monster, Minion, Tower, Base, dist


class CombatEngine:
    def __init__(self, rules: dict[str, Any]):
        self.rules = rules

    # ---------- 技能 ----------
    def can_cast(self, hero: Hero, skill: str) -> bool:
        st = hero.skill_state.get(skill)
        if st is None:
            return False
        if st.get("charges", 1) <= 0 and st.get("cd", 0.0) > 0:
            return False
        cfg = hero.config["skills"][skill]
        return hero.mana >= cfg["mana_cost"] and not hero.stunned and hero.alive

    def cast_skill(self, hero: Hero, skill: str, target_x: float, target_y: float,
                   enemies: list) -> list[dict[str, Any]]:
        """释放技能，返回事件列表。目标点用于位移方向/范围中心。"""
        events: list[dict[str, Any]] = []
        if not self.can_cast(hero, skill):
            events.append({"type": "skill_fail", "hero": hero.hero_id, "skill": skill})
            return events
        cfg = hero.config["skills"][skill]
        hero.mana -= cfg["mana_cost"]
        st = hero.skill_state[skill]
        if "charges" in st:
            st["charges"] -= 1
            if st.get("cd", 0.0) <= 0:
                st["cd"] = cfg.get("charge_regen", cfg["cooldown"])
        else:
            st["charges"] = 0
            st["cd"] = cfg["cooldown"]

        events.append({"type": "skill_cast", "hero": hero.hero_id, "skill": skill,
                       "x": hero.x, "y": hero.y})
        # 位移
        dash = cfg.get("dash_distance", 0.0)
        if dash > 0:
            d = dist(hero.x, hero.y, target_x, target_y)
            if d > 1e-6:
                step = min(dash, d)
                hero.x += (target_x - hero.x) / d * step
                hero.y += (target_y - hero.y) / d * step
        # 伤害与控制
        dmg = cfg.get("damage", 0.0)
        aoe = cfg.get("aoe_radius", 0.0)
        ctrl = cfg.get("control")
        if aoe > 0:
            cx, cy = hero.x, hero.y
            for e in enemies:
                if e.alive and dist(cx, cy, e.x, e.y) <= aoe + e.radius:
                    died = e.take_damage(dmg)
                    self._apply_control(e, ctrl)
                    events.append(self._hit_event(e, dmg, died, hero))
        elif dmg > 0:
            # 单体：最近敌人
            targets = [e for e in enemies if e.alive]
            if targets:
                t = min(targets, key=lambda e: dist(hero.x, hero.y, e.x, e.y))
                died = t.take_damage(dmg)
                self._apply_control(t, ctrl)
                events.append(self._hit_event(t, dmg, died, hero))
        return events

    def _apply_control(self, entity: Any, ctrl: dict[str, Any] | None) -> None:
        if not ctrl or not isinstance(entity, Hero):
            return
        c = entity.control
        c[ctrl["type"]] = c.get(ctrl["type"], 0.0) + ctrl["duration"]

    def _hit_event(self, target: Any, dmg: float, died: bool, source: Hero) -> dict:
        return {"type": "skill_hit", "target": _id_of(target), "damage": dmg,
                "killed": died, "source": source.hero_id}

    # ---------- 普攻结算（由 GameEngine 调用） ----------
    def basic_attack(self, attacker: Hero, target: Any) -> bool:
        return attacker.try_attack(target, 0.0)


def _id_of(e: Any) -> str:
    return getattr(e, "hero_id", None) or getattr(e, "camp_id", None) \
        or getattr(e, "tower_id", None) or getattr(e, "base_id", None) or ""
