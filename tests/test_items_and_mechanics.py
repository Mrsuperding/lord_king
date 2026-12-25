"""文档验收清单 v3：装备唯一被动/合成/出售、复活甲、名刀、终结、加点、时间窗。"""
from engine.game_engine import GameEngine
from entities import Hero, Monster, Minion
from engine.damage_pipeline import compute_damage


def _engine():
    return GameEngine(seed=42)


def _rich_hero(eng, gold=20000):
    hero = eng.player
    hero.gold = gold
    return hero


# ---------- 9. 打野刀时间窗 ----------
def test_jungle_time_window_minion_gold():
    """4 分钟前打野刀吃线只拿 50% 金币。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "chase_blade")
    eng.state.game_time = 100.0  # 4 分钟前
    m = Minion(x=hero.x, y=hero.y, radius=0.5, hp=1, max_hp=450, team="red",
               attack=0, lane="mid")
    gold0 = hero.gold
    eng._on_kill(hero, m)
    gained = hero.gold - gold0
    assert gained == 15.0  # 30 * 0.5
    # 4 分钟后全额
    eng.state.game_time = 300.0
    m2 = Minion(x=hero.x, y=hero.y, radius=0.5, hp=1, max_hp=450, team="red",
                attack=0, lane="mid")
    gold1 = hero.gold
    eng._on_kill(hero, m2)
    assert hero.gold - gold1 == 30.0


def test_jungle_minion_damage_reduction():
    """10 分钟前打野刀对兵线伤害降低 25%。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "chase_blade")
    eng.combat._game_time = 100.0
    m = Minion(x=hero.x, y=hero.y, radius=0.5, hp=10000, max_hp=10000,
               team="red", attack=0, lane="mid")
    hero.attack_cd = 0.0
    hp0 = m.hp
    eng.combat.basic_attack(hero, m, 0.0)
    dealt = hp0 - m.hp
    # 无打野刀对照
    hero.inventory.clear()
    eng._recalc_stats(hero)
    m2 = Minion(x=hero.x, y=hero.y, radius=0.5, hp=10000, max_hp=10000,
                team="red", attack=0, lane="mid")
    hero.attack_cd = 0.0
    hp1 = m2.hp
    eng.combat.basic_attack(hero, m2, 0.0)
    dealt2 = hp1 - m2.hp
    assert dealt < dealt2  # 有打野刀打兵更疼→更少


# ---------- 10. 装备唯一被动/合成/出售 ----------
def test_unique_passive_no_double():
    """同名唯一被动不叠加（两把暗影战斧只算一次切割穿透）。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "shadow_axe")
    pen1 = hero.armor_pen_flat
    eng._buy_item(hero, "shadow_axe")
    pen2 = hero.armor_pen_flat
    assert pen2 == pen1  # 唯一被动不叠加


def test_recipe_synthesis():
    """合成：贪婪之噬需要先有追击刀锋，合成消耗小件。"""
    eng = _engine()
    hero = _rich_hero(eng)
    # 直接买大件失败
    eng._buy_item(hero, "greed_blade")
    assert "greed_blade" not in hero.inventory
    # 先买小件再合成
    eng._buy_item(hero, "chase_blade")
    eng._buy_item(hero, "greed_blade")
    assert "greed_blade" in hero.inventory
    assert "chase_blade" not in hero.inventory  # 小件被消耗
    assert hero.bonus_ad >= 90


def test_sell_item_refund():
    """出售返还 70% 总价。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "shadow_axe")
    gold0 = hero.gold
    eng._sell_item(hero, "shadow_axe")
    assert "shadow_axe" not in hero.inventory
    assert hero.gold == gold0 + 2090 * 0.7
    assert hero.bonus_ad == 0.0


def test_endless_crit_dmg():
    """无尽：暴击效果 200% + 20% + 暴击率加成。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "endless_blade")
    # 20% 暴击率 → +20% 基础 + 10% 比例加成 = 2.3
    assert abs(hero.crit_dmg - 2.3) < 0.01


# ---------- 11. 复活甲 ----------
def test_revive_item():
    """复活甲：死亡 2s 后原地复活，最多 2 次。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "sage_shield")
    assert hero.revive_charges == 2
    x0, y0 = hero.x, hero.y
    # 第一次死亡 → 原地复活
    eng._on_hero_death(hero, None)
    assert hero.revive_charges == 1
    assert not hero.alive
    hero.respawn_timer = 0.0
    eng._update_heroes(0.1)
    assert hero.alive
    assert abs(hero.x - x0) < 0.1  # 原地
    assert hero.hp > 0
    # 第二次死亡 → 最后一次原地复活（charges 1→0）
    eng._on_hero_death(hero, None)
    assert hero.revive_charges == 0
    hero.respawn_timer = 0.0
    eng._update_heroes(0.1)
    assert hero.alive
    assert abs(hero.x - x0) < 0.1  # 仍原地
    # 第三次死亡 → charges 用完，正常回基地复活
    eng._on_hero_death(hero, None)
    hero.respawn_timer = 0.0
    eng._update_heroes(0.1)
    assert hero.alive
    base = next(b for b in eng.state.bases if b.team == "blue")
    assert abs(hero.x - base.x) < 0.1  # 回基地


# ---------- 名刀 ----------
def test_guard_save():
    """名刀：致命伤免死 1s，CD 120s。"""
    eng = _engine()
    hero = _rich_hero(eng)
    eng._buy_item(hero, "blade_of_despair")
    # 致命伤 → _on_hero_death 触发免死
    hero.hp = 1.0
    hero.alive = True
    eng._on_hero_death(hero, None)
    assert hero.alive  # 免死
    assert hero.guard_save_cd > 0
    assert hero.hp >= 1.0
    # CD 中再次死亡 → 真死
    hero.hp = 1.0
    hero.alive = True
    eng._on_hero_death(hero, None)
    assert not hero.alive


# ---------- 终结 ----------
def test_execute():
    """终结：16% 已损失生命真实伤害；击杀后 CD -90%。"""
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 2, hero.y
    enemy.hp = enemy.max_hp * 0.2  # 残血
    missing = enemy.max_hp - enemy.hp
    events = eng.combat.execute(hero, enemy)
    assert any(e["type"] == "execute" for e in events)
    expected = missing * 0.16
    assert abs(events[0]["damage"] - expected) < 1.0
    # 冷却中不可用
    assert not eng.combat.can_execute(hero)


# ---------- 5. 技能加点 ----------
def test_skill_upgrade():
    """加点：技能点消耗、等级上限。"""
    eng = _engine()
    hero = eng.player
    hero.skill_points = 3
    lvl0 = hero.skill_levels["skill1"]
    eng._upgrade_skill(hero, "skill1")
    assert hero.skill_levels["skill1"] == lvl0 + 1
    assert hero.skill_points == 2
    # 加满
    hero.skill_levels["skill1"] = 6
    eng._upgrade_skill(hero, "skill1")
    assert hero.skill_levels["skill1"] == 6  # 上限


def test_level_up_grants_skill_point():
    """升级给技能点并自动加点。"""
    eng = _engine()
    hero = eng.player
    hero.xp = eng.economy.xp_table[hero.level]  # 恰好升级
    lvl0 = hero.level
    eng._update_heroes(0.1)
    assert hero.level == lvl0 + 1
    assert hero.skill_points == 0  # 自动加点消耗


# ---------- 12. 观测一致性 ----------
def test_observation_new_fields():
    """新字段（execute_cd/guard_immune/revive_charges）出现在观测中。"""
    from environment.observation import build_observation, OBS_DIM
    eng = _engine()
    hero = eng.player
    obs = build_observation(eng.state, hero, eng.vision, eng.map)
    assert obs.shape == (OBS_DIM,)
    # execute_cd 归一化后为 0（初始无 CD）
    assert obs[20] == 0.0
