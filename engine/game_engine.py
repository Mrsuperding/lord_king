"""游戏引擎 v2：驱动整局模拟，与渲染完全解耦。

新增：技能等级加点、大招 tick、强化普攻窗口、惩戒/闪现、装备购买、
打野刀层数、被动攻速 buff 计时。
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from entities import Hero, Monster, Minion, Tower, Base, dist, apply_control
from engine.map_engine import GameMap
from engine.game_state import GameState
from engine.combat_engine import CombatEngine
from engine.economy_engine import EconomyEngine
from engine.vision_engine import VisionEngine
from engine.pathfinding import PathFinder

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def _load(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return json.load(f)


class GameEngine:
    """一局游戏。reset 后可 step 推进；不依赖任何渲染。"""

    def __init__(self, seed: int | None = None,
                 map_path: str | Path | None = None):
        self.rng = random.Random(seed)
        self.map = GameMap.load(map_path)
        self.rules = _load("game_rules.json")
        self.heroes_cfg = _load("heroes.json")
        self.monsters_cfg = _load("monsters.json")
        self.items_cfg = _load("items.json") if (CONFIG_DIR / "items.json").exists() else {}
        self.combat = CombatEngine(self.rules, rng=self.rng)
        self.economy = EconomyEngine(self.rules)
        self.vision = VisionEngine(self.map, self.rules["vision"])
        self.pathfinder = PathFinder(self.map)
        self.state = GameState(tick=self.rules["tick"], rng_seed=seed)
        self._minion_spawn_timer = 0.0
        self._setup()

    # ---------- 初始化 ----------
    def _setup(self) -> None:
        st = self.state
        for side, cfg in (("blue", self.map.blue_base_cfg),
                          ("red", self.map.red_base_cfg)):
            st.bases.append(Base(x=cfg["x"], y=cfg["y"], radius=cfg["radius"],
                                 hp=cfg["hp"], max_hp=cfg["hp"], team=side,
                                 base_id=f"{side}_base"))
        for i, t in enumerate(self.map.towers_cfg):
            st.towers.append(Tower(x=t["x"], y=t["y"], radius=t["radius"],
                                   hp=t["hp"], max_hp=t["hp"], team=t["team"],
                                   tower_id=f"{t['team']}_tower_{i}", lane=t["lane"],
                                   attack=t["attack"], range=t["range"]))
        for c in self.map.jungle_camps:
            m_cfg = self.monsters_cfg[c["monster"]]
            st.monsters.append(Monster(
                x=c["x"], y=c["y"], radius=m_cfg["radius"], hp=m_cfg["hp"],
                max_hp=m_cfg["hp"], team="neutral", attack=m_cfg["attack"],
                attack_range=m_cfg["attack_range"],
                attack_interval=m_cfg["attack_interval"],
                move_speed=m_cfg["move_speed"], camp_id=c["id"],
                monster_type=c["monster"], gold=m_cfg["gold"], xp=m_cfg["xp"],
                respawn_time=m_cfg["respawn"], aggro_range=m_cfg["aggro_range"],
                home_x=c["x"], home_y=c["y"]))
        self._spawn_hero("hanxin", "blue", 15, 15)
        self._spawn_hero("hanxin", "red", 85, 85)

    def _spawn_hero(self, hero_id: str, team: str, x: float, y: float) -> Hero:
        cfg = self.heroes_cfg[hero_id]
        b = cfg["base"]
        h = Hero(x=x, y=y, radius=b["radius"], hp=b["hp"], max_hp=b["hp"],
                 team=team, attack=b["attack"], attack_range=b["attack_range"],
                 attack_interval=b["attack_interval"], move_speed=b["move_speed"],
                 hero_id=f"{team}_{hero_id}", mana=b["mana"], max_mana=b["mana"],
                 gold=self.rules["hero"]["start_gold"], config=cfg,
                 armor=b.get("armor", 0.0), mr=b.get("mr", 0.0))
        for sk, skc in cfg["skills"].items():
            h.skill_state[sk] = {"cd": 0.0}
            h.skill_levels[sk] = 1  # MVP：初始 1 级，升级自动加点
        self.state.heroes.append(h)
        return h

    @property
    def player(self) -> Hero:
        return self.state.heroes[0]

    # ---------- 主循环 ----------
    def step(self, player_action: dict[str, Any],
             enemy_action: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        st = self.state
        dt = st.tick
        st.events = []
        st.game_time += dt

        self._apply_player_action(player_action)
        if enemy_action is not None:
            self._apply_hero_action(self.state.heroes[1], enemy_action)

        self._update_heroes(dt)
        self._update_monsters(dt)
        self._update_minions(dt)
        self._update_towers(dt)
        self._spawn_minions(dt)
        self._check_victory()
        return st.events

    # ---------- 动作 ----------
    def _apply_player_action(self, action: dict[str, Any]) -> None:
        self._apply_hero_action(self.player, action)

    def _apply_hero_action(self, hero: Hero, action: dict[str, Any]) -> None:
        if not hero.alive:
            return
        kind = action.get("type", "wait")
        gt = self.state.game_time
        if kind == "move":
            tx, ty = action.get("target", (hero.x, hero.y))
            hero.move_towards(tx, ty, self.state.tick)
        elif kind == "attack":
            target = self._find_target(hero, action.get("target_id"),
                                       action.get("target_kind"))
            if target is not None:
                if not hero.in_attack_range(target.x, target.y):
                    hero.move_towards(target.x, target.y, self.state.tick)
                events = self.combat.basic_attack(hero, target, gt)
                for ev in events:
                    self.state.push_event(ev)
                if not target.alive:
                    self._on_kill(hero, target)
        elif kind == "skill":
            self._cast(hero, action.get("skill", ""),
                       action.get("target", (hero.x, hero.y)))
        elif kind == "smite":
            target = self._find_target(hero, action.get("target_id"),
                                       action.get("target_kind", "monster"))
            for ev in self.combat.smite(hero, target):
                self.state.push_event(ev)
            if target is not None and not target.alive:
                self._on_kill(hero, target)
        elif kind == "flash":
            tx, ty = action.get("target", (hero.x, hero.y))
            for ev in self.combat.flash(hero, tx, ty):
                self.state.push_event(ev)
        elif kind == "buy":
            self._buy_item(hero, action.get("item", ""))
        elif kind == "retreat":
            base = next(b for b in self.state.bases if b.team == hero.team)
            hero.move_towards(base.x, base.y, self.state.tick)

    def _cast(self, hero: Hero, skill: str, target: tuple[float, float]) -> None:
        if skill not in hero.config["skills"]:
            return
        # 二技能强化普攻窗口用 game_time
        enemies = self._enemies_of_hero(hero)
        events = self.combat.cast_skill(hero, skill, target[0], target[1],
                                        enemies, self.state.game_time)
        for ev in events:
            self.state.push_event(ev)
        for e in enemies:
            if not e.alive:
                self._on_kill(hero, e)

    def _enemies_of_hero(self, hero: Hero) -> list:
        st = self.state
        out: list = [h for h in st.heroes if h.team != hero.team]
        out += [m for m in st.monsters if m.alive and m.team != hero.team]
        out += [mi for mi in st.minions if mi.team != hero.team]
        out += [t for t in st.towers if t.team != hero.team and t.alive]
        out += [b for b in st.bases if b.team != hero.team and b.alive]
        return out

    def _find_target(self, hero: Hero, target_id: str | None,
                     target_kind: str | None = None):
        st = self.state
        pool: list = list(st.heroes) + list(st.monsters) + list(st.minions) \
            + list(st.towers) + list(st.bases)
        if target_id:
            for e in pool:
                if _eid(e) == target_id and e.alive and e.team != hero.team:
                    return e
            return None
        if target_kind:
            kind_map = {"hero": Hero, "monster": Monster, "minion": Minion,
                        "tower": Tower, "base": Base}
            cls = kind_map.get(target_kind)
            if cls is not None:
                pool = [e for e in pool if isinstance(e, cls)]
        enemies = [e for e in pool if e.alive and e.team != hero.team]
        if not enemies:
            return None
        return min(enemies, key=lambda e: dist(hero.x, hero.y, e.x, e.y))

    # ---------- 装备 ----------
    def _buy_item(self, hero: Hero, item_id: str) -> None:
        if item_id not in self.items_cfg:
            self.state.push_event({"type": "buy_fail", "hero": hero.hero_id,
                                   "item": item_id, "reason": "unknown"})
            return
        item = self.items_cfg[item_id]
        price = item.get("total_price", item.get("price", 0))
        if hero.gold < price:
            self.state.push_event({"type": "buy_fail", "hero": hero.hero_id,
                                   "item": item_id, "reason": "gold"})
            return
        if len(hero.inventory) >= 6:
            self.state.push_event({"type": "buy_fail", "hero": hero.hero_id,
                                   "item": item_id, "reason": "slots"})
            return
        hero.gold -= price
        hero.inventory.append(item_id)
        self._recalc_stats(hero)
        self.state.push_event({"type": "buy_item", "hero": hero.hero_id,
                               "item": item_id})

    def _recalc_stats(self, hero: Hero) -> None:
        """聚合装备属性（含打野刀层数）。"""
        s: dict[str, float] = {}
        for iid in hero.inventory:
            for k, v in self.items_cfg[iid].get("stats", {}).items():
                s[k] = s.get(k, 0.0) + v
        # 打野刀层数加成
        has_jungle = any(self.items_cfg[i].get("category") == "jungle"
                         for i in hero.inventory)
        if has_jungle:
            s["attack"] = s.get("attack", 0.0) + 3.0 * hero.jungle_stacks
            s["cdr"] = s.get("cdr", 0.0) + 0.002 * hero.jungle_stacks
        hero.bonus_ad = s.get("attack", 0.0)
        hero.attack_speed = min(2.0, s.get("attack_speed", 0.0))
        hero.crit_rate = min(1.0, s.get("crit_rate", 0.0))
        hero.cdr = min(0.40, s.get("cdr", 0.0))
        hero.lifesteal = min(1.0, s.get("lifesteal", 0.0))
        hero.spell_lifesteal = min(0.78, s.get("spell_lifesteal", 0.0))
        hero.armor_pen_flat = s.get("armor_pen_flat", 0.0)
        hero.armor_pen_pct = s.get("armor_pen_pct", 0.0)
        hero.tenacity = min(0.6, s.get("tenacity", 0.0))
        # 生命上限
        hp_bonus = s.get("hp", 0.0)
        base_max = self._base_max_hp(hero)
        new_max = base_max + hp_bonus
        hero.hp += max(0.0, new_max - hero.max_hp)
        hero.max_hp = new_max
        hero.move_speed = hero.config["base"]["move_speed"] \
            + hero.config["growth"]["move_speed"] * (hero.level - 1) \
            + s.get("move_speed_flat", 0.0)

    def _base_max_hp(self, hero: Hero) -> float:
        b = hero.config["base"]
        g = hero.config["growth"]
        return b["hp"] + g["hp"] * (hero.level - 1)

    # ---------- 更新 ----------
    def _update_heroes(self, dt: float) -> None:
        for h in self.state.heroes:
            h.attack_cd = max(0.0, h.attack_cd - dt)
            h.smite_cd = max(0.0, h.smite_cd - dt)
            h.flash_cd = max(0.0, h.flash_cd - dt)
            # 技能冷却
            for sk, st_ in h.skill_state.items():
                st_["cd"] = max(0.0, st_.get("cd", 0.0) - dt)
            # 一技能二段窗口
            if h.skill1_window > 0:
                h.skill1_window -= dt
                if h.skill1_window <= 0:
                    h.skill1_window = 0.0
                    # 窗口过期未放二段 → 进入冷却
                    h.skill_state["skill1"]["cd"] = \
                        h.config["skills"]["skill1"]["levels"]["cooldown"][
                            h.skill_levels.get("skill1", 1) - 1]
            # 大招 tick
            if h.pending_ult is not None:
                for ev in self.combat.tick_ultimate(h, self._enemies_of_hero(h), dt):
                    self.state.push_event(ev)
                for e in self._enemies_of_hero(h):
                    if not e.alive:
                        self._on_kill(h, e)
            # 控制计时
            for k in list(h.control):
                h.control[k] = max(0.0, h.control[k] - dt)
                if h.control[k] <= 0:
                    del h.control[k]
            # buff 计时
            for k in list(h.buffs):
                v, t = h.buffs[k]
                t -= dt
                if t <= 0:
                    del h.buffs[k]
                else:
                    h.buffs[k] = (v, t)
            # 被动攻速 buff 计时
            pct, until = h.attack_speed_buff
            if until > 0:
                h.attack_speed_buff = (pct, until - dt)
            # 回复
            if h.alive:
                b = h.config["base"]
                h.hp = min(h.max_hp, h.hp + b["hp_regen"] * dt)
                h.mana = min(h.max_mana, h.mana + b["mana_regen"] * dt)
                self.economy.passive_income(h, dt)
            else:
                h.respawn_timer -= dt
                if h.respawn_timer <= 0:
                    self._respawn(h)
            self._update_last_seen(h)

    def _respawn(self, hero: Hero) -> None:
        base = next(b for b in self.state.bases if b.team == hero.team)
        hero.alive = True
        hero.hp = hero.max_hp
        hero.mana = hero.max_mana
        hero.x, hero.y = base.x, base.y
        hero.control.clear()
        hero.pending_ult = None
        hero.immune_to_control = False
        hero.damage_reduction = 0.0
        self.state.push_event({"type": "respawn", "hero": hero.hero_id})

    def _update_last_seen(self, hero: Hero) -> None:
        for e in self.state.heroes:
            if e.team == hero.team or e is hero:
                continue
            in_bush = self.map.in_bush(e.x, e.y)
            if self.vision.visible_to_hero(hero, e.x, e.y, in_bush):
                hero.last_seen[e.hero_id] = {"x": e.x, "y": e.y,
                                             "time": self.state.game_time}

    def _update_monsters(self, dt: float) -> None:
        for m in self.state.monsters:
            if not m.alive:
                if m.respawn_timer > 0:
                    m.respawn_timer -= dt
                    if m.respawn_timer <= 0:
                        m.reset_at_camp()
                        self.state.push_event({"type": "monster_respawn",
                                               "camp": m.camp_id})
                continue
            m.attack_cd = max(0.0, m.attack_cd - dt)
            for k in list(m.control):
                m.control[k] = max(0.0, m.control[k] - dt)
                if m.control[k] <= 0:
                    del m.control[k]
            target = None
            for h in self.state.heroes:
                if h.alive and dist(m.x, m.y, h.x, h.y) <= m.aggro_range:
                    if target is None or dist(m.x, m.y, h.x, h.y) < dist(m.x, m.y, target.x, target.y):
                        target = h
            if target is not None:
                if m.in_attack_range(target.x, target.y):
                    if m.attack_cd <= 0 and not m.disabled:
                        m.attack_cd = m.attack_interval
                        target.take_damage(m.attack)
                        self.state.push_event({"type": "monster_attack",
                                               "camp": m.camp_id,
                                               "target": target.hero_id,
                                               "damage": m.attack})
                        if not target.alive:
                            self._on_hero_death(target, None)
                else:
                    m.move_towards(target.x, target.y, dt)
            else:
                if dist(m.x, m.y, m.home_x, m.home_y) > 0.5:
                    m.move_towards(m.home_x, m.home_y, dt)

    def _update_minions(self, dt: float) -> None:
        st = self.state
        for mi in st.minions:
            if not mi.alive:
                continue
            mi.attack_cd = max(0.0, mi.attack_cd - dt)
            for k in list(mi.control):
                mi.control[k] = max(0.0, mi.control[k] - dt)
                if mi.control[k] <= 0:
                    del mi.control[k]
            enemies = [e for e in st.minions if e.team != mi.team and e.alive]
            enemies += [h for h in st.heroes if h.team != mi.team and h.alive]
            enemies += [t for t in st.towers if t.team != mi.team and t.alive]
            enemies += [b for b in st.bases if b.team != mi.team and b.alive]
            target = None
            if enemies:
                target = min(enemies, key=lambda e: dist(mi.x, mi.y, e.x, e.y))
            if target is not None and mi.in_attack_range(target.x, target.y):
                if mi.attack_cd <= 0 and not mi.disabled:
                    mi.attack_cd = mi.attack_interval
                    target.take_damage(mi.attack)
                    if not target.alive:
                        if isinstance(target, Hero):
                            self._on_hero_death(target, None)
                        elif isinstance(target, Tower):
                            self._on_tower_destroyed(target, None)
                        elif isinstance(target, Base):
                            self._on_base_destroyed(target, None)
            else:
                wps = self.map.lane_waypoints(mi.lane)
                if mi.team == "red":
                    wps = list(reversed(wps))
                if mi.waypoint_idx < len(wps):
                    wx, wy = wps[mi.waypoint_idx]
                    mi.move_towards(wx, wy, dt)
                    if dist(mi.x, mi.y, wx, wy) < 1.0:
                        mi.waypoint_idx += 1
        st.minions = [m for m in st.minions if m.alive]

    def _update_towers(self, dt: float) -> None:
        for t in self.state.towers:
            if not t.alive:
                continue
            t.attack_cd = max(0.0, t.attack_cd - dt)
            targets = [m for m in self.state.minions if m.team != t.team and m.alive
                       and dist(t.x, t.y, m.x, m.y) <= t.range]
            if not targets:
                targets = [h for h in self.state.heroes if h.team != t.team and h.alive
                           and dist(t.x, t.y, h.x, h.y) <= t.range]
            if targets:
                tgt = min(targets, key=lambda e: dist(t.x, t.y, e.x, e.y))
                if t.attack_cd <= 0:
                    t.attack_cd = t.attack_interval
                    tgt.take_damage(t.attack)
                    self.state.push_event({"type": "tower_attack",
                                           "tower": t.tower_id,
                                           "target": _eid(tgt), "damage": t.attack})
                    if not tgt.alive:
                        if isinstance(tgt, Hero):
                            self._on_hero_death(tgt, None)

    def _spawn_minions(self, dt: float) -> None:
        st = self.state
        self._minion_spawn_timer += dt
        interval = self.rules["minion"]["spawn_interval"]
        if self._minion_spawn_timer < interval:
            return
        self._minion_spawn_timer = 0.0
        mcfg = self.rules["minion"]
        for lane in ("top", "mid", "bot"):
            for team in ("blue", "red"):
                alive = sum(1 for m in st.minions if m.lane == lane and m.team == team)
                if alive >= mcfg["max_alive_per_lane_side"]:
                    continue
                base = next(b for b in st.bases if b.team == team)
                wps = self.map.lane_waypoints(lane)
                if team == "red":
                    wps = list(reversed(wps))
                for _ in range(mcfg["spawn_count"]):
                    st.minions.append(Minion(
                        x=base.x, y=base.y, radius=mcfg["radius"], hp=mcfg["hp"],
                        max_hp=mcfg["hp"], team=team, attack=mcfg["attack"],
                        attack_range=mcfg["attack_range"],
                        attack_interval=mcfg["attack_interval"],
                        move_speed=mcfg["move_speed"], lane=lane,
                        gold=mcfg["gold"], xp=mcfg["xp"], waypoint_idx=1))

    # ---------- 击杀/死亡结算 ----------
    def _on_kill(self, killer: Hero, victim) -> None:
        if isinstance(victim, Hero):
            self._on_hero_death(victim, killer)
        elif isinstance(victim, Monster):
            victim.respawn_timer = victim.respawn_time
            self.economy.grant_monster(killer, victim.gold, victim.xp)
            # 打野刀层数
            has_jungle = any(self.items_cfg[i].get("category") == "jungle"
                             for i in killer.inventory)
            if has_jungle and killer.jungle_stacks < 25:
                killer.jungle_stacks += 1
                self._recalc_stats(killer)
            m_cfg = self.monsters_cfg[victim.monster_type]
            if "buff" in m_cfg:
                killer.buffs["attack_pct"] = (m_cfg["buff"]["attack_pct"],
                                              m_cfg["buff"]["duration"])
            if "team_buff" in m_cfg:
                for h in self.state.heroes:
                    if h.team == killer.team:
                        h.buffs["attack_pct"] = (m_cfg["team_buff"]["attack_pct"],
                                                 m_cfg["team_buff"]["duration"])
            self.state.push_event({"type": "monster_kill", "camp": victim.camp_id,
                                   "killer": killer.hero_id})
        elif isinstance(victim, Minion):
            self.economy.grant_kill(killer, "minion")
            self.state.push_event({"type": "minion_kill",
                                   "killer": killer.hero_id})
        elif isinstance(victim, Tower):
            self._on_tower_destroyed(victim, killer)
        elif isinstance(victim, Base):
            self._on_base_destroyed(victim, killer)

    def _on_hero_death(self, victim: Hero, killer: Hero | None) -> None:
        victim.deaths += 1
        victim.respawn_timer = self.economy.respawn_time(victim)
        if killer is not None and killer.team != victim.team:
            self.economy.grant_kill(killer, "hero")
        self.state.push_event({"type": "hero_death", "hero": victim.hero_id,
                               "killer": killer.hero_id if killer else None})

    def _on_tower_destroyed(self, tower: Tower, killer: Hero | None) -> None:
        if killer is not None:
            self.economy.grant_kill(killer, "tower")
        self.state.push_event({"type": "tower_destroyed", "tower": tower.tower_id,
                               "killer": killer.hero_id if killer else None})

    def _on_base_destroyed(self, base: Base, killer: Hero | None) -> None:
        if killer is not None:
            self.economy.grant_kill(killer, "base")
        self.state.push_event({"type": "base_destroyed", "base": base.base_id})
        winner = "red" if base.team == "blue" else "blue"
        self.state.winner = winner
        self.state.end_reason = "base_destroyed"

    def _check_victory(self) -> None:
        st = self.state
        if st.winner is None and st.game_time >= self.rules["max_game_time"] - 1e-6:
            blue_score = sum(h.kills for h in st.heroes if h.team == "blue") * 100 \
                + sum(b.hp for b in st.bases if b.team == "blue")
            red_score = sum(h.kills for h in st.heroes if h.team == "red") * 100 \
                + sum(b.hp for b in st.bases if b.team == "red")
            st.winner = "blue" if blue_score > red_score else "red"
            st.end_reason = "timeout"

    @property
    def done(self) -> bool:
        return self.state.winner is not None


def _eid(e) -> str:
    return getattr(e, "hero_id", None) or getattr(e, "camp_id", None) \
        or getattr(e, "tower_id", None) or getattr(e, "base_id", None) or ""
