"""回放与数据记录：每步状态、动作、奖励、事件。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from environment.observation import observation_dict


class ReplayRecorder:
    def __init__(self):
        self.records: list[dict[str, Any]] = []

    def record(self, env, action: int, reward: float, info: dict) -> None:
        eng = env._engine
        entry = {
            "step": len(self.records),
            "game_time": eng.state.game_time,
            "action": int(action),
            "reward": round(float(reward), 4),
            "obs_dict": observation_dict(eng.state, eng.player, eng.vision,
                                         eng.map),
            "events": [e for e in info.get("events", [])
                       if isinstance(e, dict)],
        }
        self.records.append(entry)

    def finalize(self, info: dict) -> dict:
        return {
            "steps": len(self.records),
            "winner": info.get("winner"),
            "end_reason": info.get("end_reason"),
            "kills": info.get("kills"), "deaths": info.get("deaths"),
            "gold": info.get("gold"), "level": info.get("level"),
            "monster_kills": info.get("monster_kills"),
            "total_reward": round(sum(r["reward"] for r in self.records), 4),
            "records": self.records,
        }

    def save(self, path: str | Path, info: dict) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.finalize(info), f, ensure_ascii=False, default=float)
