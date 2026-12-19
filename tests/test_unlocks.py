"""🧭 Newer pilots see a smaller game: advanced buttons appear as they level, and a Next hint points the way."""
from game import unlocks as UL
from game import universe as U
from game.character import Character
from game.db import Database

NOW = 1_800_000_000.0


def pilot(level):
    c = Character.new(1, "New", "gunner")
    c.level = level
    U.grant_rustwing(c)
    return c


def test_features_unlock_by_level_or_by_use():
    c = pilot(1)
    assert not UL.shown(c, "colonies") and not UL.shown(c, "exchange")
    assert UL.shown(c, "exchange", {"exchange"})  # used it before: never hidden
    c.flags["colonies"] = {"x": {}}
    assert UL.shown(c, "colonies")
    assert UL.hidden_note(c, ["exchange", "duel"]).startswith("🔒")
    c.level = UL.VETERAN
    assert all(UL.shown(c, f) for f in UL.FEATURES) and UL.hidden_note(c, list(UL.FEATURES)) is None


def test_next_step_walks_new_pilots_through_the_basics():
    c = pilot(2)
    assert "Pilot's Path" in UL.next_step(c, set())  # after Juno, the Path leads the way
    c.flags["quests"] = {"path": {"step": 12, "done": True}}
    c.sp = 0
    assert "Undock" in UL.next_step(c, set())
    tried = {"undock"}
    c.sp = 500
    assert "Skill board" in UL.next_step(c, tried)
    c.sp = 0
    assert "License board" in UL.next_step(c, tried)  # new pilots start with LP to spend
    c.ap = 0
    assert "Security mission" in UL.next_step(c, tried)
    c.level = 20
    assert UL.next_step(c, tried) is None


def test_presses_are_counted(tmp_path):
    db = Database(str(tmp_path / "u.db"))
    for _ in range(3):
        db.record_use(1, "undock", NOW)
    db.record_use(2, "undock", NOW)
    db.record_use(2, "web.undock", NOW - 30 * 86400)
    assert db.tried(2) == {"undock", "web.undock"}
    assert db.usage_report(7, NOW) == [("undock", 4, 2)]


def test_new_pilots_see_fewer_buttons():
    import cogs.menu as M
    from game.data import STATIONS
    c = pilot(1)
    st = STATIONS["port_calder"]
    few = M._station_groups(c, st, set(st["services"]), True, set())
    c.level = 30
    many = M._station_groups(c, st, set(st["services"]), True, set())
    assert sum(map(len, few.values())) < sum(map(len, many.values()))


def test_usage_report_reads_well(tmp_path):
    import cogs.menu as M
    db = Database(str(tmp_path / "r.db"))
    assert "No button presses" in M.usage_report(db, NOW)
    db.record_use(1, "undock", NOW)
    db.record_use(1, "web.market", NOW)
    text = M.usage_report(db, NOW)
    assert "undock" in text and "🌐 market" in text and "Not pressed" in text and len(text) < 2000


def test_the_pilots_path_teaches_and_unlocks_features():
    from game import quests as Q
    from game import security as SEC
    assert Q.problems() == []
    c = pilot(2)
    c.docked = "port_calder"
    assert not UL.shown(c, "corp_jobs")
    ok, _ = Q.start(c, "path")
    assert ok
    Q.turn_in(c, "path")  # step 1: talk
    assert Q.state(c, "path")["step"] == 1 and not Q.progress(c, "path")[0]
    Q.note(c, "secm")  # what security.complete() does
    assert Q.progress(c, "path")[0]
    msg = Q.auto(c)  # "try" goals finish by themselves
    assert msg and "New" in msg and UL.shown(c, "corp_jobs") and Q.state(c, "path")["step"] == 2
    # steps that not everyone can do can be skipped; the rest can't
    ok, _ = Q.skip(c, "path")
    assert not ok
    Q.state(c, "path")["step"] = 6  # Strength in Numbers
    gold = c.gold
    ok, _ = Q.skip(c, "path")
    assert ok and UL.shown(c, "duel") and c.gold == gold and Q.state(c, "path")["step"] == 7


def test_selling_skills_and_security_count_for_the_path():
    from game.data import COMMODITIES
    c = pilot(2)
    c.docked = "port_calder"
    item = next(i for i, v in COMMODITIES.items() if v["cat"] == "salvage")
    c.cargo[item] = 5
    U.sell_goods(c, item, 5, NOW)
    assert c.flags["tried"]["sell"] == 1
    from game.character import TREE
    c.sp = 100_000
    node = next(n for n in TREE.nodes if c.unlock(n)[0])
    assert node and c.flags["tried"]["skill"] == 1
