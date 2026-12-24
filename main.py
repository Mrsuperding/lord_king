"""入口：可视化对局（规则 Agent 驱动韩信）。"""
from __future__ import annotations

import argparse

from environment.moba_env import MobaEnv
from agents.rule_based_agent import RuleBasedAgent
from agents.enemy_agent import EnemyAgent


def main(episodes: int = 1, agent: str = "rule"):
    env = MobaEnv(enemy_agent=EnemyAgent(), render_mode="human")
    if agent == "rule":
        player = RuleBasedAgent()
    else:
        from agents.random_agent import RandomAgent
        player = RandomAgent()
    for ep in range(episodes):
        obs, _ = env.reset()
        done = truncated = False
        while not (done or truncated):
            action = player.act(env)
            obs, reward, done, truncated, info = env.step(action)
        print(f"Episode {ep}: winner={info['winner']} reason={info['end_reason']} "
              f"K/D={info['kills']}/{info['deaths']} gold={info['gold']:.0f}")
    env.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=1)
    ap.add_argument("--agent", choices=["rule", "random"], default="rule")
    args = ap.parse_args()
    main(args.episodes, args.agent)
