from engine.game_engine import GameEngine
from environment.moba_env import MobaEnv


def test_same_seed_same_trajectory():
    """固定种子 → 相同动作序列产生相同对局。"""
    actions = [i % 10 for i in range(500)]

    def run():
        env = MobaEnv(seed=123)
        env.reset()
        states = []
        for a in actions:
            obs, r, done, trunc, info = env.step(a)
            states.append((round(float(obs[0]), 6), round(float(obs[1]), 6),
                           round(info["game_time"], 3), round(r, 6)))
            if done or trunc:
                break
        return states, info["winner"]

    s1, w1 = run()
    s2, w2 = run()
    assert s1 == s2
    assert w1 == w2


def test_engine_deterministic():
    e1 = GameEngine(seed=7)
    e2 = GameEngine(seed=7)
    for i in range(200):
        a = {"type": "move", "target": (50, 50)}
        e1.step(a)
        e2.step(a)
    assert (e1.player.x, e1.player.y) == (e2.player.x, e2.player.y)
    assert e1.state.game_time == e2.state.game_time
