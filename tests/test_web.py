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
