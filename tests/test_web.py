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


def test_crew_page_hire_train_and_post(tmp_path):
    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                return await (await client.post("/api/act", json=body, headers=HDR)).json()
            assert (await client.get("/crew")).status == 200
            d = await (await client.get("/api/crew")).json()
            assert d["members"] == [] and not d["can_hire"] and d["board"]["nodes"]
            assert not (await act(do="crew_hire"))["ok"]  # needs the Hands on Deck charter
            c = db.get(7)
            c.flags["crew_charter"] = True
            c.flags.setdefault("crew", {})["xp"] = 1000
            db.save(c)
            assert (await act(do="crew_hire"))["ok"]
            d = await (await client.get("/api/crew")).json()
            m = d["members"][0]
            node, cost = next(iter(m["open"].items()))
            assert (await act(do="crew_train", id=m["id"], node=node))["ok"]
            assert (await act(do="crew_post", id=m["id"], post="gunner"))["ok"]
            d = await (await client.get("/api/crew")).json()
            m = d["members"][0]
            assert m["ranks"][node] == 1 and m["post"] == "gunner" and d["pool"] == 1000 - cost
            assert (await act(do="crew_post", id=m["id"], post=None))["ok"]
            assert (await (await client.get("/api/crew")).json())["members"][0]["post"] is None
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
            bp = next(b for b in d["mine"] if b["bp"] == "bp_fuel_blocks")
            assert bp["runs"] == 3 and bp["mats"] and bp["at_id"] == "halcyon_bastion"
            assert bp["stations"] and all(s["total"] >= s["fee"] for s in bp["stations"])
            assert any(s["bp_here"] for s in bp["stations"])
            r = await (await client.post("/api/act", json={"do": "carry_bp", "uid": bp["uid"]}, headers=HDR)).json()
            assert r["ok"]
            bp = next(b for b in (await (await client.get("/api/crafting")).json())["mine"] if b["bp"] == "bp_fuel_blocks")
            assert bp["aboard"]
        finally:
            await client.close()
    run(go())
