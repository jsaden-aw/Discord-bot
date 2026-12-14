import random

from game import universe as U
from game import wardrobe as W
from game.character import Character
from game.data import BLUEPRINTS, ITEMS
from game.shop_art import render_gear, render_shop, tab_items


class Always(random.Random):
    """Every roll lands: random() is 0."""
    def random(self):
        return 0.0


def pilot(level=20):
    c = Character.new(1, "Test", "gunner")
    c.level, c.gold = level, 100_000
    c.location, c.docked = "teshra", None
    return c


def test_wardrobe_data_is_sound():
    assert W.check() == []
    rare = [i for i, it in ITEMS.items() if it.get("wardrobe")]
    assert len(rare) >= 20
    assert all(BLUEPRINTS[f"bp_{i}"].get("drop_only") for i in rare)
    assert {ITEMS[i]["slot"] for i in rare} == {"head", "hands", "feet", "weapon", "armor"}


def test_better_pieces_need_tougher_enemies():
    low, high = set(W.pool(1)), set(W.pool(40))
    assert low < high
    assert all(ITEMS[i]["wardrobe"] == 1 for i in low)


def test_roll_is_rare_and_can_give_both():
    c = pilot()
    rng = random.Random(1)
    hits = sum(bool(W.roll(c, 20, rng)) for _ in range(2000))
    assert 4 <= hits <= 60  # about 1.4% of fights
    c = pilot()
    out = W.roll(c, 20, Always())
    assert "Rare find" in out and "👕" in out.splitlines()[0]
    assert any(ITEMS[g].get("wardrobe") for g in c.gear)


def test_duplicate_piece_goes_to_storage_then_equips():
    c = pilot()
    piece = W.pool(1)[0]
    W.give(c, piece)
    assert piece in c.gear
    before = c.stats()
    ok, _ = c.equip(piece)
    assert ok and c.equipped[ITEMS[piece]["slot"]] == piece
    assert c.stats() != before
    c.location, c.docked = "teshra", next(iter(U.STATIONS))
    c.location = U.STATIONS[c.docked]["system"]
    assert "spare" in W.give(c, piece)
    assert U.stored(c, c.docked, piece) == 1


def test_ship_blueprint_drops_never_give_clothing():
    rng = random.Random(3)
    for _ in range(3000):
        got = U.roll_blueprint(40, rng, 1.0)
        assert not got or not BLUEPRINTS[got[0]].get("wardrobe")


def test_clothing_tab_renders():
    c = pilot()
    W.give(c, W.pool(40)[-1])
    assert tab_items(c, "clothing")
    assert render_shop(c, "clothing").getbuffer().nbytes > 1000
    assert render_gear(c).getbuffer().nbytes > 1000
