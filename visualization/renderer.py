"""Pygame 渲染器：纯可视化层，可完全关闭。"""
from __future__ import annotations

import math
from typing import Any

SCALE = 8  # 地图格 -> 像素


class Renderer:
    def __init__(self, width: int = 800, height: int = 800):
        import pygame
        self.pygame = pygame
        pygame.init()
        self.screen = pygame.display.set_mode((width, height))
        pygame.display.set_caption("MOBA AI Training Simulator")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont(None, 20)

    def draw(self, engine) -> None:
        pg = self.pygame
        st = engine.state
        self.screen.fill((30, 60, 30))
        m = engine.map
        # 河道
        pg.draw.line(self.screen, (40, 90, 140), (0, m.height * SCALE),
                     (m.width * SCALE, 0), int(m.river["width"] * SCALE))
        # 草丛
        for b in m.bushes:
            pg.draw.circle(self.screen, (20, 90, 20),
                           (int(b["x"] * SCALE), int(b["y"] * SCALE)),
                           int(b["radius"] * SCALE))
        # 分路
        for lane, wps in m.lanes.items():
            pts = [(int(x * SCALE), int(y * SCALE)) for x, y in
                   [(p[0], p[1]) for p in wps]]
            pg.draw.lines(self.screen, (90, 80, 60), False, pts, 3)
        # 基地
        for b in st.bases:
            color = (60, 120, 255) if b.team == "blue" else (255, 80, 80)
            if not b.alive:
                color = (80, 80, 80)
            pg.draw.circle(self.screen, color,
                           (int(b.x * SCALE), int(b.y * SCALE)), 16)
        # 塔
        for t in st.towers:
            color = (60, 120, 255) if t.team == "blue" else (255, 80, 80)
            if not t.alive:
                color = (80, 80, 80)
            pg.draw.rect(self.screen, color,
                         (int(t.x * SCALE) - 6, int(t.y * SCALE) - 6, 12, 12))
        # 野怪
        for mo in st.monsters:
            if mo.alive:
                pg.draw.circle(self.screen, (160, 120, 60),
                               (int(mo.x * SCALE), int(mo.y * SCALE)), 6)
        # 小兵
        for mi in st.minions:
            color = (120, 160, 255) if mi.team == "blue" else (255, 160, 120)
            pg.draw.circle(self.screen, color,
                           (int(mi.x * SCALE), int(mi.y * SCALE)), 3)
        # 英雄
        for h in st.heroes:
            if not h.alive:
                continue
            color = (80, 200, 255) if h.team == "blue" else (255, 80, 80)
            pg.draw.circle(self.screen, color,
                           (int(h.x * SCALE), int(h.y * SCALE)), 10)
            pg.draw.circle(self.screen, (255, 255, 255),
                           (int(h.x * SCALE), int(h.y * SCALE)), 10, 1)
            # 血条
            hp_ratio = h.hp / h.max_hp
            pg.draw.rect(self.screen, (0, 0, 0),
                         (int(h.x * SCALE) - 12, int(h.y * SCALE) - 18, 24, 4))
            pg.draw.rect(self.screen, (0, 255, 0),
                         (int(h.x * SCALE) - 12, int(h.y * SCALE) - 18,
                          int(24 * hp_ratio), 4))
        # HUD
        p = st.heroes[0]
        txt = (f"t={st.game_time:.0f}s  HP={p.hp:.0f}/{p.max_hp:.0f}  "
               f"MP={p.mana:.0f}  Lv{p.level}  G={p.gold:.0f}  "
               f"K/D={p.kills}/{p.deaths}  Mon={p.monster_kills}")
        self.screen.blit(self.font.render(txt, True, (255, 255, 255)), (10, 10))
        if st.winner:
            w = self.font.render(f"WINNER: {st.winner} ({st.end_reason})",
                                 True, (255, 255, 0))
            self.screen.blit(w, (300, 400))
        pg.display.flip()
        self.clock.tick(10)
        for ev in pg.event.get():
            if ev.type == pg.QUIT:
                pg.quit()

    def close(self) -> None:
        self.pygame.quit()
