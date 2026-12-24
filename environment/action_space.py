"""动作空间：离散动作 + 技能目标扩展。"""
from __future__ import annotations

from typing import Any

import numpy as np

# 基础离散动作（第一版）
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
}

N_ACTIONS = len(ACTIONS)

# 技能目标方向偏移（相对英雄位置，单位：地图格）
SKILL_TARGET_OFFSET = 6.0


def decode_action(action: int, hero_x: float, hero_y: float,
                  map_w: float, map_h: float) -> dict[str, Any]:
    """把离散动作编号解码为引擎动作字典。"""
    name = ACTIONS[int(action)]
    if name == "wait":
        return {"type": "wait"}
    if name == "move_up":
        return {"type": "move", "target": (hero_x, min(map_h, hero_y + 3.0))}
    if name == "move_down":
        return {"type": "move", "target": (hero_x, max(0.0, hero_y - 3.0))}
    if name == "move_left":
        return {"type": "move", "target": (max(0.0, hero_x - 3.0), hero_y)}
    if name == "move_right":
        return {"type": "move", "target": (min(map_w, hero_x + 3.0), hero_y)}
    if name == "attack":
        return {"type": "attack", "target_id": None}
    if name == "skill1":
        # 一技能：朝最近敌人方向位移（若无可视敌人则朝敌方基地）
        return {"type": "skill", "skill": "skill1", "target": None}
    if name == "skill2":
        return {"type": "skill", "skill": "skill2", "target": None}
    if name == "ultimate":
        return {"type": "skill", "skill": "ultimate", "target": None}
    if name == "retreat":
        return {"type": "retreat"}
    return {"type": "wait"}


def resolve_skill_target(action: dict[str, Any], hero, fallback) -> tuple[float, float]:
    """技能目标点：优先最近可见敌人，否则朝敌方基地方向。"""
    if action.get("target") is not None:
        return action["target"]
    return fallback
