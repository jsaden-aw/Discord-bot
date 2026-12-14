"""💰 Loot: Tech II module drops, hacking credits, Relic Marks, rare weapons and armor, lawless-space goods."""
import random

from test_universe import dock_at, in_space, pilot

from game import minigames as MG
from game import relichunt as RH
from game import universe as U
from game import wardrobe as WARDROBE
from game.data import COMMODITIES, ITEMS, PARTS, SYSTEMS


def _in(c, system_id):
    in_space(c, system_id)


def test_tech_ii_modules_drop_and_ride_aboard_until_you_dock():
    c = pilot(level=20, ship=True)
    _in(c, "kessra")
    line = U.roll_t2_module(c, random.Random(1), chance=1.0)
    (pid, n), = c.flags["aboard_parts"].items()
    assert pid in U.t2_modules() and n == 1 and "Tech II" in line
    st = next(k for k, v in __import__("game.data", fromlist=["STATIONS"]).STATIONS.items() if v["system"] == "kessra")
    in_space(c, "kessra", f"station:{st}")
    ok, msg = U.dock(c)
    assert ok and "aboard_parts" not in c.flags and c.store[st][pid] == 1, msg
    assert U.roll_t2_module(c, random.Random(1), chance=0.0) == ""


def test_cracked_cores_pay_credits_scaled_by_security():
    pays = {}
    for sid in ("teshra", "kessra"):
        c = pilot(level=20, ship=True)
        _in(c, sid)
        c.gold = 0
        MG.hack_credits(c, random.Random(3))
        pays[U.sec_band(SYSTEMS[sid])] = c.gold
    assert 5_000 <= pays["high"] <= 10_000 or pays["high"] == 50_000
    low = [b for b in pays if b != "high"]
    assert all(pays[b] > pays["high"] for b in low)


def test_relic_marks_buy_tech_ii_blueprint_copies():
    c = pilot(level=20, ship=True)
    dock_at(c, "port_calder")
    plan = RH.exchange_plans()[0]
    ok, why = RH.buy_plan(c, plan)
    assert not ok and "Relic Marks" in why
    c.flags["relic_marks"] = RH.MARK_PRICE + 1
    ok, msg = RH.buy_plan(c, plan)
    assert ok and RH.marks(c) == 1 and any(b["bp"] == plan and b["kind"] == "bpc" for b in c.bps)


def test_rare_weapons_and_armor_drop_on_foot():
    slots = {ITEMS[i]["slot"] for i in WARDROBE.pool(40)}
    assert {"weapon", "armor", "head", "hands", "feet"} <= slots


def test_low_and_null_sec_drop_better_goods_that_refine():
    c = pilot(level=20, ship=True)
    _in(c, "teshra")
    assert U.band_loot(c, 6, random.Random(1)) == {}
    low = next(s for s, v in SYSTEMS.items() if U.sec_band(v) == "low")
    null = next(s for s, v in SYSTEMS.items() if U.sec_band(v) == "null")
    _in(c, low)
    got_low = U.band_loot(c, 6, random.Random(1))
    _in(c, null)
    got_null = U.band_loot(c, 6, random.Random(1))
    assert "plundered_alloys" in got_low and "capital_wreckage" in got_null
    assert COMMODITIES["capital_wreckage"]["refine"] and COMMODITIES["black_box_cores"]["price"] > 500


def test_whos_active_lists_everyone_by_last_click(tmp_path):
    from game.db import Database
    from cogs.menu import roster_screen
    db = Database(str(tmp_path / "t.db"))
    a, b = pilot(level=5), pilot(level=9)
    b.user_id, b.name = 2, "Mancake"
    db.save(a)
    db.save(b)
    db.touch(2, 1000.0)
    bot = type("B", (), {"db": db})()
    text = roster_screen(bot, a, now=1300.0)["embed"].description
    assert text.index("Mancake") < text.index("Test") and "5 min ago" in text and "not since" in text


def test_rare_finds_are_announced_but_rewards_and_basics_are_not():
    from game import brag as BRAG
    BRAG.drain()
    c = pilot(level=20, ship=True)
    dock_at(c, "port_calder")
    basic = next(b for b in __import__("game.data", fromlist=["BLUEPRINTS"]).BLUEPRINTS if U.bp_tier(b) == 1)
    U.grant_blueprint(c, (basic, "bpc", 3))
    t2 = RH.exchange_plans()[0]
    U.grant_blueprint(c, (t2, "bpc", 2), shout=False)  # a purchase or reward: not a find
    assert BRAG.drain() == []
    U.grant_blueprint(c, (t2, "bpc", 2))
    U.roll_t2_module(c, random.Random(1), chance=1.0)
    WARDROBE.give(c, "brood_talon")
    c.flags["relic_marks"] = 20
    RH.buy_plan(c, t2)
    found = BRAG.drain()
    assert len(found) == 3 and all(name == c.name for _, name, _ in found)
