"""Tests for the skill grid web app (login links, sessions and unlocking)."""
import asyncio

from aiohttp.test_utils import TestClient, TestServer

from game.character import Character
from game.db import Database
from game.skilltree import TREE
from web.server import WebServer

HDR = {"X-Nebulizer": "1"}
N = TREE.available({"ks_gunner"})[0]  # a node next to the gunner license


def run(coro):
    return asyncio.run(coro)


async def _client(tmp_path):
    db = Database(str(tmp_path / "w.db"))
    c = Character.new(5, "Webby", "gunner")
    c.sp = 1000  # SP buys license board nodes
    db.save(c)
    web = WebServer(db)
    client = TestClient(TestServer(web.app()))
    await client.start_server()
    return web, db, client


def _token(link: str) -> str:
    return link.split("token=")[1]


def test_login_link_works_once_and_unlocks(tmp_path):
    async def go():
        web, db, client = await _client(tmp_path)
        try:
            token = _token(web.login_link(5))
            r = await client.get(f"/login?token={token}", allow_redirects=False)
            assert r.status == 302 and r.headers["Location"] == "/"
            r = await client.get("/api/state")
            assert r.status == 200 and (await r.json())["me"]["name"] == "Webby"
            r = await client.post("/api/unlock", json={"node": N}, headers=HDR)
            body = await r.json()
            assert body["ok"] and N in body["me"]["unlocked"]
            assert N in db.get(5).unlocked
            # the same link can't be used again
            client.session.cookie_jar.clear()
            r = await client.get(f"/login?token={token}", allow_redirects=False)
            assert "expired" in r.headers["Location"]
        finally:
            await client.close()
    run(go())


def test_api_needs_session_and_header(tmp_path):
    async def go():
        web, db, client = await _client(tmp_path)
        try:
            assert (await client.get("/api/state")).status == 401
            await client.get(f"/login?token={_token(web.login_link(5))}", allow_redirects=False)
            r = await client.post("/api/unlock", json={"node": N})  # no custom header
            assert r.status == 400
            r = await client.post("/api/unlock", json={"node": "cy_core"}, headers=HDR)  # not connected
            assert not (await r.json())["ok"]
        finally:
            await client.close()
    run(go())


# ---------------------------------------------------------------- playing from the browser
async def _pilot_client(tmp_path):
    from game import universe as U
    from game.data import STATIONS
    db = Database(str(tmp_path / "p.db"))
    c = Character.new(7, "Trader", "gunner")
    c.gold = 200_000
    U.grant_rustwing(c)
    c.location, c.docked, c.site = STATIONS["halcyon_bastion"]["system"], "halcyon_bastion", None
    db.save(c)
    web = WebServer(db)
    client = TestClient(TestServer(web.app()))
    await client.start_server()
    await client.get(f"/login?token={_token(web.login_link(7, 'station'))}", allow_redirects=False)
    return web, db, client


def test_station_market_and_fitting_pages(tmp_path):
    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            for page in ("station", "market", "fitting"):
                assert (await client.get(f"/{page}")).status == 200
                r = await client.get(f"/api/{page}")
                assert r.status == 200, page
                d = await r.json()
                assert d["name"] == "Trader" and d["docked"] and d["station"] == "Halcyon Bastion"
            m = await (await client.get("/api/market")).json()
            assert m["goods"] and m["parts"] and m["hulls"] and m["has"]["market"]
            f = await (await client.get("/api/fitting")).json()
            assert f["fit"]["slots"]["high"]["max"] >= 1 and f["fit"]["stats"]["hull"] > 0
        finally:
            await client.close()
    run(go())


def test_actions_trade_and_refit_like_discord(tmp_path):
    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()
            m = await (await client.get("/api/market")).json()
            good = next(g for g in m["goods"] if g["buy"] is not None and g["vol"] <= 1)
            r = await act(do="buy_goods", item=good["id"], qty=5)
            assert r["ok"] and db.get(7).cargo.get(good["id"]) == 5
            r = await act(do="sell_goods", item=good["id"], qty="all")
            assert r["ok"] and not db.get(7).cargo.get(good["id"])
            part = next(p["id"] for p in m["parts"] if p["licensed"] and p["slot"] == "charge")  # needs no free slot
            assert (await act(do="buy_part", part=part))["ok"]
            r = await act(do="fit", part=part)
            assert r["ok"] and part in db.get(7).ships[db.get(7).active_ship]["charges"]
            assert (await act(do="unfit", part=part))["ok"]
            assert (await act(do="style", style="defensive"))["ok"]
            assert (await act(do="buy_goods", item="not_a_thing", qty=1))["ok"] is False
            assert (await act(do="delete_everything"))["ok"] is False
            # forged cross-site posts are refused without the custom header
            r = await client.post("/api/act", json={"do": "repair"})
            assert r.status == 400
        finally:
            await client.close()
    run(go())


def test_logins_last_a_week_and_survive_a_restart(tmp_path):
    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            web._sessions.clear()  # what a bot restart forgets
            r = await client.get("/api/station")
            assert r.status == 200  # still logged in from the saved session
            jar = [m for m in client.session.cookie_jar]
            assert jar and int(jar[0]["max-age"]) >= 6 * 24 * 3600
            # the database only holds a hash of the cookie, never the cookie itself
            sid = jar[0].value
            rows = db.conn.execute("SELECT sid FROM web_sessions").fetchall()
            assert rows and all(row[0] != sid for row in rows)
        finally:
            await client.close()
    run(go())


def test_crew_page_sidekicks_and_ship_crew(tmp_path):
    async def go():
        from game import crew as CREW
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                return await (await client.post("/api/act", json=body, headers=HDR)).json()
            assert (await client.get("/crew")).status == 200
            d = await (await client.get("/api/crew")).json()
            assert d["sidekicks"] == [] and d["crew"] == [] and d["ships"]
            c = db.get(7)
            CREW.recruit_sidekick(c, "medic")
            CREW.recruit_crew(c, "pilot")
            CREW.data(c)["xp"] = 5000
            db.save(c)
            d = await (await client.get("/api/crew")).json()
            s = d["sidekicks"][0]
            assert s["active"] and d["boards"]["medic"]["nodes"]
            node, cost = next(iter(s["open"].items()))
            assert (await act(do="crew_learn", id=s["id"], node=node))["ok"]
            m = d["crew"][0]
            assert (await act(do="crew_train", id=m["id"]))["ok"]
            assert (await act(do="crew_assign", id=m["id"], ship=None))["ok"]
            d = await (await client.get("/api/crew")).json()
            assert node in d["sidekicks"][0]["nodes"] and d["crew"][0]["rank"] == 2 and d["crew"][0]["ship"] is None
            assert d["pool"] == 5000 - cost - CREW.RANK_COST
        finally:
            await client.close()
    run(go())


def test_crafting_lists_owned_blueprints_with_a_build_plan(tmp_path):
    async def go():
        from game import universe as U
        web, db, client = await _pilot_client(tmp_path)
        try:
            c = db.get(7)
            U.grant_blueprint(c, ("bp_fuel_blocks", "bpc", 3), shout=False)
            db.save(c)
            d = await (await client.get("/api/crafting")).json()
            assert "bp_fuel_blocks" in d["owned"]
            assert d["outputs"]["bp_fuel_blocks"]["name"] == "Fuel Blocks" and d["outputs"]["bp_mule"]["worth"] > 0
            d = await (await client.get("/api/myblueprints")).json()
            bp = next(b for b in d["mine"] if b["bp"] == "bp_fuel_blocks")
            assert bp["runs"] == 3 and bp["mats"] and bp["base_fee"] > 0 and bp["output"]["qty"] == 2
            assert bp["stations"] and all(s["total"] >= s["fee"] for s in bp["stations"])
            assert any(s["here"] for s in bp["stations"])
        finally:
            await client.close()
    run(go())


def test_flying_from_the_website(tmp_path):
    """Undock, warp, dock and set an autopilot course from the Station page, with the same rules as Discord."""
    import time as T

    from game import universe as U

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()
            d = await (await client.get("/api/station")).json()
            assert d["docked"] and d["destinations"]
            assert (await act(do="undock"))["ok"]
            d = await (await client.get("/api/station")).json()
            assert not d["docked"] and d["sites"] and d["can_dock"]
            gate = next(s for s in d["sites"] if s["kind"] == "gate")
            assert (await act(do="warp", site=gate["id"]))["ok"]
            c = db.get(7)
            assert c.transit and c.transit["kind"] == "warp"
            c.transit["legs"] = [T.time() - 1]  # skip the wait
            db.save(c)
            d = await (await client.get("/api/station")).json()
            assert d["at"]["id"] == gate["id"] and d["can_jump"]
            assert (await act(do="warp", site="station:nowhere"))["ok"] is False
            dest = d["destinations"][0]
            r = await act(do="travel", dest=dest["id"])
            assert r["ok"], r
            c = db.get(7)
            assert c.transit and c.transit.get("web")
            d = await (await client.get("/api/station")).json()
            assert d["transit"] and d["transit"]["names"][-1] == dest["name"]
            # a gate camp on a website trip is kept for Discord and pins you
            c.transit["legs"] = [T.time() - 1] * len(c.transit["legs"])
            c.transit["camp"] = True
            db.save(c)
            d = await (await client.get("/api/station")).json()
            assert d["pinned"] and "Play" in d["pinned"]
            c = db.get(7)
            assert c.flags.get("ambush") and U.pinned(c)
            r = await act(do="warp", site=d["sites"][0]["id"])
            assert r["ok"] is False and "tackled" in r["message"]
        finally:
            await client.close()
    run(go())
