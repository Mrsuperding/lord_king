from engine.game_engine import GameEngine
from entities import Hero, dist


def _engine():
    return GameEngine(seed=42)


def test_skill_damage_and_cooldown():
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    # 把敌人拉到旁边
    enemy.x, enemy.y = hero.x + 3, hero.y
    hp0 = enemy.hp
    events = eng.combat.cast_skill(hero, "skill2", enemy.x, enemy.y,
                                    [enemy])
    assert any(e["type"] == "skill_hit" for e in events)
    assert enemy.hp < hp0
    # 冷却中不能再放
    assert not eng.combat.can_cast(hero, "skill2")


def test_mana_cost():
    eng = _engine()
    hero = eng.player
    mana0 = hero.mana
    eng.combat.cast_skill(hero, "skill1", hero.x + 5, hero.y, [])
    assert hero.mana < mana0


def test_basic_attack():
    eng = _engine()
    hero = eng.player
    enemy = eng.state.heroes[1]
    enemy.x, enemy.y = hero.x + 2, hero.y
    hp0 = enemy.hp
    assert hero.try_attack(enemy, 0.0)
    assert enemy.hp < hp0
    # 攻击间隔内不能再攻击
    assert not hero.try_attack(enemy, 0.0)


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
