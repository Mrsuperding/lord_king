from engine.game_engine import GameEngine
from entities import Hero, dist, apply_control
from engine.damage_pipeline import compute_damage, skill_damage


def _engine():
    return GameEngine(seed=42)


def test_skill_damage_and_cooldown():
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 3, hero.y
    hp0 = enemy.hp
    events = eng.combat.cast_skill(hero, "skill2", enemy.x, enemy.y,
                                    [enemy], 0.0)
    assert any(e["type"] == "skill_cast" for e in events)
    # 冷却中不能再放
    assert not eng.combat.can_cast(hero, "skill2")


def test_skill1_two_stage():
    """一技能：首段击飞 + 5s 二段窗口，二段不击飞。"""
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 3, hero.y
    # 首段
    eng.combat.cast_skill(hero, "skill1", enemy.x, enemy.y, [enemy], 0.0)
    assert enemy.control.get("knockup", 0) > 0  # 首段击飞
    assert hero.skill1_window > 0  # 二段窗口开启
    # 二段（窗口内，冷却不阻挡）
    enemy.control.clear()
    eng.combat.cast_skill(hero, "skill1", enemy.x, enemy.y, [enemy], 1.0)
    assert enemy.control.get("knockup", 0) == 0  # 二段不击飞
    assert hero.skill1_window == 0  # 窗口关闭
    assert hero.skill_state["skill1"]["cd"] > 0  # 进入冷却


def test_skill2_enhanced_basic():
    """二技能：后跳 + 强化普攻横扫。"""
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 3, hero.y
    x0, y0 = hero.x, hero.y
    eng.combat.cast_skill(hero, "skill2", enemy.x, enemy.y, [enemy], 0.0)
    # 后跳：远离目标
    assert dist(hero.x, hero.y, x0, y0) > 5.0
    assert hero.enhanced_basic is not None
    # 强化普攻：横扫造成伤害
    hero.x, hero.y = enemy.x - 2, enemy.y
    hero.attack_cd = 0.0
    hp0 = enemy.hp
    events = eng.combat.basic_attack(hero, enemy, 1.0)
    assert any(e["type"] == "enhanced_basic_hit" for e in events)
    assert enemy.hp < hp0
    assert hero.enhanced_basic is None  # 消耗掉


def test_ultimate_multi_strike_and_immune():
    """大招：4 段伤害、霸体、减伤、最后一段击飞。"""
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 3, hero.y
    eng.combat.cast_skill(hero, "ultimate", enemy.x, enemy.y, [enemy], 0.0)
    assert hero.pending_ult is not None
    assert hero.immune_to_control  # 霸体
    assert hero.damage_reduction > 0  # 减伤
    # 霸体期间不受硬控
    apply_control(hero, "stun", 1.0)
    assert hero.control.get("stun", 0) == 0
    # tick 4 次
    hits = 0
    for _ in range(40):
        for ev in eng.combat.tick_ultimate(hero, [enemy], 0.1):
            if ev["type"] == "skill_hit":
                hits += 1
                if ev.get("ult_strike") and ev["damage"] > 0:
                    pass
    assert hits == 4  # 4 段
    assert hero.pending_ult is None
    assert enemy.control.get("knockup", 0) > 0  # 最后一段击飞


def test_passive_fourth_attack():
    """被动：第 4 次普攻额外伤害 + 击飞。"""
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 2, hero.y
    passive_events = []
    for i in range(4):
        hero.attack_cd = 0.0
        events = eng.combat.basic_attack(hero, enemy, 0.0)
        passive_events += [e for e in events if e["type"] == "passive_hit"]
    assert len(passive_events) == 1  # 第 4 次触发
    assert enemy.control.get("knockup", 0) > 0


def test_mana_cost():
    eng = _engine()
    hero = eng.player
    mana0 = hero.mana
    eng.combat.cast_skill(hero, "skill1", hero.x + 5, hero.y, [], 0.0)
    assert hero.mana < mana0


def test_basic_attack():
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 2, hero.y
    hp0 = enemy.hp
    assert hero.try_attack(enemy)
    dealt = compute_damage(hero, enemy, hero.effective_attack, is_basic=True)
    assert enemy.hp < hp0
    # 攻击间隔内不能再攻击
    assert not hero.try_attack(enemy)


def test_damage_pipeline_armor():
    """护甲减伤公式：armor/(602+armor)。"""
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.armor = 602.0  # 50% 减伤
    raw = 1000.0
    hp0 = enemy.hp
    compute_damage(hero, enemy, raw)
    assert abs((hp0 - enemy.hp) - 500.0) < 1.0


def test_true_damage_ignores_armor():
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.armor = 10000.0
    hp0 = enemy.hp
    compute_damage(hero, enemy, 1000.0, damage_type="true")
    assert abs((hp0 - enemy.hp) - 1000.0) < 1.0


def test_smite():
    """惩戒：1500 真实伤害 + 眩晕，仅野怪/小兵。"""
    eng = _engine()
    hero = eng.player
    m = eng.state.monsters[0]
    hero.x, hero.y = m.x, m.y
    m.hp = 1000.0
    events = eng.combat.smite(hero, m)
    assert any(e["type"] == "smite" for e in events)
    assert not m.alive  # 1500 > 1000
    assert hero.smite_cd > 0
    # 冷却中不能再用
    assert not eng.combat.can_smite(hero)


def test_control_affects_monsters():
    """控制（击飞/减速）作用于野怪。"""
    eng = _engine()
    m = eng.state.monsters[0]
    apply_control(m, "knockup", 0.5)
    assert m.control.get("knockup", 0) > 0
    assert m.disabled


def test_hero_death_and_respawn():
    eng = _engine()
    hero = eng.player
    hero.hp = 1
    died = hero.take_damage(100)
    assert died and not hero.alive
    hero.respawn_timer = 0.0
    eng._update_heroes(0.1)
    assert hero.alive and hero.hp == hero.max_hp


def test_monster_kill_grants_reward():
    eng = _engine()
    hero = eng.player
    m = eng.state.monsters[0]
    hero.x, hero.y = m.x, m.y
    gold0, xp0 = hero.gold, hero.xp
    m.hp = 1
    eng._on_kill(hero, m)
    assert hero.gold > gold0 and hero.xp > xp0
    assert m.respawn_timer > 0


def test_base_destroy_ends_game():
    eng = _engine()
    red_base = next(b for b in eng.state.bases if b.team == "red")
    eng._on_base_destroyed(red_base, eng.player)
    assert eng.done and eng.state.winner == "blue"


def test_buy_item_and_stats():
    """购买装备后属性聚合。"""
    eng = _engine()
    hero = eng.player
    hero.gold = 3000
    eng._buy_item(hero, "chase_blade")
    assert "chase_blade" in hero.inventory
    assert hero.bonus_ad >= 25
    # 金币不足
    hero.gold = 0
    eng._buy_item(hero, "shadow_axe")
    assert "shadow_axe" not in hero.inventory


def test_jungle_stacks():
    """打野刀层数：击杀野怪 +1 层，攻击力提升。"""
    eng = _engine()
    hero = eng.player
    hero.gold = 3000
    eng._buy_item(hero, "chase_blade")
    ad0 = hero.bonus_ad
    m = eng.state.monsters[0]
    m.hp = 1
    eng._on_kill(hero, m)
    assert hero.jungle_stacks == 1
    assert hero.bonus_ad > ad0
