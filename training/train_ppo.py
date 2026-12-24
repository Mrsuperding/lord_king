"""PPO 训练入口：支持保存/加载/断点续训/日志。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback

from environment.moba_env import MobaEnv
from agents.enemy_agent import EnemyAgent

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
LOG_PATH = MODEL_DIR / "train_log.jsonl"


class EpisodeStatsCallback(BaseCallback):
    """每局结束记录胜负/奖励/金币/击杀。"""

    def __init__(self, log_path: Path, verbose: int = 0):
        super().__init__(verbose)
        self.log_path = log_path
        self._ep_reward = 0.0
        self._ep_len = 0
        self._n_episodes = 0

    def _on_step(self) -> bool:
        infos = self.locals.get("infos", [])
        dones = self.locals.get("dones", [])
        for info, done in zip(infos, dones):
            self._ep_reward += info.get("episode_reward_delta", 0.0)
            self._ep_len += 1
            if done:
                self._n_episodes += 1
                rec = {
                    "episode": self._n_episodes,
                    "timesteps": self.num_timesteps,
                    "winner": info.get("winner"),
                    "kills": info.get("kills"), "deaths": info.get("deaths"),
                    "gold": info.get("gold"), "level": info.get("level"),
                    "monster_kills": info.get("monster_kills"),
                }
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                self._ep_reward = 0.0
                self._ep_len = 0
        return True


def make_env(seed: int | None = None):
    return MobaEnv(seed=seed, enemy_agent=EnemyAgent())


def train(total_timesteps: int = 100_000, model_path: str | None = None,
          seed: int | None = None, n_envs: int = 1):
    MODEL_DIR.mkdir(exist_ok=True)
    if model_path and Path(model_path).exists():
        model = PPO.load(model_path)
        print(f"续训: {model_path}")
    else:
        model = PPO("MlpPolicy", make_env(seed), verbose=1, seed=seed,
                    n_steps=256, batch_size=64, gamma=0.99)
    callback = EpisodeStatsCallback(LOG_PATH)
    model.learn(total_timesteps=total_timesteps, callback=callback)
    out = str(MODEL_DIR / "ppo_moba.zip")
    model.save(out)
    print(f"模型已保存: {out}")
    return model


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timesteps", type=int, default=100_000)
    ap.add_argument("--resume", type=str, default=None, help="续训模型路径")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()
    train(args.timesteps, args.resume, args.seed)


if __name__ == "__main__":
    main()
