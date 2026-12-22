"""🤖 The AFK side: ship sorties, the daily check-in and selling goods stored at other stations."""
from game import daily as D
from game import sorties as SO
from game import universe as U
from game.character import Character
from game.data import STATIONS, SYSTEMS

NOW = 1_800_000_000.0


def pilot():
    c = Character.new(1, "Afk", "gunner")
    U.grant_rustwing(c)
    c.docked = "port_calder"
    c.level = 10
    return c


def test_a_patrol_pays_after_its_time_and_locks_the_ship_meanwhile():
    c = pilot()
    rates, _ = SO.plan(c, "patrol")
    ok, _ = SO.send(c, "patrol", 2, NOW)
    assert ok and not U.undock(c)[0] and not SO.send(c, "salvage", 1, NOW)[0]
    assert not SO.collect(c, NOW + 3600)[0]  # still out
    gold, lp = c.gold, c.ap
    ok, msg = SO.collect(c, NOW + 2 * 3600 + 1)
    assert ok and c.gold == gold + rates["cr"] * 2 and c.ap > lp and not SO.current(c)
    assert U.undock(c)[0]


def test_recalling_early_pays_whole_hours_only():
    c = pilot()
    SO.send(c, "salvage", 4, NOW)
    r = SO.current(c)["rates"]
    assert SO.collect(c, NOW + 90 * 60, recall=True)[0]
    assert c.stash["port_calder"][r["item"]] == r["n"] and not SO.current(c)


def test_dangerous_space_can_send_the_ship_home_hurt_but_never_lost():
    c = pilot()
    null = next(s for s, v in STATIONS.items() if U.sec_band(SYSTEMS[v["system"]]) == "null")
    c.docked, c.location = null, STATIONS[null]["system"]
    hurt = 0
    for seed in range(200):
        c.flags.pop("sortie", None)
        U.active_ship(c).pop("dmg", None)
        assert SO.send(c, "salvage", 8, NOW)[0]
        c.flags["sortie"]["seed"] = seed
        ok, msg = SO.collect(c, NOW + 9 * 3600)
        assert ok and U.active_ship(c)
        hurt += bool(U.active_ship(c).get("dmg"))
    assert 0 < hurt < 200


def test_survey_needs_probes_and_mining_needs_a_laser():
    c = pilot()
    U.active_ship(c)["upgrades"] = []
    assert SO.plan(c, "mine")[0] is None
    assert SO.plan(c, "survey")[0] is None
    c.cargo["probes"] = 1
    assert SO.plan(c, "survey")[0] and not SO.send(c, "survey", 2, NOW)[0]


def test_daily_bonus_once_a_day_with_a_streak():
    c = pilot()
    gold = c.gold
    D.checkin(c, NOW)
    first = c.gold - gold
    D.checkin(c, NOW + 60)
    assert c.gold - gold == first  # once a day
    D.checkin(c, NOW + 86400)
    assert c.gold - gold > 2 * first  # day two pays 10% more
    assert D.streak(c, NOW + 3 * 86400) == 1  # missed a day: back to 1


def test_selling_goods_stored_at_another_station():
    c = pilot()
    far = next(s for s, v in STATIONS.items() if s != "port_calder" and "market" in v["services"])
    c.stash[far] = {"veldite": 200}
    assert U.remote_goods(c) == [(far, "veldite", 200)]
    gold = c.gold
    ok, _ = U.sell_remote(c, far, "veldite", 10 ** 9, NOW)
    assert ok and c.gold > gold and far not in c.stash


def test_auto_screens_draw():
    import cogs.auto as A
    from web import play as P
    c = pilot()
    A.auto_screen(c)
    A.auto_screen(c, kind="patrol")
    SO.send(c, "patrol", 1, NOW)
    A.auto_screen(c)
    assert P.auto(None, c, None)["sortie"]["kind"] == "patrol"


def test_all_my_stuff_lists_every_station():
    from cogs.station import assets_screen
    from web import play as P
    c = pilot()
    far = next(s for s, v in STATIONS.items() if s != "port_calder" and "market" in v["services"])
    c.stash[far] = {"veldite": 200}
    c.store["port_calder"] = {"civilian_laser": 2}
    rows = U.assets(c)
    assert [r["station"] for r in rows] == ["port_calder", far]  # where you're docked comes first
    assert rows[1]["goods"] == {"veldite": 200} and rows[0]["parts"] == {"civilian_laser": 2}
    assets_screen(c)
    assert P.assets(None, c, None)["rows"][1]["goods"][0]["n"] == 200


def test_bigger_warships_earn_more():
    from game.data import HULLS
    c = pilot()
    assert U.hull_pay(c) == 1.0
    small = SO.plan(c, "patrol")[0]["cr"]
    bs = next(k for k, h in HULLS.items() if h.get("shape") == "frigate" and h.get("size") == 3)
    assert U.hull_pay(c, U.new_ship(bs)) == 1.6
    hauler = next(k for k, h in HULLS.items() if h.get("shape") == "hauler")
    assert U.hull_pay(c, U.new_ship(hauler)) == 1.0
    U.active_ship(c)["hull"] = bs
    assert SO.plan(c, "patrol")[0]["cr"] > small



def test_patrol_lp_still_grows_with_hull_and_danger():
    from game.data import HULLS
    c = pilot()
    lp = SO.plan(c, "patrol")[0]["lp"]
    U.active_ship(c)["hull"] = next(k for k, h in HULLS.items() if h.get("shape") == "frigate" and h.get("size") == 3)
    assert SO.plan(c, "patrol")[0]["lp"] > lp


def test_haul_freight_sortie_pays_slowly_needs_an_empty_hold_and_caps_big_holds():
    c = pilot()
    c.cargo["veldite"] = 5
    assert SO.plan(c, "haul")[0] is None  # hold must be empty
    c.cargo.clear()
    rates, _ = SO.plan(c, "haul")
    assert rates and rates["cr"] == round(SO.HAUL_BASE + rates["hold"] * SO.HAUL_PER_M3)
    gold = c.gold
    assert SO.send(c, "haul", 4, NOW)[0]
    assert SO.collect(c, NOW + 4 * 3600 + 1)[0] and c.gold == gold + rates["cr"] * 4
    from game import freight as F
    best = max(j["pay"] for j in F.offers("port_calder", NOW) if j["size"] in ("parcel", "load"))
    assert rates["cr"] * 4 < best  # four hours AFK earn less than one good contract flown by hand
    import unittest.mock as m
    with m.patch.object(U, "cargo_free", lambda c: 40_000):
        assert SO.plan(c, "haul")[0]["hold"] == SO.HAUL_CAP
