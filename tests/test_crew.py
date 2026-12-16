import random

from game import crew as CREW
from game import universe as U
from game.character import Character


def pilot(level=10, uid=1, cls="gunner"):
    c = Character.new(uid, f"P{uid}", cls)
    c.level, c.gold = level, 100_000
    return c


def test_sidekicks_join_free_and_one_comes_along():
    c = pilot()
    assert not CREW.has_any(c) and CREW.earn(c, 1000) == 0  # no pool until someone joins
    ok, msg = CREW.recruit_sidekick(c, "medic", rng=random.Random(1))
    assert ok and "sidekick" in msg and c.gold == 100_000
    for i in range(CREW.MAX_SIDEKICKS - 1):
        assert CREW.recruit_sidekick(c, None, rng=random.Random(i))[0]
    assert not CREW.recruit_sidekick(c, "vanguard")[0]
    sks = CREW.sidekicks(c)
    assert CREW.active_sidekick(c)["id"] == sks[0]["id"]  # the first one comes along
    assert len({s["name"] for s in sks}) == len(sks)
    assert CREW.set_active(c, sks[2]["id"])[0] and CREW.active_sidekick(c)["id"] == sks[2]["id"]
    assert len(CREW.fill([c], 3)) == 1  # one sidekick each, whatever the free slots


def test_sidekick_learns_only_its_class_at_half_strength():
    c = pilot(level=20)
    CREW.recruit_sidekick(c, "vanguard")
    sk = CREW.sidekicks(c)[0]
    assert sk["nodes"] == [CREW.keystone("vanguard")]
    CREW.data(c)["xp"] = 10 ** 6
    region = set(CREW.region_nodes("vanguard"))
    assert all(n in region for n in CREW.open_nodes(sk))
    outside = next(n for n in CREW._tree().nodes if n not in region)
    assert not CREW.unlock(c, sk["id"], outside)[0]
    base = CREW.sidekick_stats(c, sk)
    while CREW.open_nodes(sk):  # learn the whole class region
        assert CREW.unlock(c, sk["id"], CREW.open_nodes(sk)[0])[0]
    assert set(sk["nodes"]) == region
    full = CREW.sidekick_stats(c, sk)
    tree = CREW._tree()
    gained = sum(tree.nodes[n].get("stats", {}).get("hp", 0) for n in region - {CREW.keystone("vanguard")})
    assert abs((full["hp"] - base["hp"]) - CREW.HALF * gained) <= 1  # half of every node's stats
    assert full["hp"] < c.stats()["hp"] or c.cls != "vanguard"
    assert CREW.sidekick_abilities(sk)  # abilities come in full
    f = CREW.fighter(c, sk)
    assert f.side == "players" and f.stats["hp"] == full["hp"]
    spent = CREW.sidekick_spent(sk)
    c.docked = "port_calder"
    pool = CREW.pool(c)
    assert CREW.retrain(c, sk["id"])[0] and sk["nodes"] == [CREW.keystone("vanguard")]
    assert CREW.pool(c) == pool + spent


def test_crew_xp_comes_on_top_of_what_you_earn():
    c = pilot()
    CREW.recruit_sidekick(c, "medic")
    sp = c.sp
    c.gain_sp(1500)
    assert c.sp == sp + 1500
    assert CREW.pool(c) == round(1500 * CREW.XP_SHARE)


def test_old_crew_become_ship_crew_with_their_xp_back():
    c = pilot()
    c.flags["crew"] = {"xp": 100, "next": 3, "members": [
        {"id": 1, "name": "Ada Holt", "look": [1, 2, 3], "post": "engineer", "spent": 1500, "ranks": {}, "duty": True},
        {"id": 2, "name": "Bram Pike", "look": [1, 2, 3], "post": None, "spent": 0, "ranks": {}}]}
    crew = CREW.ship_crew(c)
    assert [m["role"] for m in crew] == ["armor_mech", "gunner"] and CREW.pool(c) == 1600
    assert CREW.data(c)["next"] == 3 and CREW.sidekicks(c) == []


def test_crew_screens_build():
    from cogs.crew import crew_screen, member_screen, sidekick_screen
    c = pilot()
    c.docked = "port_calder"
    assert crew_screen(c)["embed"]
    CREW.recruit_sidekick(c, "medic")
    CREW.recruit_crew(c, "pilot")
    s = sidekick_screen(c, CREW.sidekicks(c)[0]["id"])
    assert s["attachments"] and len(s["content"]) < 2000
    m = member_screen(c, CREW.ship_crew(c)[0]["id"])
    assert m["embed"]
    for screen in (crew_screen(c), s, m):
        for item in screen["view"].children:
            assert len(getattr(item, "options", [])) <= 25


def test_hands_on_deck_gives_a_sidekick_and_ship_crew():
    from game import quests as Q
    c = Character.new(9, "New", "gunner")
    arc = Q.ARCS["crew"]
    assert 10 <= len(arc["steps"]) <= 15
    note = Q.pay(c, arc["steps"][2]["reward"], "crew")
    assert "sidekick" in note and CREW.sidekicks(c)[0]["cls"] == CREW.COMPLEMENT["gunner"]
    Q.pay(c, arc["steps"][10]["reward"], "crew")
    assert sorted(m["role"] for m in CREW.ship_crew(c)) == ["gunner", "pilot"]
    for arc_id in ("concord", "covenant", "compact"):
        assert Q.ARCS[arc_id]["reward"].get("shipcrew")
    assert Q.ARCS["wren"]["reward"].get("sidekick")


def test_events_can_recruit():
    c = pilot()
    hits = [CREW.maybe(c, 1.0, "crew", random.Random(i), role="scanner") for i in range(3)]
    assert all(hits) and all(m["role"] == "scanner" for m in CREW.ship_crew(c))
    assert CREW.maybe(c, 0.0, "sidekick", random.Random(1)) == ""
    assert CREW.maybe(c, 1.0, "sidekick", random.Random(1)) and len(CREW.sidekicks(c)) == 1


def test_a_broken_fight_cannot_lock_you_in_place_forever():
    import time
    from cogs.battle import Busy
    b = Busy()
    b.add(5)
    assert 5 in b and len(b) == 1
    b._at[5] = time.time() - Busy.STALE - 1
    assert 5 not in b and len(b) == 0
    b.add(6); b.discard(6)
    assert 6 not in b


def test_every_market_good_can_be_picked_in_discord():
    """Player report: no way to buy probes. The picker held only the first 25 of 40+ goods."""
    from cogs.trade import MARKET_CATS, market_screen
    from game import market as M
    from game.data import COMMODITIES
    from game.db import Database

    class Bot:
        db = Database(":memory:")
    c = pilot()
    c.docked = "halcyon_bastion"
    reachable = set()
    for k, _ in MARKET_CATS:
        pick = market_screen(Bot, c, None, f"cat:{k}")["view"].children[0]
        opts = getattr(pick, "item", pick).options
        assert len(opts) <= 25
        reachable |= {o.value for o in opts}
    assert {i for i in COMMODITIES if M.traded(i)} <= reachable and "probes" in reachable


def test_pilots_who_met_their_volunteer_get_her_back_on_foot():
    """Player report: after the crew update nobody came along on ground missions."""
    c = pilot()
    c.flags["quests"] = {"crew": {"step": 7}}
    c.flags["crew"] = {"xp": 0, "next": 3, "v": 2, "sidekicks": [], "active": None, "ship": [
        {"id": 1, "name": "Ada Holt", "look": [1, 2, 3], "role": "gunner", "rank": 2, "ship": None},
        {"id": 2, "name": "Bram Pike", "look": [1, 2, 3], "role": "pilot", "rank": 1, "ship": None}]}
    sk = CREW.active_sidekick(c)
    assert sk and sk["name"] == "Ada Holt" and sk["cls"] == CREW.COMPLEMENT["gunner"]
    assert [m["name"] for m in CREW.ship_crew(c)] == ["Bram Pike"] and CREW.pool(c) == CREW.RANK_COST
    assert len(CREW.fill([c], 3)) == 1
    other = pilot(uid=2)  # never met her: nothing changes
    other.flags["crew"] = {"xp": 0, "next": 2, "v": 2, "sidekicks": [], "active": None, "ship": [
        {"id": 1, "name": "Cass Rook", "look": [1, 2, 3], "role": "pilot", "rank": 1, "ship": None}]}
    assert not CREW.sidekicks(other) and len(CREW.ship_crew(other)) == 1


def test_every_class_can_be_a_sidekick():
    """License-only classes (warden, engineer, psion, shade) borrow a starting class's body."""
    from game.data import CLASSES
    for cls in CLASSES:
        c = pilot(15)
        assert CREW.recruit_sidekick(c, cls, rng=random.Random(1))[0]
        f = CREW.fill([c], 1)
        assert len(f) == 1 and f[0].stats["hp"] > 0, cls
