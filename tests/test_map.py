import math

from engine.map_engine import GameMap


def test_map_load():
    m = GameMap.load()
    assert m.width == 100 and m.height == 100
    assert len(m.towers_cfg) == 6
    assert len(m.jungle_camps) == 8
    assert len(m.bushes) == 6


def test_bounds_and_clamp():
    m = GameMap.load()
    assert m.in_bounds(50, 50)
    assert not m.in_bounds(-1, 50)
    assert m.clamp(-5, 105) == (0.0, 100.0)


def test_bush_and_river():
    m = GameMap.load()
    assert m.in_bush(30, 30)
    assert not m.in_bush(50, 50)
    assert m.in_river(50, 50)  # 对角线上
    assert not m.in_river(10, 10)


def test_lanes():
    m = GameMap.load()
    for lane in ("top", "mid", "bot"):
        wps = m.lane_waypoints(lane)
        assert len(wps) == 3
        assert wps[0] == (12.0, 12.0) and wps[-1] == (88.0, 88.0)
