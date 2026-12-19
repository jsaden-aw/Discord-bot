"""🌍 Planetary colonies: claim a planet, and it makes goods into a station hangar on its own."""
import asyncio

from game import planets as PL
from game import universe as U
from game.character import Character
from game.data import COMMODITIES, STATIONS, SYSTEMS
from game.db import Database
from game.professions import prof

NOW = 1_800_000_000.0


def pilot(gold=1_000_000):
    c = Character.new(1, "Settler", "gunner")
    c.gold = gold
    U.grant_rustwing(c)
    return c


def system_of(danger):
    return next(s for s in SYSTEMS if PL.danger(s) == danger and PL.stations_in(s))


def park(c, system_id, i=0):
    c.location, c.docked, c.transit, c.site = system_id, None, None, f"world:{i}"


def test_every_system_has_planets_that_never_change():
    for s in SYSTEMS:
        ps = PL.planets(s)
        assert 2 <= len(ps) <= 3 and ps == PL.planets(s)
        assert all(p["type"] in PL.TYPES and PL.planet(p["id"]) == p for p in ps)
    for t in PL.TYPES.values():  # every material is a real good
        assert all(r in COMMODITIES for r in t["raw"]) and t["product"] in COMMODITIES


def test_planets_show_in_the_warp_list():
    c = pilot()
    s = system_of(1)
    c.location, c.docked, c.site = s, None, None
    worlds = [x for x in U.sites(c, NOW) if x["kind"] == "world"]
    assert len(worlds) == len(PL.planets(s))


def test_claim_rules_and_danger_scaled_costs():
    c = pilot()
    s = system_of(1)
    st = PL.stations_in(s)[0]["id"]
    c.location, c.docked, c.site = s, None, None
    assert not PL.claim(c, st, NOW)[0]  # not at a planet
    park(c, s)
    assert not PL.claim(c, "nowhere", NOW)[0]  # station must be in the system
    gold = c.gold
    ok, msg = PL.claim(c, st, NOW)
    assert ok and c.gold == gold - PL.CLAIM_COST
    assert not PL.claim(c, st, NOW)[0]  # already yours
    park(c, s, 1)
    assert not PL.claim(c, st, NOW)[0]  # one colony at Industry rank 1
    for d in (2, 3):
        assert PL.claim_cost(system_of(d)) == PL.CLAIM_COST * d


def test_colony_limit_grows_with_industry_rank():
    c = pilot()
    assert PL.max_colonies(c) == 1
    prof(c, "industry")["level"] = 9
    assert PL.max_colonies(c) == 4


def test_output_lands_in_the_hangar_and_scales_with_danger():
    for d in (1, 2, 3):
        c = pilot()
        s = system_of(d)
        park(c, s)
        st = PL.stations_in(s)[0]["id"]
        assert PL.claim(c, st, NOW)[0]
        pid = next(iter(PL.colonies(c)))
        PL.settle(c, NOW + 10 * 3600)
        raw = PL.TYPES[PL.colonies(c)[pid]["type"]]["raw"]
        assert c.stash[st][raw[0]] == c.stash[st][raw[1]] == PL.RATE * d * 10


def test_plant_turns_pairs_into_the_product_and_programs_end():
    c = pilot()
    s = system_of(1)
    park(c, s)
    st = PL.stations_in(s)[0]["id"]
    PL.claim(c, st, NOW)
    pid = next(iter(PL.colonies(c)))
    col = PL.colonies(c)[pid]
    assert PL.buy_plant(c, pid, NOW)[0] and PL.buy_extractor(c, pid, NOW)[0]
    assert len(col["ext"]) == 3
    t = PL.TYPES[col["type"]]
    r = PL.rates(col)
    assert r[t["product"]] == PL.RATE and r[t["raw"][0]] + r.get(t["raw"][1], 0) == PL.RATE
    # runs out after the program, says so once, and makes nothing while stopped
    note = PL.settle(c, NOW + (PL.PROGRAM_HOURS + 50) * 3600)
    assert note and "Restart" in note and PL.settle(c, NOW + (PL.PROGRAM_HOURS + 60) * 3600) is None
    made = c.stash[st][t["product"]]
    assert made == PL.RATE * PL.PROGRAM_HOURS
    assert PL.restart(c, pid, NOW + (PL.PROGRAM_HOURS + 60) * 3600)[0]
    PL.settle(c, NOW + (PL.PROGRAM_HOURS + 61) * 3600)
    assert c.stash[st][t["product"]] == made + PL.RATE


def test_extractors_stations_and_abandoning():
    c = pilot()
    s = next(x for x in SYSTEMS if len(PL.stations_in(x)) >= 2)
    park(c, s)
    a, b = [st["id"] for st in PL.stations_in(s)[:2]]
    PL.claim(c, a, NOW)
    pid = next(iter(PL.colonies(c)))
    assert PL.set_extractor(c, pid, 0, 1, NOW)[0] and PL.colonies(c)[pid]["ext"] == [1, 1]
    assert PL.set_station(c, pid, b, NOW + 3600)[0]  # the first hour goes to the old station
    assert sum(c.stash[a].values()) == PL.RATE * 2
    assert not PL.set_station(c, pid, "nowhere")[0]
    for _ in range(PL.MAX_EXTRACTORS - 2):
        assert PL.buy_extractor(c, pid, NOW)[0]
    assert not PL.buy_extractor(c, pid, NOW)[0]
    assert PL.abandon(c, pid, NOW)[0] and not PL.colonies(c)


def test_claims_never_touch_other_pilots():
    a, b = pilot(), pilot()
    b.user_id = 2
    s = system_of(1)
    st = PL.stations_in(s)[0]["id"]
    for c in (a, b):
        park(c, s)
        assert PL.claim(c, st, NOW)[0]
    PL.settle(a, NOW + 3600)
    PL.settle(b, NOW + 3600)
    assert a.stash[st] == b.stash[st]


def test_colony_screens_build_in_discord():
    from cogs.planets import claim_screen, colonies_screen, colony_screen
    c = pilot()
    s = system_of(2)
    park(c, s)
    assert claim_screen(c)["embed"]
    PL.claim(c, PL.stations_in(s)[0]["id"])
    pid = next(iter(PL.colonies(c)))
    for screen in (claim_screen(c), colonies_screen(c), colony_screen(c, pid), colony_screen(c, pid, confirm_drop=True)):
        assert screen["embed"]
        for item in screen["view"].children:
            assert len(getattr(item, "options", [])) <= 25


def test_colonies_from_the_website(tmp_path):
    from aiohttp.test_utils import TestClient, TestServer

    from web.server import WebServer
    HDR = {"X-Nebulizer": "1"}

    async def go():
        db = Database(str(tmp_path / "c.db"))
        c = pilot()
        c.user_id = 7
        s = system_of(1)
        c.location, c.docked, c.site = s, None, None
        db.save(c)
        web = WebServer(db)
        client = TestClient(TestServer(web.app()))
        await client.start_server()
        try:
            link = web.login_link(7, "colonies")
            assert "/colonies" in link or "next=" in link or "token=" in link
            await client.get(f"/login?token={link.split('token=')[1]}", allow_redirects=False)
            assert (await client.get("/colonies")).status == 200
            d = await (await client.get("/api/colonies")).json()
            assert d["here"] is None and len(d["planets"]) == len(PL.planets(s))
            c = db.get(7)
            c.site = d["planets"][0]["id"]
            db.save(c)
            d = await (await client.get("/api/colonies")).json()
            st = d["here"]["stations"][0]["id"]

            async def act(**body):
                return await (await client.post("/api/act", json=body, headers=HDR)).json()
            assert (await act(do="pl_claim", station=st))["ok"]
            d = await (await client.get("/api/colonies")).json()
            pid = d["colonies"][0]["id"]
            assert d["here"]["mine"] and d["colonies"][0]["running"]
            assert (await act(do="col_ext", colony=pid, index=0))["ok"]
            assert (await act(do="col_buyx", colony=pid))["ok"]
            assert (await act(do="col_plant", colony=pid))["ok"]
            assert (await act(do="col_station", colony=pid, station=st))["ok"]
            assert (await act(do="col_restart", colony=pid))["ok"]
            assert not (await act(do="col_ext", colony=pid, index=9))["ok"]
            d = await (await client.get("/api/colonies")).json()
            assert len(d["colonies"][0]["ext"]) == 3 and d["colonies"][0]["plant"]
            assert (await act(do="col_drop", colony=pid))["ok"]
            assert not (await (await client.get("/api/colonies")).json())["colonies"]
        finally:
            await client.close()
    asyncio.run(go())


def test_npcs_never_sell_colony_goods():
    from game import market as M
    colony = {i for i, x in COMMODITIES.items() if x.get("colony")}
    assert {t["product"] for t in PL.TYPES.values()} | {r for t in PL.TYPES.values() for r in t["raw"]} == colony
    c = pilot()
    c.location, c.docked, c.site = STATIONS["halcyon_bastion"]["system"], "halcyon_bastion", None
    for item in colony:
        assert not U.can_buy(item) and not M.npc_sells(item) and M.traded(item)
        assert not U.buy_goods(c, item, 1, NOW)[0]
        assert not U.place_order(c, "buy", item, 0, 10, NOW)[0]
    c.stash["halcyon_bastion"] = {"alloy_plating": 5}
    assert U.sell_goods(c, "alloy_plating", 5, NOW)[0]  # NPCs still buy them
    assert U.can_buy("medical_supplies")  # the old trade goods are untouched
