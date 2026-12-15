import random

from game import crew as CREW
from game import universe as U
from game.character import Character


def pilot(level=10, uid=1):
    c = Character.new(uid, f"P{uid}", "gunner")
    c.level, c.gold = level, 100_000
    c.flags["crew_charter"] = True  # as if they'd finished Hands on Deck
    return c


def test_hire_costs_and_caps():
    c = pilot()
    c.gold = 10 ** 6
    for i in range(CREW.MAX_CREW):
        ok, _ = CREW.hire(c, random.Random(i))
        assert ok
    assert len(CREW.members(c)) == CREW.MAX_CREW
    assert c.gold == 10 ** 6 - sum(CREW.HIRE_COST)
    assert len(CREW.duty(c)) == CREW.ON_DUTY  # the rest wait on the bench
    assert not CREW.hire(c)[0]
    assert len({m["name"] for m in CREW.members(c)}) == CREW.MAX_CREW


def test_crew_xp_is_extra_and_only_with_crew():
    c = pilot()
    c.gain_sp(1000)
    assert CREW.pool(c) == 0 and c.sp == 1000
    CREW.hire(c)
    c.gain_sp(1000)
    c.gain_lp(500)
    assert c.sp == 2000 and c.ap >= 500
    assert CREW.pool(c) == round(1500 * CREW.XP_SHARE)


def test_training_levels_and_limits():
    c = pilot()
    CREW.hire(c)
    m = CREW.members(c)[0]
    CREW.data(c)["xp"] = 10_000
    for _ in range(5):
        assert CREW.train(c, m["id"], "vitality")[0]
    assert not CREW.train(c, m["id"], "vitality")[0]
    assert CREW.rank(m, "vitality") == 5 and m["spent"] == 1500
    assert CREW.level(m) == 4
    weak = CREW.foot_stats(c.stats(), {"spent": 0, "ranks": {}})
    strong = CREW.foot_stats(c.stats(), m)
    assert weak["hp"] < strong["hp"] < c.stats()["hp"]


def test_one_crew_per_post_and_post_boosts_ship():
    c = pilot(20)
    U.grant_rustwing(c)
    CREW.hire(c); CREW.hire(c)
    a, b = CREW.members(c)
    base = U.ship_fight(c)[0]["armor"]
    CREW.set_post(c, a["id"], "engineer")
    assert U.ship_fight(c)[0]["armor"] > base
    CREW.set_post(c, b["id"], "engineer")
    assert CREW.find(c, a["id"])["post"] is None
    CREW.set_post(c, a["id"], "quartermaster")
    assert U.perk(c, "cargo_bonus") > 0


def test_fill_prefers_highest_level_and_respects_slots():
    a, b = pilot(uid=1), pilot(uid=2)
    for c in (a, b):
        CREW.hire(c); CREW.hire(c)
    CREW.members(b)[1]["spent"] = 5000
    got = CREW.fill([a, b], 2)
    assert len(got) == 2 and got[0].name == CREW.members(b)[1]["name"]
    assert all(f.user_id is None and f.side == "players" for f in got)
    assert CREW.fill([a, b], 0) == []
    assert len(CREW.fill([a, b], 3)) == 3


def test_crew_screens_build():
    from cogs.crew import crew_screen, member_screen
    c = pilot()
    c.docked = "port_calder"
    assert crew_screen(c)["embed"]
    CREW.hire(c)
    m = CREW.members(c)[0]
    CREW.set_post(c, m["id"], "gunner")
    s = member_screen(c, m["id"])
    assert s["attachments"] and len(s["content"]) < 2000  # the Crew board picture plus its text
    for item in s["view"].children:
        assert len(getattr(item, "options", [])) <= 25


def test_hiring_needs_the_story_and_the_story_gives_crew():
    from game import quests as Q
    c = Character.new(9, "New", "gunner")
    c.gold = 100_000
    assert not CREW.hire(c)[0] and "Hands on Deck" in CREW.hire(c)[1]
    arc = Q.ARCS["crew"]
    assert 10 <= len(arc["steps"]) <= 15
    assert any(s.get("reward", {}).get("crew") for s in arc["steps"])
    note = Q.pay(c, {"crew": 1}, "crew")
    assert len(CREW.members(c)) == 1 and "signs on" in note and c.gold == 100_000
    Q.pay(c, arc["reward"], "crew")
    assert CREW.can_hire(c)
    before = c.gold
    assert CREW.hire(c)[0] and c.gold == before - CREW.HIRE_COST[1]
