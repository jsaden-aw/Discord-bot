import random

import pytest

from game.character import Character
from game.combat import Fighter, pick_enemies, rewards_for, run_battle
from game.data import CLASSES, ENEMIES
from game.db import Database
from game.skilltree import TREE


def test_grid_is_fully_connected():
    """Every node must be reachable from every class's start node."""
    for info in CLASSES.values():
        seen = {info["start_node"]}
        while True:
            nxt = set(TREE.available(seen))
            if not nxt:
                break
            seen |= nxt
        assert seen == set(TREE.nodes), f"{info['name']} can't reach {set(TREE.nodes) - seen}"


def test_unlock_rules():
    c = Character.new(1, "Test", "warrior")
    assert c.unlocked == {"might_core"}
    ok, msg = c.unlock("shadow_core")
    assert not ok and "connected" in msg
    ok, _ = c.unlock("might_str1")
    assert ok and c.ap == 2
    ok, _ = c.unlock("might_cleave")  # costs 2
    assert ok and c.ap == 0 and "cleave" in c.abilities()
    ok, msg = c.unlock("might_str2")
    assert not ok and "AP" in msg


def test_stats_include_nodes_and_levels():
    c = Character.new(1, "Test", "mage")
    base = CLASSES["mage"]["base"]
    assert c.stats()["mag"] == base["mag"] + 2  # arcana_core gives +2 MAG
    c.gain_xp(50)
    assert c.level == 2 and c.ap == 3 + 3
    assert c.stats()["hp"] == base["hp"] + 5


def test_battle_finishes_and_has_a_log():
    players = [Fighter.from_character(Character.new(i, f"P{i}", cls)) for i, cls in enumerate(CLASSES)]
    enemies = pick_enemies(1, len(players), random.Random(1))
    result = run_battle(players, enemies, seed=42)
    assert result.winner in ("players", "enemies", None)
    assert result.log and len(result.hp_after_round) == result.rounds


def test_strong_party_beats_slimes():
    hero = Character.new(1, "Hero", "warrior")
    hero.level = 10
    slime = next(e for e in ENEMIES if e["id"] == "slime")
    result = run_battle([Fighter.from_character(hero)], [Fighter.from_enemy(slime)], seed=1)
    assert result.winner == "players"


def test_healer_heals():
    cleric = Character.new(1, "Cleric", "cleric")
    cleric.unlocked |= {"faith_mag1", "faith_heal"}
    f = Fighter.from_character(cleric)
    f.hp = 5
    ogre = next(e for e in ENEMIES if e["id"] == "ogre")
    result = run_battle([f], [Fighter.from_enemy(ogre)], seed=3)
    assert any("uses Heal" in line for line in result.log)


def test_rewards():
    enemies = pick_enemies(1, 2, random.Random(0))
    xp, gold = rewards_for(enemies)
    assert xp > 0 and gold > 0


def test_db_roundtrip(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    c = Character.new(7, "Saved", "rogue")
    c.unlock("shadow_spd1")
    db.save(c)
    loaded = db.get(7)
    assert loaded == c
    db.delete(7)
    assert db.get(7) is None
