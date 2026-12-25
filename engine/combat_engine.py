"""战斗引擎 v2：韩信真实技能机制。

- 被动「杀意之枪」：第 4 次普攻击飞 + 额外伤害 + 吸血；技能命中加攻速
- 一技能「无情冲锋」：首段击飞，5s 二段窗口（二段不击飞）
- 二技能「背水一战」：后跳 + 3s 强化普攻（横扫 AOE，不重置被动计数）
- 大招「国士无双」：4 段伤害（tick 结算），最后一段击飞，期间霸体 + 30% 减伤
- 惩戒/闪现（召唤师技能）
"""
from __future__ import annotations

from typing import Any

from entities import Hero, Monster, Minion, Tower, Base, dist, apply_control
from engine.damage_pipeline import compute_damage, skill_damage


class CombatEngine:
    def __init__(self, rules: dict[str, Any], rng=None, items_cfg: dict | None = None,
                 summoners_cfg: dict | None = None):
        self.rules = rules
        self.items_cfg = items_cfg or {}
        self.summoners_cfg = summoners_cfg or {}
        self._game_time = 0.0  # 由引擎每帧同步
        import random
        self.rng = rng or random.Random()

    # ---------- 装备被动查询 ----------
    def _has_passive(self, hero: Hero, pid: str) -> dict | None:
        """返回英雄身上指定唯一被动的配置（同名唯一只生效一个）。"""
        seen: set[str] = set()
        for iid in hero.inventory:
            item = self.items_cfg.get(iid)
            if not item:
                continue
            for p in item.get("passives", []):
                if p["id"] == pid and pid not in seen:
                    seen.add(pid)
                    return p
        return None

    def _monster_amp(self, hero: Hero) -> float:
        p = self._has_passive(hero, "hunt")
        return p["monster_damage_amp"] if p else 0.0

    def _breaker_amp(self, hero: Hero, target: Any) -> float:
        """破军：对生命低于 50% 的敌人 +30% 伤害。"""
        p = self._has_passive(hero, "breaker")
        if p and target.hp / target.max_hp < p["low_hp_threshold"]:
            return p["low_hp_amp"]
        return 0.0

    # ---------- 技能可用性 ----------
    def can_cast(self, hero: Hero, skill: str) -> bool:
        st = hero.skill_state.get(skill)
        if st is None:
            return False
        lvl = hero.skill_levels.get(skill, 0)
        if lvl <= 0:
            return False
        # 一技能二段窗口期间始终可放（不查冷却）
        if skill == "skill1" and hero.skill1_window > 0:
            return hero.mana >= self._mana_cost(hero, skill) and hero.alive \
                and not hero.disabled
        if st.get("cd", 0.0) > 0:
            return False
        return hero.mana >= self._mana_cost(hero, skill) and hero.alive \
            and not hero.disabled

    def _mana_cost(self, hero: Hero, skill: str) -> float:
        return hero.config["skills"][skill]["mana_cost"]

    def _lvl_value(self, hero: Hero, skill: str, key: str) -> float:
        cfg = hero.config["skills"][skill]
        lvl = hero.skill_levels.get(skill, 1)
        return cfg["levels"][key][lvl - 1]

    def _cdr(self, hero: Hero) -> float:
        return min(0.40, hero.cdr)

    # ---------- 技能释放 ----------
    def cast_skill(self, hero: Hero, skill: str, target_x: float, target_y: float,
                   enemies: list, game_time: float) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        if not self.can_cast(hero, skill):
            events.append({"type": "skill_fail", "hero": hero.hero_id, "skill": skill})
            return events
        cfg = hero.config["skills"][skill]
        hero.mana -= cfg["mana_cost"]
        events.append({"type": "skill_cast", "hero": hero.hero_id, "skill": skill,
                       "x": hero.x, "y": hero.y})
        # 宗师强击：放技能后 2s 内下次普攻强化
        spellblade = self._has_passive(hero, "spellblade")
        if spellblade and hero.spellblade_cd <= 0:
            hero.spellblade_buff = spellblade["ms_duration"]
            hero.spellblade_cd = spellblade["cooldown"]

        if skill == "skill1":
            events += self._cast_skill1(hero, target_x, target_y, enemies)
        elif skill == "skill2":
            events += self._cast_skill2(hero, target_x, target_y, enemies,
                                        game_time)
        elif skill == "ultimate":
            events += self._cast_ultimate(hero, target_x, target_y, enemies)
        return events

    # 一技能：两段冲锋
    def _cast_skill1(self, hero: Hero, tx: float, ty: float,
                     enemies: list) -> list[dict]:
        events = []
        cfg = hero.config["skills"]["skill1"]
        dmg = skill_damage(hero, self._lvl_value(hero, "skill1", "damage"),
                           cfg["ad_ratio"])
        # 位移
        self._dash(hero, tx, ty, cfg["dash_distance"])
        # 命中：冲锋路径附近敌人
        first = hero.skill1_window <= 0
        knockup = cfg["first_knockup"] if first else 0.0
        for e in enemies:
            if e.alive and dist(hero.x, hero.y, e.x, e.y) <= 3.0 + e.radius:
                ctrl = {"type": "knockup", "duration": knockup} if knockup > 0 else None
                dealt = compute_damage(hero, e, dmg, control=ctrl, rng=self.rng)
                events.append({"type": "skill_hit", "target": _id_of(e),
                               "damage": dealt, "killed": not e.alive,
                               "source": hero.hero_id})
        if first:
            hero.skill1_window = cfg["second_window"]
        else:
            hero.skill1_window = 0.0
            st = hero.skill_state["skill1"]
            st["cd"] = self._lvl_value(hero, "skill1", "cooldown") * (1 - self._cdr(hero))
        # 技能命中 → 被动攻速 buff
        self._passive_attack_speed_buff(hero)
        return events

    # 二技能：后跳 + 强化普攻
    def _cast_skill2(self, hero: Hero, tx: float, ty: float,
                     enemies: list, game_time: float) -> list[dict]:
        events = []
        cfg = hero.config["skills"]["skill2"]
        # 朝目标反方向跳
        d = dist(hero.x, hero.y, tx, ty)
        if d > 1e-6:
            dx, dy = (hero.x - tx) / d, (hero.y - ty) / d
            step = cfg["back_dash_distance"]
            hero.x += dx * step
            hero.y += dy * step
        # 激活强化普攻
        hero.enhanced_basic = {
            "until": game_time + cfg["enhanced_basic_duration"],
            "duration": cfg["enhanced_basic_duration"],
            "aoe": cfg["enhanced_basic_aoe"],
            "base": self._lvl_value(hero, "skill2", "damage"),
            "ratio": cfg["ad_ratio"],
        }
        st = hero.skill_state["skill2"]
        st["cd"] = self._lvl_value(hero, "skill2", "cooldown") * (1 - self._cdr(hero))
        return events

    # 大招：多段 + 霸体 + 减伤
    def _cast_ultimate(self, hero: Hero, tx: float, ty: float,
                       enemies: list) -> list[dict]:
        events = []
        cfg = hero.config["skills"]["ultimate"]
        hero.pending_ult = {
            "strikes_left": float(cfg["strikes"]),
            "interval": cfg["strike_interval"],
            "timer": 0.0,
            "damage": skill_damage(hero, self._lvl_value(hero, "ultimate", "damage"),
                                   cfg["ad_ratio"]),
            "aoe": cfg["aoe_radius"],
            "final_knockup": cfg["final_knockup"],
            "immune_left": cfg["immune_duration"],
            "dr_left": cfg["immune_duration"],
            "dr": cfg["damage_reduction"],
            "cx": hero.x, "cy": hero.y,  # 施法中心固定
        }
        hero.immune_to_control = True
        hero.damage_reduction = cfg["damage_reduction"]
        st = hero.skill_state["ultimate"]
        st["cd"] = self._lvl_value(hero, "ultimate", "cooldown") * (1 - self._cdr(hero))
        return events

    # 大招 tick（由引擎每帧调用）
    def tick_ultimate(self, hero: Hero, enemies: list,
                      dt: float) -> list[dict]:
        events = []
        pu = hero.pending_ult
        if pu is None:
            return events
        pu["immune_left"] -= dt
        pu["dr_left"] -= dt
        if pu["dr_left"] <= 0:
            hero.damage_reduction = 0.0
        if pu["immune_left"] <= 0:
            hero.immune_to_control = False
        pu["timer"] -= dt
        if pu["timer"] > 0:
            return events
        pu["timer"] = pu["interval"]
        pu["strikes_left"] -= 1
        is_final = pu["strikes_left"] <= 0
        for e in enemies:
            if e.alive and dist(pu["cx"], pu["cy"], e.x, e.y) <= pu["aoe"] + e.radius:
                ctrl = None
                if is_final and pu["final_knockup"] > 0:
                    ctrl = {"type": "knockup", "duration": pu["final_knockup"]}
                dealt = compute_damage(hero, e, pu["damage"], control=ctrl,
                                       rng=self.rng)
                events.append({"type": "skill_hit", "target": _id_of(e),
                               "damage": dealt, "killed": not e.alive,
                               "source": hero.hero_id, "ult_strike": True})
        if is_final:
            hero.pending_ult = None
            hero.immune_to_control = False
            hero.damage_reduction = 0.0
        return events

    # ---------- 普攻（含被动/强化普攻/装备法球） ----------
    def basic_attack(self, hero: Hero, target: Any,
                     game_time: float) -> list[dict]:
        """普攻结算：强化普攻横扫 / 被动第 4 下 / 装备法球。返回事件。"""
        events = []
        if not hero.try_attack(target):
            return events
        p_cfg = hero.config.get("passive")
        # 强化普攻：横扫 AOE
        eb = hero.enhanced_basic
        if eb is not None and game_time <= eb["until"]:
            dmg = skill_damage(hero, eb["base"], eb["ratio"])
            for e in self._aoe_enemies(hero, target, eb["aoe"]):
                dealt = compute_damage(hero, e, dmg, is_basic=True, rng=self.rng)
                events.append({"type": "enhanced_basic_hit", "target": _id_of(e),
                               "damage": dealt, "killed": not e.alive,
                               "source": hero.hero_id})
            # 横扫不重置计数；若正好第 4 下，触发被动
            if hero.basic_attack_count + 1 >= p_cfg["trigger_count"]:
                events += self._trigger_passive(hero, target)
            hero.enhanced_basic = None
            return events
        # 普通普攻（含装备法球）
        raw = hero.effective_attack
        # 宗师强击：放技能后 2s 内下次普攻额外 0.8×AD
        spellblade = self._has_passive(hero, "spellblade")
        if spellblade and hero.spellblade_buff > 0:
            raw += hero.effective_attack * spellblade["basic_bonus_ratio"]
            hero.spellblade_buff = 0.0
        # 末世破败：额外 80~160 + 7% 目标当前生命（对野怪上限 80）
        ruin = self._has_passive(hero, "ruin")
        if ruin:
            lvl = min(15, hero.level)
            base = ruin["base"][0] + (ruin["base"][1] - ruin["base"][0]) * (lvl - 1) / 14
            bonus = base + target.hp * ruin["target_current_hp_ratio"]
            if isinstance(target, Monster):
                bonus = min(bonus, ruin["monster_cap"])
            raw += bonus
        # 打野刀狩猎：对野怪伤害提升；10 分钟前对兵线伤害降低 25%
        if isinstance(target, Monster):
            raw *= (1.0 + self._monster_amp(hero))
        elif isinstance(target, Minion) and self._game_time < 600.0 \
                and self._has_passive(hero, "hunt"):
            raw *= 0.75
        # 破军：目标低血增伤
        raw *= (1.0 + self._breaker_amp(hero, target))
        hp_before = target.hp
        dealt = compute_damage(hero, target, raw, is_basic=True, rng=self.rng)
        events.append({"type": "basic_attack", "target": _id_of(target),
                       "damage": dealt, "killed": not target.alive,
                       "source": hero.hero_id})
        # 影刃暴风：暴击后加攻速移速
        storm = self._has_passive(hero, "storm")
        if storm and hp_before - target.hp > hero.effective_attack * 1.5:
            hero.attack_speed_buff = (storm["on_crit_attack_speed"],
                                      storm["duration"])
        hero.basic_attack_count += 1
        if hero.basic_attack_count >= p_cfg["trigger_count"]:
            events += self._trigger_passive(hero, target)
            hero.basic_attack_count = 0
        return events

    def _trigger_passive(self, hero: Hero, target: Any) -> list[dict]:
        """被动第 4 下：额外伤害 + 击飞 + 吸血。"""
        events = []
        p = hero.config["passive"]
        lvl = min(15, hero.level)
        base = p["damage"][0] + (p["damage"][1] - p["damage"][0]) * (lvl - 1) / 14
        dmg = skill_damage(hero, base, p["ad_ratio"])
        if target.alive:
            ctrl = {"type": "knockup", "duration": p["knockup"]}
            dealt = compute_damage(hero, target, dmg, control=ctrl, rng=self.rng)
            # 被动吸血
            hero.heal(dealt * p["lifesteal"])
            events.append({"type": "passive_hit", "target": _id_of(target),
                           "damage": dealt, "killed": not target.alive,
                           "source": hero.hero_id})
        return events

    def _passive_attack_speed_buff(self, hero: Hero) -> None:
        p = hero.config["passive"]
        lvl = min(15, hero.level)
        pct = p["attack_speed_buff"][0] + (p["attack_speed_buff"][1]
                                           - p["attack_speed_buff"][0]) * (lvl - 1) / 14
        hero.attack_speed_buff = (pct, p["buff_duration"])

    def _aoe_enemies(self, hero: Hero, center: Any, radius: float) -> list:
        """以普攻目标为中心的范围敌人（横扫）。"""
        return [e for e in [center] if e.alive]

    # ---------- 召唤师技能 ----------
    def can_smite(self, hero: Hero) -> bool:
        return hero.smite_cd <= 0 and hero.alive

    def smite(self, hero: Hero, target: Any) -> list[dict]:
        """惩戒：1500 真实伤害 + 眩晕 1s，仅对野怪/小兵。"""
        events = []
        if not self.can_smite(hero):
            events.append({"type": "smite_fail", "hero": hero.hero_id})
            return events
        if not isinstance(target, (Monster, Minion)) or not target.alive:
            events.append({"type": "smite_fail", "hero": hero.hero_id,
                           "reason": "invalid_target"})
            return events
        hero.smite_cd = 30.0
        dealt = compute_damage(hero, target, 1500.0, damage_type="true",
                               control={"type": "stun", "duration": 1.0},
                               rng=self.rng)
        events.append({"type": "smite", "hero": hero.hero_id,
                       "target": _id_of(target), "damage": dealt,
                       "killed": not target.alive})
        return events

    def can_flash(self, hero: Hero) -> bool:
        return hero.flash_cd <= 0 and hero.alive and not hero.disabled

    def can_execute(self, hero: Hero) -> bool:
        return hero.execute_cd <= 0 and hero.alive and not hero.disabled

    def execute(self, hero: Hero, target: Any) -> list[dict]:
        """终结：对英雄造成已损失生命 16% 真实伤害；击杀后 CD -90%。"""
        events = []
        if not self.can_execute(hero):
            events.append({"type": "execute_fail", "hero": hero.hero_id})
            return events
        if not isinstance(target, Hero) or not target.alive:
            events.append({"type": "execute_fail", "hero": hero.hero_id,
                           "reason": "invalid_target"})
            return events
        cfg = self.summoners_cfg.get("execute", {})
        hero.execute_cd = cfg.get("cooldown", 60.0)
        missing = target.max_hp - target.hp
        dmg = missing * cfg.get("missing_hp_ratio", 0.16)
        dealt = compute_damage(hero, target, dmg, damage_type="true",
                               rng=self.rng)
        killed = not target.alive
        if killed:
            hero.execute_cd *= (1.0 - cfg.get("kill_cd_reduction", 0.9))
        events.append({"type": "execute", "hero": hero.hero_id,
                       "target": _id_of(target), "damage": dealt,
                       "killed": killed})
        return events

    def flash(self, hero: Hero, tx: float, ty: float) -> list[dict]:
        """闪现：向目标方向位移固定距离。"""
        events = []
        if not self.can_flash(hero):
            events.append({"type": "flash_fail", "hero": hero.hero_id})
            return events
        hero.flash_cd = 120.0
        d = dist(hero.x, hero.y, tx, ty)
        if d > 1e-6:
            step = min(12.0, d)
            hero.x += (tx - hero.x) / d * step
            hero.y += (ty - hero.y) / d * step
        events.append({"type": "flash", "hero": hero.hero_id,
                       "x": hero.x, "y": hero.y})
        return events

    # ---------- 位移 ----------
    def _dash(self, hero: Hero, tx: float, ty: float, distance: float) -> None:
        d = dist(hero.x, hero.y, tx, ty)
        if d < 1e-6:
            return
        step = min(distance, d)
        hero.x += (tx - hero.x) / d * step
        hero.y += (ty - hero.y) / d * step


def _id_of(e: Any) -> str:
    return getattr(e, "hero_id", None) or getattr(e, "camp_id", None) \
        or getattr(e, "tower_id", None) or getattr(e, "base_id", None) or ""
