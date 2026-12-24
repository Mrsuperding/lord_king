"""地图引擎：加载 JSON 地图配置，提供碰撞与地形查询。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from entities import dist

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class GameMap:
    def __init__(self, config: dict[str, Any]):
        self.width = config["width"]
        self.height = config["height"]
        self.blue_base_cfg = config["blue_base"]
        self.red_base_cfg = config["red_base"]
        self.lanes = config["lanes"]
        self.towers_cfg = config["towers"]
        self.bushes = config["bushes"]
        self.river = config["river"]
        self.jungle_camps = config["jungle_camps"]

    @classmethod
    def load(cls, path: str | Path | None = None) -> "GameMap":
        path = path or (CONFIG_DIR / "map.json")
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def in_bounds(self, x: float, y: float) -> bool:
        return 0.0 <= x <= self.width and 0.0 <= y <= self.height

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        return (min(max(x, 0.0), float(self.width)),
                min(max(y, 0.0), float(self.height)))

    def in_bush(self, x: float, y: float) -> bool:
        return any(dist(x, y, b["x"], b["y"]) <= b["radius"] for b in self.bushes)

    def in_river(self, x: float, y: float) -> bool:
        # 河道为对角线带状区域（左下-右上对角线，宽度 width）
        w = self.river["width"]
        # 对角线 x + y = width (从 (0,100) 到 (100,0))
        d = abs(x + y - self.width)
        return d <= w / 2

    def lane_waypoints(self, lane: str) -> list[tuple[float, float]]:
        return [(p[0], p[1]) for p in self.lanes[lane]]
