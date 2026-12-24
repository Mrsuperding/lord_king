"""游戏引擎：驱动整局模拟，与渲染完全解耦。"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from entities import Hero, Monster, Minion, Tower, Base, dist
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
        self.combat = CombatEngine(self.rules)
        self.economy = EconomyEngine(self.rules)
        self.vision = VisionEngine(self.map, self.rules["vision"])
        self.pathfinder = PathFinder(self.map)
        self.state = GameState(tick=self.rules["tick"], rng_seed=seed)
        self._minion_spawn_timer = 0.0
        self._setup()

    # ---------- 初始化 ----------
    def _setup(self) -> None:
        st = self.state
        # 基地
        for side, cfg in (("blue", self.map.blue_base_cfg),
                          ("red", self.map.red_base_cfg)):
            st.bases.append(Base(x=cfg["x"], y=cfg["y"], radius=cfg["radius"],
                                 hp=cfg["hp"], max_hp=cfg["hp"], team=side,
                                 base_id=f"{side}_base"))
        # 防御塔
        for i, t in enumerate(self.map.towers_cfg):
            st.towers.append(Tower(x=t["x"], y=t["y"], radius=t["radius"],
                                   hp=t["hp"], max_hp=t["hp"], team=t["team"],
                                   tower_id=f"{t['team']}_tower_{i}", lane=t["lane"],
                                   attack=t["attack"], range=t["range"]))
        # 野怪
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
        # 英雄：蓝方韩信（受控），红方敌方英雄
        self._spawn_hero("hanxin", "blue", 15, 15)
        self._spawn_hero("hanxin", "red", 85, 85)

    def _spawn_hero(self, hero_id: str, team: str, x: float, y: float) -> Hero:
        cfg = self.heroes_cfg[hero_id]
        b = cfg["base"]
        h = Hero(x=x, y=y, radius=b["radius"], hp=b["hp"], max_hp=b["hp"],
                 team=team, attack=b["attack"], attack_range=b["attack_range"],
                 attack_interval=b["attack_interval"], move_speed=b["move_speed"],
                 hero_id=f"{team}_{hero_id}", mana=b["mana"], max_mana=b["mana"],
                 gold=self.rules["hero"]["start_gold"], config=cfg)
        for sk, skc in cfg["skills"].items():
            h.skill_state[sk] = {"cd": 0.0, "charges": skc.get("charges", 1)}
        self.state.heroes.append(h)
        return h

    @property
    def player(self) -> Hero:
        return self.state.heroes[0]

    # ---------- 主循环 ----------
    def step(self, player_action: dict[str, Any],
             enemy_action: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """推进一个 tick。action 结构见 environment/action_space.py。"""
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
        self._update_projectile_free_combat(dt)
        self._spawn_minions(dt)
        self._check_victory()
        return st.events

    # ---------- 玩家动作 ----------
    def _apply_player_action(self, action: dict[str, Any]) -> None:
        self._apply_hero_action(self.player, action)

    def _apply_hero_action(self, hero: Hero, action: dict[str, Any]) -> None:
        if not hero.alive:
            return
        kind = action.get("type", "wait")
        if kind == "move":
            tx, ty = action.get("target", (hero.x, hero.y))
            hero.move_towards(tx, ty, self.state.tick)
        elif kind == "attack":
            target = self._find_target(hero, action.get("target_id"),
                                       action.get("target_kind"))
            if target is not None:
                if not hero.in_attack_range(target.x, target.y):
                    hero.move_towards(target.x, target.y, self.state.tick)
                hero.try_attack(target, 0.0)
                if not target.alive:
                    self._on_kill(hero, target)
        elif kind == "skill":
            self._cast(hero, action.get("skill", ""),
                       action.get("target", (hero.x, hero.y)))
        elif kind == "retreat":
            base = next(b for b in self.state.bases if b.team == hero.team)
            hero.move_towards(base.x, base.y, self.state.tick)
        # wait: 无操作

    def _cast(self, hero: Hero, skill: str, target: tuple[float, float]) -> None:
        if skill not in hero.config["skills"]:
            return
        enemies = self._enemies_of_hero(hero)
        events = self.combat.cast_skill(hero, skill, target[0], target[1], enemies)
        for ev in events:
            self.state.push_event(ev)
        # 技能击杀结算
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
        # 按类型过滤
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

    # ---------- 更新 ----------
    def _update_heroes(self, dt: float) -> None:
        for h in self.state.heroes:
            # 冷却/控制/增益计时
            h.attack_cd = max(0.0, h.attack_cd - dt)
            for sk, st_ in h.skill_state.items():
                cfg = h.config["skills"][sk]
                max_charges = cfg.get("charges", 1)
                if st_.get("charges", 1) < max_charges:
                    st_["cd"] = max(0.0, st_.get("cd", 0.0) - dt)
                    if st_["cd"] <= 0:
                        st_["charges"] = min(max_charges, st_.get("charges", 0) + 1)
                        st_["cd"] = cfg.get("charge_regen", cfg["cooldown"])
                else:
                    st_["cd"] = 0.0
            for k in list(h.control):
                h.control[k] = max(0.0, h.control[k] - dt)
                if h.control[k] <= 0:
                    del h.control[k]
            for k in list(h.buffs):
                v, t = h.buffs[k]
                t -= dt
                if t <= 0:
                    del h.buffs[k]
                else:
                    h.buffs[k] = (v, t)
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
            # 视野记录
            self._update_last_seen(h)

    def _respawn(self, hero: Hero) -> None:
        base = next(b for b in self.state.bases if b.team == hero.team)
        hero.alive = True
        hero.hp = hero.max_hp
        hero.mana = hero.max_mana
        hero.x, hero.y = base.x, base.y
        hero.control.clear()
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
            # 仇恨：攻击范围内最近英雄
            target = None
            for h in self.state.heroes:
                if h.alive and dist(m.x, m.y, h.x, h.y) <= m.aggro_range:
                    if target is None or dist(m.x, m.y, h.x, h.y) < dist(m.x, m.y, target.x, target.y):
                        target = h
            if target is not None:
                if m.in_attack_range(target.x, target.y):
                    if m.attack_cd <= 0:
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
                # 回营地
                if dist(m.x, m.y, m.home_x, m.home_y) > 0.5:
                    m.move_towards(m.home_x, m.home_y, dt)

    def _update_minions(self, dt: float) -> None:
        st = self.state
        for mi in st.minions:
            if not mi.alive:
                continue
            mi.attack_cd = max(0.0, mi.attack_cd - dt)
            # 目标优先级：敌方小兵/英雄/塔
            enemies = [e for e in st.minions if e.team != mi.team and e.alive]
            enemies += [h for h in st.heroes if h.team != mi.team and h.alive]
            enemies += [t for t in st.towers if t.team != mi.team and t.alive]
            enemies += [b for b in st.bases if b.team != mi.team and b.alive]
            target = None
            if enemies:
                target = min(enemies, key=lambda e: dist(mi.x, mi.y, e.x, e.y))
            if target is not None and mi.in_attack_range(target.x, target.y):
                if mi.attack_cd <= 0:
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
                # 沿路推进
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
            # 优先小兵，其次英雄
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
                        elif isinstance(tgt, Minion):
                            pass

    def _update_projectile_free_combat(self, dt: float) -> None:
        # MVP：普攻即时结算，弹道仅用于可视化扩展。此处保留接口。
        pass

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
                start = wps[0] if team == "blue" else wps[0]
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
            # 增益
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
            # 超时：按剩余基地血量/击杀数判定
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
