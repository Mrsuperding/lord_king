"""实体基类与具体实体：英雄、野怪、小兵、防御塔、弹道。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional


def dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


@dataclass
class Entity:
    x: float
    y: float
    radius: float
    hp: float
    max_hp: float
    team: str
    alive: bool = True

    def take_damage(self, dmg: float) -> bool:
        """返回是否死亡。"""
        if not self.alive:
            return False
        self.hp = max(0.0, self.hp - dmg)
        if self.hp <= 0:
            self.alive = False
            return True
        return False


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
        if not self.alive:
            return
        d = dist(self.x, self.y, tx, ty)
        if d < 1e-6:
            return
        speed = self.move_speed * dt
        step = min(speed, d)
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
    # 技能状态: {skill_name: {"cd": 剩余冷却, "charges": 剩余充能}}
    skill_state: dict[str, dict[str, float]] = field(default_factory=dict)
    # 控制效果: {"slow": 剩余时间, "stun": 剩余时间}
    control: dict[str, float] = field(default_factory=dict)
    # 增益: {"attack_pct": (加成, 剩余时间)}
    buffs: dict[str, tuple[float, float]] = field(default_factory=dict)
    # 视野内最后已知敌方位置: {hero_id: {"x","y","time"}}
    last_seen: dict[str, dict[str, float]] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)

    @property
    def effective_attack(self) -> float:
        bonus = sum(v for v, _ in self.buffs.values())
        return self.attack * (1.0 + bonus)

    @property
    def effective_move_speed(self) -> float:
        slow = self.control.get("slow", 0.0)
        return self.move_speed * (1.0 - min(0.7, slow))

    @property
    def stunned(self) -> bool:
        return self.control.get("stun", 0.0) > 0.0

    def move_towards(self, tx: float, ty: float, dt: float) -> None:
        if self.stunned or not self.alive:
            return
        super().move_towards(tx, ty, dt)

    def try_attack(self, target: Entity, dt: float) -> bool:
        """普攻，返回是否造成伤害。"""
        if self.stunned or not self.alive or not target.alive:
            return False
        if self.attack_cd > 0.0:
            return False
        if not self.in_attack_range(target.x, target.y):
            return False
        self.attack_cd = self.attack_interval
        target.take_damage(self.effective_attack)
        return True


@dataclass
class Monster(Combatant):
    camp_id: str = ""
    monster_type: str = "normal"
    respawn_timer: float = -1.0  # -1 表示存活
    gold: float = 0.0
    xp: float = 0.0
    respawn_time: float = 60.0
    aggro_range: float = 6.0
    home_x: float = 0.0
    home_y: float = 0.0
    aggro_target: Optional[str] = None  # hero_id

    def reset_at_camp(self) -> None:
        self.hp = self.max_hp
        self.alive = True
        self.x, self.y = self.home_x, self.home_y
        self.respawn_timer = -1.0
        self.aggro_target = None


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

    def try_attack(self, target: Entity, dt: float) -> bool:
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
    """简化弹道：记录伤害来源与目标，命中即结算（MVP 用即时结算+飞行时间）。"""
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
