"""观察构建 v2：新增技能冷却/二段窗口/强化普攻/惩戒/闪现/装备/控制状态。"""
from __future__ import annotations

from typing import Any

import numpy as np

from entities import Hero, dist
from engine.game_state import GameState
from engine.vision_engine import VisionEngine
from engine.map_engine import GameMap

# 观察向量布局（固定长度）：
# self: 24  [x, y, hp, mana, level, gold, attack_cd, disabled, in_bush, alive,
#            skill1_cd, skill2_cd, ult_cd, skill1_window, enhanced_basic,
#            smite_cd, flash_cd, basic_count, jungle_stacks, n_items,
#            execute_cd, guard_immune, revive_charges, skill_points]
# per-enemy-hero (2): 6*2 [visible, x, y, hp, last_seen_x, last_seen_y]
# monsters (8): 8*4 [alive, dx, dy, hp_ratio]
# towers (6): 6*4 [alive, dx, dy, hp_ratio]
# bases (2): 2*4 [alive, dx, dy, hp_ratio]
# minions (最近 6): 6*4 [敌我, dx, dy, hp_ratio]
# global: 3 [game_time_norm, team_gold_diff, team_kills_diff]
N_ENEMY_HEROES = 2
N_MONSTERS = 8
N_TOWERS = 6
N_BASES = 2
N_MINIONS = 6
SELF_DIM = 24
OBS_DIM = SELF_DIM + N_ENEMY_HEROES * 6 + N_MONSTERS * 4 + N_TOWERS * 4 \
    + N_BASES * 4 + N_MINIONS * 4 + 3


def _norm_cd(v: float, max_v: float) -> float:
    return min(1.0, v / max_v) if max_v > 0 else 0.0


def build_observation(state: GameState, hero: Hero, vision: VisionEngine,
                      game_map: GameMap) -> np.ndarray:
    obs = np.zeros(OBS_DIM, dtype=np.float32)
    w, h = game_map.width, game_map.height
    i = 0
    # self
    obs[i:i + SELF_DIM] = [
        hero.x / w, hero.y / h, hero.hp / hero.max_hp,
        hero.mana / max(1.0, hero.max_mana), hero.level / 15.0,
        min(hero.gold, 10000) / 10000,
        _norm_cd(hero.attack_cd, 1.0),
        1.0 if hero.disabled else 0.0,
        1.0 if game_map.in_bush(hero.x, hero.y) else 0.0,
        1.0 if hero.alive else 0.0,
        _norm_cd(hero.skill_state.get("skill1", {}).get("cd", 0.0), 8.0),
        _norm_cd(hero.skill_state.get("skill2", {}).get("cd", 0.0), 6.0),
        _norm_cd(hero.skill_state.get("ultimate", {}).get("cd", 0.0), 30.0),
        _norm_cd(hero.skill1_window, 5.0),
        1.0 if (hero.enhanced_basic is not None
                and state.game_time <= hero.enhanced_basic["until"]) else 0.0,
        _norm_cd(hero.smite_cd, 30.0),
        _norm_cd(hero.flash_cd, 120.0),
        hero.basic_attack_count / 4.0,
        hero.jungle_stacks / 25.0,
        len(hero.inventory) / 6.0,
        _norm_cd(hero.execute_cd, 60.0),
        _norm_cd(hero.guard_immune, 1.0),
        hero.revive_charges / 2.0,
        min(1.0, hero.skill_points / 2.0),
    ]
    i += SELF_DIM
    # enemy heroes
    enemies = [e for e in state.heroes if e.team != hero.team]
    for e in enemies[:N_ENEMY_HEROES]:
        in_bush = game_map.in_bush(e.x, e.y)
        visible = vision.visible_to_hero(hero, e.x, e.y, in_bush) and e.alive
        if visible:
            obs[i:i + 6] = [1.0, e.x / w, e.y / h, e.hp / e.max_hp, e.x / w, e.y / h]
        else:
            ls = hero.last_seen.get(e.hero_id)
            if ls and e.alive:
                obs[i:i + 6] = [0.0, 0.0, 0.0, 0.0, ls["x"] / w, ls["y"] / h]
        i += 6
    # monsters
    for m in state.monsters[:N_MONSTERS]:
        if m.alive:
            obs[i:i + 4] = [1.0, (m.x - hero.x) / w, (m.y - hero.y) / h,
                            m.hp / m.max_hp]
        i += 4
    # towers
    for t in state.towers[:N_TOWERS]:
        obs[i:i + 4] = [1.0 if t.alive else 0.0, (t.x - hero.x) / w,
                        (t.y - hero.y) / h, t.hp / t.max_hp]
        i += 4
    # bases
    for b in state.bases[:N_BASES]:
        obs[i:i + 4] = [1.0 if b.alive else 0.0, (b.x - hero.x) / w,
                        (b.y - hero.y) / h, b.hp / b.max_hp]
        i += 4
    # minions
    minions = sorted(state.minions,
                     key=lambda m: dist(hero.x, hero.y, m.x, m.y))[:N_MINIONS]
    for m in minions:
        obs[i:i + 4] = [1.0 if m.team != hero.team else -1.0,
                        (m.x - hero.x) / w, (m.y - hero.y) / h,
                        m.hp / m.max_hp]
        i += 4
    # global
    blue_gold = sum(h.gold for h in state.heroes if h.team == "blue")
    red_gold = sum(h.gold for h in state.heroes if h.team == "red")
    blue_kills = sum(h.kills for h in state.heroes if h.team == "blue")
    red_kills = sum(h.kills for h in state.heroes if h.team == "red")
    sign = 1.0 if hero.team == "blue" else -1.0
    obs[i:i + 3] = [state.game_time / 300.0,
                    sign * (blue_gold - red_gold) / 10000,
                    sign * (blue_kills - red_kills) / 10]
    return obs


def observation_dict(state: GameState, hero: Hero, vision: VisionEngine,
                     game_map: GameMap) -> dict[str, Any]:
    """结构化观察（调试/回放用）。"""
    enemies = []
    for e in state.heroes:
        if e.team == hero.team:
            continue
        in_bush = game_map.in_bush(e.x, e.y)
        visible = vision.visible_to_hero(hero, e.x, e.y, in_bush) and e.alive
        entry = {"hero": e.hero_id, "visible": visible}
        if visible:
            entry.update({"x": e.x, "y": e.y, "hp": e.hp, "level": e.level})
        else:
            ls = hero.last_seen.get(e.hero_id)
            if ls:
                entry.update({"last_seen_x": ls["x"], "last_seen_y": ls["y"],
                              "last_seen_time": ls["time"]})
        enemies.append(entry)
    return {
        "self": {"hero": hero.hero_id, "x": hero.x, "y": hero.y, "hp": hero.hp,
                 "mana": hero.mana, "level": hero.level, "gold": hero.gold,
                 "alive": hero.alive, "skill_cds": {
                     k: v.get("cd", 0.0) for k, v in hero.skill_state.items()},
                 "smite_cd": hero.smite_cd, "flash_cd": hero.flash_cd,
                 "enhanced_basic": hero.enhanced_basic is not None,
                 "skill1_window": hero.skill1_window,
                 "items": list(hero.inventory)},
        "enemies": enemies,
        "jungle_monsters": [{"camp": m.camp_id, "alive": m.alive, "x": m.x,
                             "y": m.y, "hp": m.hp} for m in state.monsters],
        "towers": [{"id": t.tower_id, "team": t.team, "alive": t.alive,
                    "hp": t.hp} for t in state.towers],
        "objectives": [{"id": b.base_id, "team": b.team, "alive": b.alive,
                        "hp": b.hp} for b in state.bases],
        "game_time": state.game_time,
    }
