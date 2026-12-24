import numpy as np
from gymnasium.utils.env_checker import check_env

from environment.moba_env import MobaEnv
from environment.observation import OBS_DIM
from environment.action_space import N_ACTIONS
from agents.enemy_agent import EnemyAgent


def test_spaces():
    env = MobaEnv()
    obs, _ = env.reset(seed=1)
    assert obs.shape == (OBS_DIM,)
    assert env.action_space.n == N_ACTIONS
    assert env.observation_space.contains(obs)


def test_step_returns():
    env = MobaEnv(enemy_agent=EnemyAgent())
    env.reset(seed=2)
    obs, reward, terminated, truncated, info = env.step(5)
    assert isinstance(obs, np.ndarray)
    assert isinstance(reward, float)
    assert isinstance(terminated, bool) and isinstance(truncated, bool)
    assert "game_time" in info


def test_full_episode_runs():
    env = MobaEnv(enemy_agent=EnemyAgent(), max_steps=3000)
    env.reset(seed=3)
    done = truncated = False
    steps = 0
    while not (done or truncated):
        obs, r, done, truncated, info = env.step(steps % N_ACTIONS)
        steps += 1
    assert steps > 0
    assert info["winner"] in ("blue", "red")


def test_gymnasium_checker():
    env = MobaEnv()
    check_env(env, skip_render_check=True)


def test_observation_vision_limit():
    """不可见敌人不应暴露精确位置。"""
    env = MobaEnv()
    env.reset(seed=4)
    eng = env._engine
    hero = eng.player
    enemy = eng.state.heroes[1]
    # 敌人放到远处
    enemy.x, enemy.y = 90, 90
    hero.x, hero.y = 10, 10
    obs = env._get_obs()
    # 敌人段: index 12..24，visible 标志应为 0
    assert obs[12] == 0.0
    # 真实位置不应出现在可见字段
    assert not (obs[13] == 90 / 100 and obs[14] == 90 / 100)
