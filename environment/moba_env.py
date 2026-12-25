"""Gymnasium 环境：MOBA AI Training Simulator。"""
from __future__ import annotations

from typing import Any

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from engine.game_engine import GameEngine
from engine.game_state import GameState
from environment.action_space import N_ACTIONS, decode_action, BUILD_ORDER
from environment.observation import OBS_DIM, build_observation, observation_dict
from environment.reward import RewardCalculator
from entities import dist


class MobaEnv(gym.Env):
    """控制蓝方韩信。敌方英雄由 enemy_agent 驱动（默认规则 AI）。"""
    metadata = {"render_modes": ["human", "rgb_array"], "render_fps": 10}

    def __init__(self, seed: int | None = None,
                 enemy_agent: Any | None = None,
                 render_mode: str | None = None,
                 max_steps: int = 3000):
        super().__init__()
        self.seed = seed
        self.render_mode = render_mode
        self.max_steps = max_steps
        self._enemy_agent = enemy_agent
        self.observation_space = spaces.Box(low=-1.0, high=10.0,
                                            shape=(OBS_DIM,), dtype=np.float32)
        self.action_space = spaces.Discrete(N_ACTIONS)
        self._engine: GameEngine | None = None
        self._reward_calc: RewardCalculator | None = None
        self._steps = 0
        self._last_pos: tuple[float, float] = (0.0, 0.0)
        self._renderer = None

    # ---------- Gym API ----------
    def reset(self, *, seed: int | None = None,
              options: dict | None = None) -> tuple[np.ndarray, dict]:
        super().reset(seed=seed)
        s = seed if seed is not None else self.seed
        self._engine = GameEngine(seed=s)
        self._reward_calc = RewardCalculator(
            self._engine.rules["reward"])
        self._reward_calc.reset(self._engine.player)
        self._steps = 0
        self._last_pos = (self._engine.player.x, self._engine.player.y)
        if self._enemy_agent is not None and hasattr(self._enemy_agent, "reset"):
            self._enemy_agent.reset()
        obs = self._get_obs()
        info = {"game_time": 0.0}
        return obs, info

    def step(self, action) -> tuple[np.ndarray, float, bool, bool, dict]:
        assert self._engine is not None, "call reset() first"
        eng = self._engine
        hero = eng.player
        self._steps += 1

        # 解码动作；支持离散编号（RL）或引擎动作字典（脚本 Agent）
        if isinstance(action, dict):
            act = action
        else:
            act = decode_action(int(action), hero, eng.map.width,
                                eng.map.height, eng)
        # 填充 None 的目标/物品
        if act.get("type") == "skill" and act.get("target") is None:
            act["target"] = self._skill_target(hero, eng)
        if act.get("type") == "flash" and act.get("target") is None:
            act["target"] = self._skill_target(hero, eng)
        if act.get("type") == "buy" and act.get("item") is None:
            act["item"] = self._next_buy_item(hero)
        if act.get("type") == "upgrade_skill" and act.get("skill") is None:
            act["skill"] = self._next_upgrade_skill(hero)

        # 敌方 AI 动作
        enemy_action = None
        if self._enemy_agent is not None:
            enemy_action = self._enemy_agent.act(eng, eng.state.heroes[1])

        events = eng.step(act, enemy_action)

        # 无效移动惩罚：move 类动作但位置几乎没变（被墙/死亡/眩晕）
        if act.get("type") == "move" and hero.alive and not hero.disabled:
            moved = dist(hero.x, hero.y, *self._last_pos)
            if moved < 0.05:
                events = list(events) + [{"type": "invalid_move"}]
        self._last_pos = (hero.x, hero.y)

        done = eng.done
        reward = self._reward_calc.compute(hero, events, done,
                                           eng.state.winner, eng.state.tick)
        # invalid_move 惩罚
        if any(e.get("type") == "invalid_move" for e in events):
            reward += self._engine.rules["reward"]["invalid_move"]

        truncated = self._steps >= self.max_steps and not done
        if truncated and eng.state.winner is None:
            # 截断时也给出当前判定，便于统计
            eng._check_victory()
            if eng.state.winner is not None:
                done = True
                truncated = False
        obs = self._get_obs()
        info = {
            "game_time": eng.state.game_time,
            "events": events,
            "winner": eng.state.winner,
            "end_reason": eng.state.end_reason,
            "kills": hero.kills, "deaths": hero.deaths,
            "gold": hero.gold, "level": hero.level,
            "monster_kills": hero.monster_kills,
        }
        if self.render_mode == "human":
            self._render_frame()
        return obs, float(reward), bool(done), bool(truncated), info

    def render(self):
        if self.render_mode == "human":
            return self._render_frame()
        return None

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None

    # ---------- 内部 ----------
    def _get_obs(self) -> np.ndarray:
        eng = self._engine
        return build_observation(eng.state, eng.player, eng.vision, eng.map)

    def get_obs_dict(self) -> dict:
        eng = self._engine
        return observation_dict(eng.state, eng.player, eng.vision, eng.map)

    def _next_buy_item(self, hero) -> str | None:
        """按预设出装顺序返回下一件可购买的装备。"""
        for iid in BUILD_ORDER:
            if iid not in hero.inventory:
                return iid
        return None

    def _next_upgrade_skill(self, hero) -> str | None:
        """加点优先级：大招 > 一技能 > 二技能。"""
        for sk in ("ultimate", "skill1", "skill2"):
            cfg = hero.config["skills"][sk]
            if hero.skill_levels.get(sk, 0) < cfg["max_level"]:
                return sk
        return None

    def _skill_target(self, hero, eng) -> tuple[float, float]:
        # 最近可见敌人
        best = None
        best_d = 1e9
        for e in eng.state.heroes:
            if e.team == hero.team or not e.alive:
                continue
            in_bush = eng.map.in_bush(e.x, e.y)
            if eng.vision.visible_to_hero(hero, e.x, e.y, in_bush):
                d = dist(hero.x, hero.y, e.x, e.y)
                if d < best_d:
                    best_d, best = d, (e.x, e.y)
        if best is not None:
            return best
        # 朝最近野怪
        for m in eng.state.monsters:
            if m.alive:
                d = dist(hero.x, hero.y, m.x, m.y)
                if d < best_d:
                    best_d, best = d, (m.x, m.y)
        if best is not None:
            return best
        # 敌方基地
        base = next(b for b in eng.state.bases if b.team != hero.team)
        return (base.x, base.y)

    def _render_frame(self):
        if self._renderer is None:
            from visualization.renderer import Renderer
            self._renderer = Renderer()
        self._renderer.draw(self._engine)
