"""寻路：MVP 用直线移动 + 地图边界约束，接口预留 A* 扩展。"""
from __future__ import annotations

from engine.map_engine import GameMap


class PathFinder:
    def __init__(self, game_map: GameMap):
        self.map = game_map

    def step_towards(self, x: float, y: float, tx: float, ty: float,
                     speed: float, dt: float) -> tuple[float, float]:
        """向目标直线移动一步，返回新坐标（含边界钳制）。"""
        import math
        d = math.hypot(tx - x, ty - y)
        if d < 1e-6:
            return x, y
        step = min(speed * dt, d)
        nx, ny = x + (tx - x) / d * step, y + (ty - y) / d * step
        return self.map.clamp(nx, ny)
