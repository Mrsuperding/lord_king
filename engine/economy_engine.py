"""经济引擎：金币、经验、升级、击杀奖励。"""
from __future__ import annotations

from typing import Any

from entities import Hero


class EconomyEngine:
    def __init__(self, rules: dict[str, Any]):
        self.hero_rules = rules["hero"]
        self.xp_table = self.hero_rules["xp_to_level"]
        self.max_level = self.hero_rules["max_level"]

    def passive_income(self, hero: Hero, dt: float) -> None:
        if hero.alive:
            hero.gold += self.hero_rules["passive_gold_per_sec"] * dt

    def grant_kill(self, hero: Hero, victim_kind: str) -> dict[str, Any]:
        """击杀奖励，返回事件。victim_kind: hero/minion/monster/tower/base。"""
        ev = {"type": "reward", "killer": hero.hero_id, "victim_kind": victim_kind}
        if victim_kind == "hero":
            hero.gold += self.hero_rules["kill_gold"]
            hero.xp += self.hero_rules["kill_xp"]
            hero.kills += 1
            ev.update({"gold": self.hero_rules["kill_gold"], "xp": self.hero_rules["kill_xp"]})
        elif victim_kind == "minion":
            hero.gold += 30
            hero.xp += 40
            hero.minion_kills += 1
        elif victim_kind == "monster":
            ev["monster"] = True
        elif victim_kind == "tower":
            hero.gold += 150
            hero.xp += 200
            hero.tower_kills += 1
        elif victim_kind == "base":
            hero.gold += 500
            hero.xp += 500
        self.check_level_up(hero)
        return ev

    def grant_monster(self, hero: Hero, gold: float, xp: float) -> None:
        hero.gold += gold
        hero.xp += xp
        hero.monster_kills += 1
        self.check_level_up(hero)

    def check_level_up(self, hero: Hero) -> bool:
        leveled = False
        while hero.level < self.max_level and hero.xp >= self.xp_table[hero.level]:
            hero.level += 1
            g = hero.config["growth"]
            hero.max_hp += g["hp"]
            hero.hp += g["hp"]
            hero.max_mana += g["mana"]
            hero.mana += g["mana"]
            hero.attack += g["attack"]
            hero.move_speed += g["move_speed"]
            leveled = True
        return leveled

    def respawn_time(self, hero: Hero) -> float:
        return (self.hero_rules["respawn_time_base"]
                + self.hero_rules["respawn_time_per_level"] * hero.level)
