"""实体基类与具体实体：英雄、野怪、小兵、防御塔、弹道。

v2: 新增二级属性（bonus_ad/攻速/暴击/吸血/穿透/护甲/魔抗/韧性/护盾/减伤）、
统一控制效果（击飞/眩晕/沉默/减速，作用于英雄/野怪/小兵）、
韩信被动计数、强化普攻、一技能二段窗口、大招施法状态。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional

def dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)

# 硬控类型（受韧性缩短、被霸体免疫）
HARD_CC = ("stun", "knockup", "silence")


def apply_control(target: Any, ctrl_type: str, duration: float) -> None:
    """统一控制施加：霸体免疫硬控；韧性缩短硬控时长。作用于任何实体。"""
    if ctrl_type in HARD_CC and getattr(target, "immune_to_control", False):
        return
    if ctrl_type in HARD_CC:
        duration *= (1.0 - min(0.6, getattr(target, "tenacity", 0.0)))
    if duration <= 0:
        return
    c = target.control
    c[ctrl_type] = c.get(ctrl_type, 0.0) + duration


@dataclass
class Entity:
    x: float
    y: float
    radius: float
    hp: float
    max_hp: float
    team: str
    alive: bool = True
    armor: float = 0.0
    mr: float = 0.0
    shield: float = 0.0
    damage_reduction: float = 0.0  # 临时减伤 buff（如大招期间）
    control: dict[str, float] = field(default_factory=dict)

    def take_damage(self, dmg: float) -> bool:
        """直接扣血（遗留接口：塔/小兵/野怪攻击等无加成伤害）。返回是否死亡。"""
        if not self.alive:
            return False
        if self.shield > 0:
            absorbed = min(self.shield, dmg)
            self.shield -= absorbed
            dmg -= absorbed
        self.hp = max(0.0, self.hp - dmg * (1.0 - self.damage_reduction))
        if self.hp <= 0:
            self.alive = False
            return True
        return False

    @property
    def disabled(self) -> bool:
        """被硬控（眩晕/击飞/沉默）无法行动。"""
        return any(self.control.get(k, 0.0) > 0 for k in HARD_CC)


@dataclass
class Combatant(Entity):
    attack: float = 0.0
    attack_range: float = 1.0
    attack_interval: float = 1.0
    move_speed: float = 1.0
    attack_cd: float = 0.0

    def in_attack_range(self, tx: float, ty: float) -> bool:
        return dist(self.x, self.y, tx, ty) <= self.attack_range + self.radius

    def move_towards(self, tx: float, ty: float, dt: float) -> None:
        if not self.alive or self.disabled:
            return
        d = dist(self.x, self.y, tx, ty)
        if d < 1e-6:
            return
        slow = self.control.get("slow", 0.0)
        speed = self.move_speed * (1.0 - min(0.7, slow))
        step = min(speed * dt, d)
        self.x += (tx - self.x) / d * step
        self.y += (ty - self.y) / d * step


@dataclass
class Hero(Combatant):
    hero_id: str = ""
    mana: float = 0.0
    max_mana: float = 0.0
    level: int = 1
    xp: float = 0.0
    gold: float = 0.0
    respawn_timer: float = 0.0
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    monster_kills: int = 0
    minion_kills: int = 0
    tower_kills: int = 0
    # ---- 二级属性（装备/buff 聚合） ----
    bonus_ad: float = 0.0            # 额外物理攻击（韩信技能加成基准）
    ap: float = 0.0
    attack_speed: float = 0.0        # 攻速加成 pct，上限 2.0
    crit_rate: float = 0.0           # 上限 1.0，仅普攻暴击
    crit_dmg: float = 2.0            # 暴击效果 200%
    lifesteal: float = 0.0           # 物理吸血（普攻）
    spell_lifesteal: float = 0.0     # 技能吸血
    cdr: float = 0.0                 # 冷却缩减，上限 0.40
    armor_pen_flat: float = 0.0
    armor_pen_pct: float = 0.0
    magic_pen_flat: float = 0.0
    magic_pen_pct: float = 0.0
    tenacity: float = 0.0            # 韧性，上限 0.6
    immune_to_control: bool = False  # 霸体（大招期间）
    # ---- 技能状态 ----
    skill_state: dict[str, dict[str, float]] = field(default_factory=dict)
    skill_levels: dict[str, int] = field(default_factory=dict)
    # 一技能二段窗口
    skill1_window: float = 0.0       # >0 表示二段可用倒计时
    # 二技能强化普攻 {"until": t, "aoe": r, "base": d, "ratio": k}
    enhanced_basic: Optional[dict[str, float]] = None
    # 被动普攻计数（第 4 次触发）
    basic_attack_count: int = 0
    # 被动攻速 buff (pct, until)
    attack_speed_buff: tuple[float, float] = (0.0, 0.0)
    # 大招施法状态 {"strikes_left", "interval", "timer", "damage", "ratio",
    #              "aoe", "final_knockup", "immune_until", "dr_until"}
    pending_ult: Optional[dict[str, float]] = None
    # ---- 召唤师技能冷却 ----
    smite_cd: float = 0.0
    flash_cd: float = 0.0
    execute_cd: float = 0.0
    # ---- 技能加点 ----
    skill_points: int = 0
    # ---- 装备 ----
    inventory: list[str] = field(default_factory=list)
    jungle_stacks: int = 0
    # 装备主动/被动状态
    spellblade_cd: float = 0.0        # 宗师强击 CD
    spellblade_buff: float = 0.0      # 宗师强击剩余时间（>0 下次普攻强化）
    guard_save_cd: float = 0.0        # 名刀暗幕 CD
    guard_immune: float = 0.0         # 名刀免死免伤剩余时间
    revive_charges: int = 0           # 复活甲剩余次数
    # 复活甲原地复活标记（引擎内部使用）
    _revive_in_place: bool = False
    _revive_hp: float = 0.0
    # ---- 其他 ----
    buffs: dict[str, tuple[float, float]] = field(default_factory=dict)
    last_seen: dict[str, dict[str, float]] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)

    # ---- 派生属性 ----
    @property
    def effective_attack(self) -> float:
        bonus = sum(v for v, _ in self.buffs.values())
        return (self.attack + self.bonus_ad) * (1.0 + bonus)

    @property
    def total_attack_speed(self) -> float:
        pct, until = self.attack_speed_buff
        extra = pct if until > 0 else 0.0
        return min(2.0, self.attack_speed + extra)

    @property
    def effective_attack_interval(self) -> float:
        return self.attack_interval / (1.0 + self.total_attack_speed)

    def heal(self, amount: float) -> None:
        if self.alive and amount > 0:
            self.hp = min(self.max_hp, self.hp + amount)

    def move_towards(self, tx: float, ty: float, dt: float) -> None:
        if not self.alive or self.disabled or self.pending_ult:
            return
        super().move_towards(tx, ty, dt)

    def try_attack(self, target: Entity, dt: float = 0.0) -> bool:
        """普攻冷却/射程检查（伤害结算走 damage pipeline，由引擎调用）。"""
        if self.disabled or not self.alive or not target.alive:
            return False
        if self.attack_cd > 0.0:
            return False
        if not self.in_attack_range(target.x, target.y):
            return False
        self.attack_cd = self.effective_attack_interval
        return True


@dataclass
class Monster(Combatant):
    camp_id: str = ""
    monster_type: str = "normal"
    respawn_timer: float = -1.0
    gold: float = 0.0
    xp: float = 0.0
    respawn_time: float = 60.0
    aggro_range: float = 6.0
    home_x: float = 0.0
    home_y: float = 0.0
    aggro_target: Optional[str] = None

    def reset_at_camp(self) -> None:
        self.hp = self.max_hp
        self.alive = True
        self.x, self.y = self.home_x, self.home_y
        self.respawn_timer = -1.0
        self.aggro_target = None
        self.control.clear()


@dataclass
class Minion(Combatant):
    lane: str = "mid"
    gold: float = 30.0
    xp: float = 40.0
    waypoint_idx: int = 0


@dataclass
class Tower(Entity):
    tower_id: str = ""
    lane: str = ""
    attack: float = 200.0
    range: float = 12.0
    attack_interval: float = 1.0
    attack_cd: float = 0.0
    gold: float = 150.0
    xp: float = 200.0

    def try_attack(self, target: Entity, dt: float = 0.0) -> bool:
        if not self.alive or self.attack_cd > 0.0 or not target.alive:
            return False
        if dist(self.x, self.y, target.x, target.y) > self.range:
            return False
        self.attack_cd = self.attack_interval
        target.take_damage(self.attack)
        return True


@dataclass
class Base(Entity):
    base_id: str = ""
    gold: float = 500.0
    xp: float = 500.0


@dataclass
class Projectile:
    """弹道（预留可视化扩展，MVP 即时结算）。"""
    x: float
    y: float
    target_x: float
    target_y: float
    speed: float = 30.0
    damage: float = 0.0
    source_team: str = ""
    source_id: str = ""
    target_id: str = ""
    aoe_radius: float = 0.0
    control: Optional[dict[str, Any]] = None
    alive: bool = True
