"""动作空间 v2：离散动作 + 技能目标扩展 + 召唤师技能 + 购买。"""
from __future__ import annotations

from typing import Any

# 离散动作（RL 用）
ACTIONS: dict[int, str] = {
    0: "wait",
    1: "move_up",
    2: "move_down",
    3: "move_left",
    4: "move_right",
    5: "attack",
    6: "skill1",
    7: "skill2",
    8: "ultimate",
    9: "retreat",
    10: "smite",      # 惩戒：最近野怪
    11: "flash",      # 闪现：朝最近敌人/敌方基地
    12: "buy",        # 购买：按预设出装顺序
    13: "execute",    # 终结：最近敌方英雄
    14: "upgrade_skill",  # 加点：主一副二
}

N_ACTIONS = len(ACTIONS)

# 韩信预设出装顺序（buy 动作按此购买）
BUILD_ORDER = ["chase_blade", "resistance_boots", "shadow_axe",
               "trinity_force", "endless_blade", "bloodweeper"]


def decode_action(action: int, hero, map_w: float, map_h: float,
                  engine=None) -> dict[str, Any]:
    """把离散动作编号解码为引擎动作字典。"""
    name = ACTIONS[int(action)]
    if name == "wait":
        return {"type": "wait"}
    if name == "move_up":
        return {"type": "move", "target": (hero.x, min(map_h, hero.y + 3.0))}
    if name == "move_down":
        return {"type": "move", "target": (hero.x, max(0.0, hero.y - 3.0))}
    if name == "move_left":
        return {"type": "move", "target": (max(0.0, hero.x - 3.0), hero.y)}
    if name == "move_right":
        return {"type": "move", "target": (min(map_w, hero.x + 3.0), hero.y)}
    if name == "attack":
        return {"type": "attack", "target_id": None}
    if name == "skill1":
        return {"type": "skill", "skill": "skill1", "target": None}
    if name == "skill2":
        return {"type": "skill", "skill": "skill2", "target": None}
    if name == "ultimate":
        return {"type": "skill", "skill": "ultimate", "target": None}
    if name == "retreat":
        return {"type": "retreat"}
    if name == "smite":
        return {"type": "smite", "target_kind": "monster"}
    if name == "flash":
        return {"type": "flash", "target": None}
    if name == "buy":
        return {"type": "buy", "item": None}  # 由 env 填充
    if name == "execute":
        return {"type": "execute", "target_kind": "hero"}
    if name == "upgrade_skill":
        return {"type": "upgrade_skill", "skill": None}  # 由 env 填充
    return {"type": "wait"}
