"""随机 Agent：均匀随机选择动作。"""
from __future__ import annotations

import random
from typing import Any

from environment.action_space import N_ACTIONS


class RandomAgent:
    def __init__(self, seed: int | None = None):
        self.rng = random.Random(seed)

    def reset(self) -> None:
        pass

    def act(self, env) -> int:
        return self.rng.randrange(N_ACTIONS)
