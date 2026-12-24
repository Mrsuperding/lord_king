"""批量模拟运行器：无画面高速模拟 + 统计。"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

from environment.moba_env import MobaEnv
from visualization.replay import ReplayRecorder


def run_episodes(agent_factory: Callable[[], Any], n_episodes: int = 100,
                 seed: int | None = None, save_replays_dir: str | None = None,
                 max_steps: int = 3000) -> dict[str, Any]:
    """运行 n 局并返回统计。agent_factory 每局返回一个新 agent。"""
    stats = {"rewards": [], "wins": [], "kills": [], "deaths": [],
             "gold": [], "levels": [], "monster_kills": [],
             "steps": [], "durations": [], "end_reasons": []}
    total_steps = 0
    t0 = time.perf_counter()
    for ep in range(n_episodes):
        ep_seed = None if seed is None else seed + ep
        env = MobaEnv(seed=ep_seed, max_steps=max_steps)
        agent = agent_factory()
        obs, _ = env.reset(seed=ep_seed)
        recorder = ReplayRecorder() if save_replays_dir else None
        done = truncated = False
        ep_reward = 0.0
        steps = 0
        while not (done or truncated):
            action = agent.act(env)
            obs, reward, done, truncated, info = env.step(action)
            ep_reward += reward
            steps += 1
            if recorder:
                recorder.record(env, action, reward, info)
        stats["rewards"].append(ep_reward)
        stats["wins"].append(1 if info.get("winner") == "blue" else 0)
        stats["kills"].append(info.get("kills", 0))
        stats["deaths"].append(info.get("deaths", 0))
        stats["gold"].append(info.get("gold", 0))
        stats["levels"].append(info.get("level", 1))
        stats["monster_kills"].append(info.get("monster_kills", 0))
        stats["steps"].append(steps)
        stats["end_reasons"].append(info.get("end_reason"))
        if recorder and save_replays_dir:
            recorder.save(Path(save_replays_dir) / f"episode_{ep}.json", info)
        total_steps += steps
        env.close()
    elapsed = time.perf_counter() - t0
    return {
        "n_episodes": n_episodes,
        "win_rate": float(np.mean(stats["wins"])),
        "avg_reward": float(np.mean(stats["rewards"])),
        "avg_kills": float(np.mean(stats["kills"])),
        "avg_deaths": float(np.mean(stats["deaths"])),
        "avg_gold": float(np.mean(stats["gold"])),
        "avg_level": float(np.mean(stats["levels"])),
        "avg_monster_kills": float(np.mean(stats["monster_kills"])),
        "avg_steps": float(np.mean(stats["steps"])),
        "end_reasons": {r: stats["end_reasons"].count(r)
                        for r in set(stats["end_reasons"])},
        "total_steps": total_steps,
        "elapsed_sec": elapsed,
        "steps_per_sec": total_steps / elapsed if elapsed > 0 else 0.0,
        "raw": stats,
    }
