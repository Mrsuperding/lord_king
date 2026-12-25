"""伤害结算管线：加成 → 暴击 → 穿透/抗性 → 增减伤 → 护盾 → 吸血 → 事件。

公式（王者荣耀口径）：
  有效护甲 = max(0, armor - 固定穿透) × (1 - 百分比穿透)
  减伤 = 有效护甲 / (602 + 有效护甲)
  真实伤害无视抗性；技能不暴击；韧性缩短硬控。
"""
from __future__ import annotations

import random
from typing import Any, Callable

from entities import Entity, Hero, apply_control

RNG = random.Random()


def compute_damage(attacker: Any, target: Entity, raw: float, *,
                   damage_type: str = "physical",
                   is_basic: bool = False,
                   can_crit: bool = True,
                   control: dict[str, Any] | None = None,
                   rng: random.Random | None = None) -> float:
    """完整伤害管线，返回实际扣血量。"""
    r = rng or RNG
    dmg = raw

    # 1) 暴击：仅普攻
    if is_basic and can_crit and getattr(attacker, "crit_rate", 0.0) > 0:
        if r.random() < attacker.crit_rate:
            dmg *= getattr(attacker, "crit_dmg", 2.0)

    # 2) 穿透 + 抗性
    if damage_type == "physical":
        armor = max(0.0, getattr(target, "armor", 0.0)
                    - getattr(attacker, "armor_pen_flat", 0.0))
        armor *= (1.0 - getattr(attacker, "armor_pen_pct", 0.0))
        reduction = armor / (602.0 + armor)
    elif damage_type == "magical":
        mr = max(0.0, getattr(target, "mr", 0.0)
                 - getattr(attacker, "magic_pen_flat", 0.0))
        mr *= (1.0 - getattr(attacker, "magic_pen_pct", 0.0))
        reduction = mr / (602.0 + mr)
    else:  # 真实伤害
        reduction = 0.0
    dmg *= (1.0 - reduction)

    # 3) 目标减伤（大招/装备）
    dmg *= (1.0 - getattr(target, "damage_reduction", 0.0))

    # 4) 护盾吸收
    if target.shield > 0:
        absorbed = min(target.shield, dmg)
        target.shield -= absorbed
        dmg -= absorbed

    # 5) 扣血
    target.hp = max(0.0, target.hp - dmg)
    if target.hp <= 0:
        target.alive = False

    # 6) 吸血（普攻走物理吸血，技能走技能吸血）
    if isinstance(attacker, Hero) and attacker.alive:
        rate = attacker.lifesteal if is_basic else attacker.spell_lifesteal
        if rate > 0:
            attacker.heal(dmg * rate)

    # 7) 控制
    if control:
        apply_control(target, control["type"], control.get("duration", 0.0))

    return dmg


def skill_damage(attacker: Hero, base: float, ad_ratio: float,
                 damage_type: str = "physical") -> float:
    """技能基础伤害 + 加成（韩信用 bonus_ad）。"""
    if damage_type == "physical":
        return base + (attacker.bonus_ad + attacker.attack) * ad_ratio
    return base + attacker.ap * ad_ratio
