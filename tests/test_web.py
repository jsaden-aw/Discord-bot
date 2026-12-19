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
            assert any(x.get("station") for x in d["destinations"])
            dest = next(x for x in d["destinations"] if not x.get("station"))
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


def test_fights_can_be_started_and_followed_from_the_website(tmp_path, monkeypatch):
    """⚔️ The Fight page: engage a combat site (the same lobby as Discord), follow every turn live, give orders."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    import cogs.battle as BT
    from game import livefight as LF
    from game import universe as U
    from game.combat import Fighter
    from game.data import ENEMIES
    from web import play as P

    started = {}

    class Cog:
        busy, orders = set(), {}

        async def open_lobby(self, channel, user, interaction=None, site=None, **kw):
            started.update(channel=channel, user=user, site=site)
            return True, "<#1>"

    cog = Cog()
    chan = SimpleNamespace(id=55, create_thread=lambda **k: None)
    bot = SimpleNamespace(get_cog=lambda n: cog, play_channel={7: 55}, get_channel=lambda i: chan if i == 55 else None)

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        web.bot = bot
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()
            assert (await act(do="engage"))["ok"] is False  # docked: no combat site here
            c = db.get(7)
            U.fit_part(c, "civilian_laser") if "civilian_laser" in c.flags.get("parts", {}) else None
            c.docked, c.site = None, "site:patrol"
            db.save(c)
            monkeypatch.setattr(U, "armed", lambda c: True)
            r = await act(do="engage")
            assert r["ok"], r
            assert started["channel"] is chan and started["site"]["id"] == "site:patrol" and started["user"].id == 7
            # pirates holding you: facing them starts that fight and lets go of the pin
            c = db.get(7)
            c.ambush = U.ambush_site(c, "camp")
            U.hold_ambush(c)
            db.save(c)
            assert (await act(do="face"))["ok"] and started["site"]["ambush"] and not U.pinned(db.get(7))
            assert (await (await client.get("/api/fight")).json())["fight"] is None

            # the fight itself: the real replay code writes every turn for the page
            monkeypatch.setattr(BT, "ROUND_DELAY", 0)
            monkeypatch.setattr(BT, "TURN_THINK", 0)
            monkeypatch.setattr(BT, "TURN_RESULT", 0)

            class Live:
                def __init__(self, *a):
                    self.lines = []

                async def start(self):
                    pass

                async def show_round(self, *a):
                    pass
            monkeypatch.setattr(BT, "LiveLog", Live)
            real = BT.BattleCog.__new__(BT.BattleCog)
            real.rooms = {}

            async def no_frame(*a, **k):
                pass
            real._frame = no_frame
            msg = MagicMock()
            msg.id = 4242
            LF.open_feed(msg.id, [7], "Pirate patrol", ship=False)
            me = Fighter.from_character(db.get(7))
            me.user_id = 7
            foe = Fighter.from_enemy(next(e for e in ENEMIES if not e.get("ship")))
            await real.animate_fight(msg, None, [me], [foe], "Contact!")
            LF.finish(msg.id, {7: "🏆 You won."})
            d = (await (await client.get("/api/fight")).json())["fight"]
            assert d["title"] == "Pirate patrol" and d["done"] and d["note"] == "🏆 You won."
            assert d["rosters"][0]["fighters"][0]["me"] == 7 and len(d["frames"]) > 1
            assert d["frames"][1]["lines"] and len(d["frames"][1]["hp"]) == 2
            # 🖼️ each fighter comes with its picture, and the picture is served
            for f in d["rosters"][0]["fighters"]:
                sp = f["spr"]
                r = await client.get(f"/sprite.png?s={sp['shape']}&c={sp['c']}&z={sp['z']}&f=1")
                assert r.status == 200 and r.content_type == "image/png" and (await r.read())[:4] == b"\x89PNG"
            later = (await (await client.get(f"/api/fight?from={d['total']}")).json())["fight"]
            assert later["frames"] == []
            # orders only work while you're flying in a fight that takes them
            assert (await act(do="fight_heat"))["ok"] is False
            cog.orders[4242], cog.busy = {}, {7}
            assert (await act(do="fight_warp"))["ok"] and cog.orders[4242][7] == {"warp"}
        finally:
            await client.close()
    run(go())



def test_set_course_to_a_station_from_the_website(tmp_path):
    import time as T

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            d = await (await client.get("/api/station")).json()
            st = next(x for x in d["destinations"] if x.get("station") and x["jumps"] == 2)
            r = await (await client.post("/api/act", json={"do": "travel", "dest": st["id"]}, headers=HDR)).json()
            assert r["ok"], r
            c = db.get(7)
            assert c.transit["station"] == st["id"][3:] and c.transit.get("web")
            d = await (await client.get("/api/station")).json()
            assert d["transit"]["names"][-1] == st["name"]
            c.transit["legs"] = [T.time() - 1] * len(c.transit["legs"])
            db.save(c)
            d = await (await client.get("/api/station")).json()
            assert d["docked"] and d["station"] == st["name"]
        finally:
            await client.close()
    run(go())


def test_quests_and_job_boards_from_the_website(tmp_path, monkeypatch):
    """📖 The Quests page: start a story, take and drop jobs from every board, use the simulator, and start fights on
    foot (quest fights, guild jobs, merc contracts) through the same lobby as Discord."""
    from types import SimpleNamespace

    from game import quests as Q
    from game.data import STATIONS

    started = []

    class Cog:
        busy, orders = set(), {}

        async def open_lobby(self, channel, user, interaction=None, contract=None, site=None, **kw):
            started.append({"contract": contract, "site": site, "user": user.id})
            return True, "<#1>"

    chan = SimpleNamespace(id=55, create_thread=lambda **k: None)
    bot = SimpleNamespace(get_cog=lambda n: Cog(), play_channel={7: 55}, get_channel=lambda i: chan if i == 55 else None)

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        web.bot = bot
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()
            assert (await client.get("/quests")).status == 200
            d = await (await client.get("/api/quests")).json()
            arcs = {a["id"]: a for g in d["groups"] for a in g["arcs"]}
            assert len(arcs) == len(Q.ARCS)
            ind = arcs["prof_industry"]
            assert ind["can_start"] and not ind["started"]
            assert arcs["wren"]["fly"] is None or arcs["wren"]["fly"]["to"].startswith("st:")
            r = await act(do="quest_start", id="prof_industry")
            assert r["ok"], r
            d = await (await client.get("/api/quests")).json()
            ind = next(a for g in d["groups"] for a in g["arcs"] if a["id"] == "prof_industry")
            assert ind["started"] and ind["now"]["title"] and d["focus"] == "prof_industry"
            if ind["now"]["type"] == "talk":
                assert (await act(do="quest_turn", id="prof_industry"))["ok"]
            # 🎯 security missions: take one and drop it
            sec = d["security"]
            assert sec["office"] and sec["board"]
            mid = next(m["id"] for m in sec["board"] if m["level"] == 1)
            assert (await act(do="secm_take", id=mid))["ok"]
            d = await (await client.get("/api/quests")).json()
            assert [m["id"] for m in d["security"]["mine"]] == [mid]
            assert (await act(do="secm_drop", id=mid))["ok"]
            # 📋 corp jobs and 🧭 relic hunts
            if d["corp"]["board"]:
                jid = d["corp"]["board"][0]["id"]
                assert (await act(do="job_take", id=jid))["ok"]
                assert (await act(do="job_drop", id=jid))["ok"]
            hid = d["relics"]["board"][0]["id"]
            assert (await act(do="relic_take", id=hid))["ok"]
            assert (await (await client.get("/api/quests")).json())["relics"]["mine"][0]["id"] == hid
            assert (await act(do="relic_drop", id=hid))["ok"]
            assert (await act(do="relic_buy", id=d["relics"]["plans"][0]["id"]))["ok"] is False  # no marks yet
            # 🎮 the simulator
            assert (await act(do="sim_start", mode="sp"))["ok"]
            assert (await (await client.get("/api/quests")).json())["sim"]["mode"] == "sp"
            assert (await act(do="sim_stop"))["ok"]
            # ⚔️ fights on foot: guild job and merc contract start the Discord lobby
            g = d["guild"]
            assert g["merc"] and g["jobs"]
            job = next(j for j in g["jobs"] if not j["blocked"])
            assert (await act(do="guild", id=job["id"]))["ok"]
            assert started[-1]["contract"] == job["id"] and started[-1]["user"] == 7
            assert (await act(do="merc"))["ok"] and started[-1]["contract"] is None and started[-1]["site"] is None
            assert (await act(do="guild", id="nope"))["ok"] is False
            # a quest fight on foot, at its station
            arc = next(a for a, x in Q.ARCS.items() for st in x["steps"] if st["goal"]["type"] == "fight_foot")
            step = next(i for i, st in enumerate(Q.ARCS[arc]["steps"]) if st["goal"]["type"] == "fight_foot")
            c = db.get(7)
            Q.book(c)[arc] = {"step": step}
            sid = Q.ARCS[arc]["steps"][step]["goal"]["station"]
            assert (await act(do="quest_fight", id=arc))["ok"] is False or c.docked == sid
            c.location, c.docked = STATIONS[sid]["system"], sid
            db.save(c)
            r = await act(do="quest_fight", id=arc)
            assert r["ok"], r
            assert started[-1]["site"] and started[-1]["site"].get("foot")
            # undocked: no foot fights, and the boards say so
            c = db.get(7)
            c.docked = None
            db.save(c)
            assert (await act(do="merc"))["ok"] is False
            d = await (await client.get("/api/quests")).json()
            assert not d["docked"] and not d["guild"]["jobs"] and not d["security"]["board"]
        finally:
            await client.close()
    asyncio.run(go())


def test_quest_fly_there_targets_the_station():
    """🚀 Fly there goes to the quest's station (the autopilot docks you), or to the giver before you start."""
    from game import quests as Q
    from game import universe as U
    from game.character import Character
    from game.data import STATIONS
    c = Character.new(7, "T", "gunner")
    U.grant_rustwing(c)
    c.location, c.docked = STATIONS["halcyon_bastion"]["system"], "halcyon_bastion"
    c.gold = 10_000
    to, name = Q.fly_target(c, "prof_mining")  # not started: fly to the giver
    assert to == f"st:{Q.ARCS['prof_mining']['giver']['station']}" and name
    assert Q.fly_target(c, "prof_industry") is None  # its giver is right here
    ok, _ = U.fly_to_station(c, to[3:], 0, __import__("random").Random(1))
    assert ok


def test_industry_orders_and_exchange_from_the_website(tmp_path):
    """⚒️ Industry (buy plans, copy, build, collect), ⛏️ auto-mining and refining, 📝 market orders and 🏪 the
    Exchange, all through the website with the same rules as Discord."""
    import time as T

    from game import universe as U
    from game.data import STATIONS

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()

            async def get(page):
                r = await client.get(f"/api/{page}")
                assert r.status == 200, page
                return await r.json()
            assert (await client.get("/industry")).status == 200
            d = await get("industry")
            assert d["office"] and d["plans"] and not d["bps"]
            plan = next(p for g in d["plans"] for p in g["plans"] if p["id"] == "bp_fuel_blocks")
            assert (await act(do="bp_buy", id=plan["id"]))["ok"]
            d = await get("industry")
            bpo = d["bps"][0]
            assert bpo["kind"] == "bpo" and bpo["copy"]
            assert (await act(do="ind_copy", uid=bpo["uid"]))["ok"]
            d = await get("industry")
            assert d["jobs"] and d["jobs"][0]["kind"] == "copy" and d["jobs"][0]["start"]
            c = db.get(7)
            for j in c.jobs:
                j["done_at"] = T.time() - 1
            db.save(c)
            d = await get("industry")
            assert not d["jobs"] and "Copy done" in d["notes"]
            bpc = next(b for b in d["bps"] if b["kind"] == "bpc")
            assert (await act(do="ind_build", uid=bpc["uid"]))["ok"] is False  # no materials yet
            c = db.get(7)
            for m, n in U.job_mats(c, "bp_fuel_blocks").items():
                U.add_cargo(c, m, n)
            db.save(c)
            r = await act(do="ind_build", uid=bpc["uid"])
            assert r["ok"], r
            assert (await get("industry"))["slots"]["build"][0] == 1
            # 🔥 refining needs a refinery: Halcyon Bastion has none
            c = db.get(7)
            U.add_cargo(c, "veldspar" if "veldspar" in U.COMMODITIES else next(
                o for o, i in U.COMMODITIES.items() if "refine" in i), 20)
            db.save(c)
            d = await get("industry")
            assert d["ores"] and not d["refinery"]
            assert (await act(do="refine", item=d["ores"][0]["id"]))["ok"] is False
            # 📝 market orders
            t = await get("trading")
            assert t["quotes"] and len(t["quotes"][0]["buy"]) == 4
            item = t["quotes"][0]["id"]
            r = await act(do="order", side="buy", item=item, code=2, qty=10)
            assert r["ok"], r
            t = await get("trading")
            assert t["orders"][0]["here"] and t["orders"][0]["total"] == 10
            assert (await act(do="order_cancel", id=t["orders"][0]["id"]))["ok"]
            assert (await act(do="collect"))["ok"] is False  # nothing in the hangar
            # 🏪 the Exchange: list something stored here, see it, cancel it
            c = db.get(7)
            U.store_add(c, c.docked, "shield_booster", 2)
            db.save(c)
            x = await get("exchange")
            assert x["region"] and any(s["code"] == "s-shield_booster" for s in x["stock"])
            s = next(s for s in x["stock"] if s["code"] == "s-shield_booster")
            r = await act(do="ex_list", code=s["code"], qty=2, price=s["steps"][-1]["price"])
            assert r["ok"], r
            x = await get("exchange")
            assert x["mine"] and x["mine"][0]["qty"] == 2
            assert (await act(do="ex_buy", id=x["mine"][0]["id"], qty=1))["ok"] is False  # your own
            assert (await act(do="ex_cancel", id=x["mine"][0]["id"]))["ok"]
            # ⛏️ auto-mining: undock, warp to a belt, start and stop the lasers
            c = db.get(7)
            sid = next(s for s, v in STATIONS.items() if "refinery" in v["services"])
            c.location, c.docked, c.cargo = STATIONS[sid]["system"], None, {}
            db.save(c)
            d = await get("industry")
            belt = next((b for b in d["belts"] if b["licensed"]), None)
            if belt:
                c = db.get(7)
                c.site = belt["id"]
                db.save(c)
                d = await get("industry")
                assert d["can_mine"]
                r = await act(do="afk_go")
                assert r["ok"], r
                c = db.get(7)
                c.mining["start"] -= 3600
                db.save(c)
                assert (await get("industry"))["mining"]["units"] > 0
                r = await act(do="afk_stop")
                assert r["ok"], r
                assert not (await get("industry"))["mining"]
        finally:
            await client.close()
    asyncio.run(go())


def test_explore_page_plays_every_site_from_the_website(tmp_path):
    """🔭 Explore: scanning, the hacking and mining games, going aboard a derelict room by room, hailing a hauler and
    looting a wreck, with the same rules as Discord."""
    import time as T

    from game import universe as U
    from game.data import SYSTEMS

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()

            async def get():
                r = await client.get("/api/explore")
                assert r.status == 200
                return await r.json()

            def first(kind):
                c = db.get(7)
                for s in SYSTEMS:
                    c.location, c.docked = s, None
                    x = next((x for x in U.sites(c, T.time()) if x["kind"] == kind), None)
                    if x:
                        return s, x["id"]
                return None, None

            def put(system, site):
                c = db.get(7)
                c.location, c.docked, c.site, c.game, c.transit = system, None, site, None, None
                c.flags.pop("exp", None)
                db.save(c)

            assert (await client.get("/explore")).status == 200
            d = await get()
            assert d["at"] is None and not d["in_space"]
            assert (await act(do="scan"))["ok"] is False  # docked
            # 📡 scanning uses a probe
            put("halcyon", None)
            c = db.get(7)
            U.add_cargo(c, "probes", 3)
            db.save(c)
            d = await get()
            assert d["probes"] == 3 and d["sites"]
            r = await act(do="scan")
            assert r["ok"] and "📡" in r["message"], r
            # ⛏️ the hands-on mining game
            put("halcyon", "belt:veldite")
            r = await act(do="mine_go")
            if r["ok"]:
                d = await get()
                g = d["game"]
                assert g["type"] == "mine" and len(g["cells"]) == g["rows"] * g["cols"]
                assert (await act(do="mn", cell=0))["ok"]
                assert 0 in [i for i, x in enumerate((await get())["game"]["cells"]) if x["open"]] or not (await get())["game"]
                assert (await act(do="game_end"))["ok"]
                assert (await get())["game"] is None
            # 🔐 the hacking game
            sysid, site = first("relic")
            if sysid:
                put(sysid, site)
                d = await get()
                assert d["at"]["kind"] == "relic"
                r = await act(do="hack_go")
                assert r["ok"], r
                g = (await get())["game"]
                assert g["type"] == "hack"
                can = next(i for i, x in enumerate(g["cells"]) if x.get("can"))
                assert (await act(do="hk", cell=can))["ok"]
                if (await get())["game"]:
                    assert (await act(do="game_end"))["ok"]
            # 🛸 a derelict, room by room, then out
            sysid, site = first("derelict")
            put(sysid, site)
            assert (await get())["at"]["kind"] == "derelict"
            r = await act(do="exp_start")
            assert r["ok"], r
            e = (await get())["exp"]
            assert e and e["rooms"] >= 1 and (e["doors"] or e["survivor"])
            if e["survivor"]:
                assert (await act(do="exp_surv", how="leave"))["ok"]
            elif e["doors"]:
                await act(do="exp_go", door=0)
            c = db.get(7)
            c.ambush = None
            db.save(c)
            await act(do="exp_leave")
            c = db.get(7)
            assert not c.flags.get("exp") or c.flags["exp"].get("over")
            # 🚛 hail a hauler
            sysid, site = first("contact")
            put(sysid, site)
            d = await get()
            assert d["contact"] and d["contact"]["choices"]
            r = await act(do="pir_do", id=d["contact"]["id"], choice="ignore")
            assert r["ok"], r
            # 🧺 loot a wreck
            put("halcyon", None)
            c = db.get(7)
            db.add_wreck({"system": "halcyon", "name": "Test wreck", "items": {"tritan": 5}, "expires": T.time() + 600})
            d = await get()
            wid = next((x["id"] for x in d["sites"] if x["kind"] == "wreck"), None)
            if wid:
                put("halcyon", wid)
                r = await act(do="loot")
                assert r["ok"], r
                assert db.get(7).cargo.get("tritan", 0) == 5
        finally:
            await client.close()
    run(go())


def test_pilot_page_gear_outfitter_clone_party_and_characters(tmp_path):
    """🧑 Pilot: equip and sell gear, buy at the Outfitter, the cloning bay, a party between two players, and
    switching characters, all through the website with the same rules as Discord."""
    from game import party as PARTY
    from game.character import Character
    from game.data import STATIONS

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        PARTY.DB = db
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()

            async def get():
                r = await client.get("/api/pilot")
                assert r.status == 200
                return await r.json()

            assert (await client.get("/pilot")).status == 200
            d = await get()
            assert d["outfitter"] and d["clone"]["here"] and d["shop"] and d["characters"]["me"]["name"] == "Trader"
            # 🛒 buy, 🧰 equip, 📤 take off, 💰 sell
            r = await act(do="gear_buy", item="scrap_pistol")
            assert r["ok"], r
            assert (await act(do="gear_buy", item="scrap_pistol"))["ok"] is False  # already own it
            assert (await act(do="gear_equip", item="scrap_pistol"))["ok"]
            d = await get()
            assert next(s for s in d["slots"] if s["slot"] == "weapon")["item"]["id"] == "scrap_pistol"
            assert (await act(do="gear_unequip", item="scrap_pistol"))["ok"]
            gold = db.get(7).gold
            assert (await act(do="gear_sell", item="scrap_pistol"))["ok"]
            assert db.get(7).gold > gold and "scrap_pistol" not in db.get(7).gear
            assert (await act(do="gear_buy", item="med_gel"))["ok"]
            assert (await get())["supplies"][0]["n"] == 1
            assert (await act(do="gear_buy", item="nonsense"))["ok"] is False
            # 🧬 the cloning bay
            assert (await act(do="clone_move"))["ok"]
            assert db.get(7).clone["station"] == "halcyon_bastion"
            c = db.get(7)
            c.sp = 3000
            db.save(c)
            assert (await act(do="clone_insure", i=0))["ok"]
            assert db.get(7).insured == 2500
            # 👥 a party: invite a second pilot, they accept, then leave
            other = Character.new(8, "Wingmate", "medic")
            other.location, other.docked = STATIONS["halcyon_bastion"]["system"], "halcyon_bastion"
            db.save(other)
            d = await get()
            assert any(p["id"] == "8" for p in d["players"])
            r = await act(do="party_invite", id="8")
            assert r["ok"], r
            d = await get()
            assert d["party"]["lead"] and d["party"]["invited"] == ["Wingmate"]
            assert PARTY.invites_for(8) == [7]
            ok, _ = PARTY.accept(8, 7)
            assert ok
            d = await get()
            assert len(d["party"]["members"]) == 2
            assert (await act(do="party_kick", id="8"))["ok"]
            assert not (await get())["party"] or len((await get())["party"]["members"]) == 1
            # 👤 characters: bench this one, make another, switch back
            db.bench(7)
            db.save(Character.new(7, "Second", "gunner"))
            d = await get()
            assert d["characters"]["me"]["name"] == "Second" and d["characters"]["others"][0]["name"] == "Trader"
            r = await act(do="char_switch", id=d["characters"]["others"][0]["id"])
            assert r["ok"] and "Trader" in r["message"], r
            assert db.get(7).name == "Trader" and db.get(7).insured == 2500
        finally:
            PARTY.DB = None
            await client.close()
    run(go())


def test_structure_controls_from_the_website(tmp_path):
    """🏰 Anchor an Outpost at a wormhole moon, fuel it, store and take goods, rename it and pack it up again."""
    from game import universe as U

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()

            async def get():
                r = await client.get("/api/structure")
                assert r.status == 200
                return await r.json()

            assert (await get())["here"] is None and (await get())["anchor"] is None  # docked in known space
            c = db.get(7)
            c.location, c.docked, c.site = "wh-j01", None, "moon:0"
            c.cargo.update({"tower_kit": 1, "fuel_blocks": 20})  # set directly: a kit is bulky
            db.save(c)
            d = await get()
            assert d["anchor"] and not d["anchor"]["taken"]
            assert next(k for k in d["anchor"]["kits"] if k["kind"] == "outpost")["have"] == 1
            assert (await act(do="pos_anchor", kind="citadel"))["ok"] is False  # no citadel kit
            r = await act(do="pos_anchor", kind="outpost")
            assert r["ok"], r
            d = await get()
            h = d["here"]
            assert h and not h["online"] and h["fuel_aboard"] == 20
            assert (await act(do="pos_fuel"))["ok"]
            assert (await get())["here"]["online"]
            c = db.get(7)
            c.cargo["tritan"] = 10
            db.save(c)
            assert (await act(do="pos_store"))["ok"]
            h = (await get())["here"]
            assert any(x["id"] == "tritan" for x in h["hangar"])
            assert (await act(do="pos_take", item="tritan"))["ok"]
            assert db.get(7).cargo.get("tritan") == 10
            assert (await act(do="pos_rename", name="Night Watch"))["ok"]
            assert (await get())["here"]["name"] == "Night Watch"
            s = await (await client.get("/api/structures")).json()
            assert s["structures"][0]["name"] == "Night Watch"
            # 🛡️ a Sleeper raid: defend it from the page, turn by turn (with no defenses fitted it's a loss)
            from game import raids as R
            t = db.towers("wh-j01")[0]
            t["raid"] = {"state": "warned", "n": 1, "plan": R.raid_plan(t), "due": __import__("time").time() + 86400}
            db.save_tower(t)
            h = (await get())["here"]
            assert h["raid_ready"] and h["fight"] is None
            r = await act(do="raid_start")
            assert r["ok"], r
            f = (await get())["here"]["fight"]
            assert f and f["wave"] == 1 and {a["id"] for a in f["acts"]} == set(R.ACTIONS) and f["next"]
            for _ in range(300):
                r = await act(do="raid_act", move="harden")
                assert r["ok"]
                if r["message"]:
                    break
            assert "reinforced" in r["message"]
            h = (await get())["here"]
            assert h["fight"] is None and h["raid"] == "reinforced" and h["raid_ready"]
            assert (await act(do="raid_act", move="fire"))["ok"] is False  # that fight is over
            r = await act(do="pos_pack")  # not while the raid is still on (it's reinforced)
            assert r["ok"] is False and "raid" in r["message"]
            assert (await get())["here"]["name"] == "Night Watch"
            assert (await client.get("/structures")).status == 200
        finally:
            await client.close()
    run(go())


def test_duel_challenges_list_and_answer_from_the_website():
    """⚔️ Open challenges show on the Pilot page; the challenged player can decline, the challenger can call off."""
    import time as _t
    from types import SimpleNamespace as NS
    from cogs.duel import DuelCog
    from web import play as P

    class View:
        def __init__(self, a, b):
            self.challenger, self.target = NS(id=a, display_name="A"), NS(id=b, display_name="B")
            self.mode, self.expires, self.done, self.message, self.closed = "foot", _t.time() + 60, False, None, None

        async def _close(self, text):
            self.done, self.closed = True, text

    class DB:
        def get(self, uid):
            return NS(name={1: "Ace", 2: "Bex"}[uid])

    cog = DuelCog(None)
    bot = NS(get_cog=lambda name: cog)
    v = View(1, 2)
    cog.pending[2] = v
    assert P.duels(DB(), bot, 1) == [{"id": "2", "name": "Bex", "mine": True, "mode": "foot", "expires": v.expires}]
    assert P.duels(DB(), bot, 2)[0]["name"] == "Ace" and not P.duels(DB(), bot, 2)[0]["mine"]
    assert run(P.duel_answer(bot, 2, "1", False))["ok"] and "declined" in v.closed
    assert P.duels(DB(), bot, 2) == []
    w = View(1, 2)
    cog.pending[2] = w
    assert run(P.duel_answer(bot, 1, "2", False))["message"] == "Challenge called off."
    assert run(P.duel_answer(bot, 2, "1", True))["ok"] is False  # it's over



def test_new_character_and_combat_priority_from_the_website(tmp_path):
    """✨ Make a character on the website (it benches the current one) and 🎯 set the order abilities are used in."""
    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            async def act(**body):
                r = await client.post("/api/act", json=body, headers=HDR)
                return await r.json()

            assert (await client.get("/create")).status == 200
            info = await (await client.get("/api/create")).json()
            assert info["has"] and info["count"] == 1 and {k["id"] for k in info["classes"]} >= {"gunner", "medic"}
            assert "engineer" not in {k["id"] for k in info["classes"]}  # advanced classes come from the board
            assert (await act(do="char_create", cls="engineer", name="Nope"))["ok"] is False
            assert (await act(do="char_create", cls="medic", name="x"))["ok"] is False
            r = await act(do="char_create", cls="medic", name="  Doc   Hale ")
            assert r["ok"], r
            assert db.get(7).name == "Doc Hale" and db.get(7).class_info["name"] == "Medic"
            assert (await (await client.get("/api/create")).json())["count"] == 2
            p = await (await client.get("/api/pilot")).json()
            assert [o["name"] for o in p["characters"]["others"]] == ["Trader"]

            order = [a["id"] for a in p["prio"]["order"]]
            assert order and not p["prio"]["custom"]
            c = db.get(7)
            c.unlocked |= {n for n in list(__import__("game.character", fromlist=["TREE"]).TREE.nodes)
                           if __import__("game.character", fromlist=["TREE"]).TREE.node_abilities(n)
                           and __import__("game.character", fromlist=["TREE"]).TREE.nodes[n].get("region") == "medic"}
            db.save(c)
            order = [a["id"] for a in (await (await client.get("/api/pilot")).json())["prio"]["order"]]
            assert len(order) >= 2
            r = await act(do="prio_move", id=order[-1], where="top")
            assert r["ok"], r
            p = (await (await client.get("/api/pilot")).json())["prio"]
            assert p["custom"] and p["order"][0]["id"] == order[-1]
            assert (await act(do="prio_move", id="nope", where="up"))["ok"] is False
            assert (await act(do="prio_auto"))["ok"]
            assert not (await (await client.get("/api/pilot")).json())["prio"]["custom"]

            # 🚀 the new character has no ship yet: Juno's Last Run is on the Quests page
            from game import juno as JR
            q = await (await client.get("/api/quests")).json()
            j = q["juno"]
            assert j["chapter"] == "juno_1" and j["n"] == 1 and j["here"] and not j["pending"] and j["pages"]["i"]
            assert (await act(do="sell_goods", item="tritan", qty=1))["ok"] is False  # no ship: locked like Discord
            c = db.get(7)
            JR.clear(c, "juno_1")
            db.save(c)
            j = (await (await client.get("/api/quests")).json())["juno"]
            assert j["pending"] == "a" and j["read_n"] == 1 and j["chapter"] == "juno_2"
            assert (await act(do="juno_read", n=1))["ok"]
            j = (await (await client.get("/api/quests")).json())["juno"]
            assert not j["pending"] and j["replay"] == ["a"]
        finally:
            await client.close()
    run(go())


def test_fighter_pictures_alerts_and_service_worker(tmp_path):
    """🖼️ Fight page pictures, 🔔 the alert check (arrived, build ready, invite, duel, pirates) and the notification worker."""
    import time

    from game import party as PARTY
    from game import universe as U
    from game.data import HULLS

    async def go():
        web, db, client = await _pilot_client(tmp_path)
        try:
            # pictures: ships and people, unknown shapes fall back, bad input is refused
            for q in ("s=gunner&c=70,200,240&z=0&f=0", f"s={next(iter(HULLS.values())).get('faction') or 'runner'}&c=1,2,3&z=3&f=1",
                      "s=nope&c=9,9,9&z=0", "s=nope&c=9,9,9&z=2"):
                r = await client.get(f"/sprite.png?{q}")
                assert r.status == 200 and (await r.read())[:4] == b"\x89PNG", q
            for q in ("s=gunner&c=1,2&z=0", "s=gunner&c=a,b,c&z=0", "s=frigate&c=1,2,3&z=9", "s=gunner&c=1,2,3&z=x"):
                assert (await client.get(f"/sprite.png?{q}")).status == 400, q
            # the service worker is served from the top of the site
            r = await client.get("/sw.js")
            assert r.status == 200 and "notificationclick" in await r.text() and r.content_type == "application/javascript"
            # alerts: nothing going on
            a = await (await client.get("/api/alerts")).json()
            assert a["transit"] is None and a["jobs"] == [] and a["invites"] == [] and a["duels"] == 0 and not a["pinned"]
            assert a["where"] == "Halcyon Bastion"
            # a finished build, a party invite and a trip show up
            c = db.get(7)
            now = time.time()
            c.jobs.append({"kind": "build", "bp": "bp_fuel_blocks", "station": c.docked, "start": now - 60, "done_at": now - 1})
            db.save(c)
            other = Character.new(8, "Leader", "medic")
            db.save(other)
            assert PARTY.invite(8, 7, now)[0]
            a = await (await client.get("/api/alerts")).json()
            assert a["jobs"][0]["name"] and a["jobs"][0]["done"] <= a["now"] and a["invites"] == ["Leader"]
            c = db.get(7)
            c.jobs.clear()
            U.undock(c)
            c.gold = 100_000  # fuel for the trip
            ok, msg = U.travel(c, next(s for s in U.SYSTEMS if s != c.location and U.SYSTEMS[s].get("sec", 0) >= 0.5), now)
            assert ok and c.transit, msg
            db.save(c)
            assert (await (await client.get("/api/alerts")).json())["transit"]
            client.session.cookie_jar.clear()
            assert (await client.get("/api/alerts")).status == 401
        finally:
            await client.close()
            PARTY.reset()
    run(go())
