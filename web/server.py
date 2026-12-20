"""A small web server that runs inside the bot and serves the browser pages.

Pages: the 🧠 Skill board (/), the 🚀 License board (/licenses), the 🛠️ Profession board (/professions),
the 🌌 Star map (/map), your 🪪 Pilot profile (/profile), the 📖 Ship catalog with every module and rig (/ships), 📈 Trade routes (/trade), the 🏭 Crafting tree
(/crafting), 🏰 My structures (/structures) and 🏆 Leaderboards (/leaders). The boards are all the same page (index.html) pointed
at a different tree.

Playable pages (web/play.py): 🏠 Station (/station), 📈 Market (/market) and 🔧 Fitting (/fitting). Their actions
go through POST /api/act and run the same game functions as the Discord buttons.

Login works with one-time links: the bot makes a link with a random token (valid a few minutes,
usable once). Opening it gives the browser a session cookie tied to that Discord user, good for SESSION_TTL. Sessions
are saved in the database (only a hash of the cookie), so they survive a bot restart.
"""
import hashlib
import logging
import secrets
import time
from functools import lru_cache
from pathlib import Path

from aiohttp import web

from game import juno as JR
from game import universe as U
from game.art import PCT_STATS, STAT_LABELS
from game.data import ABILITIES, CLASSES, COMMODITIES, FACTIONS, HULLS, ITEMS, PARTS, SYSTEMS
from game.describe import ability_text
from game.professions import (PROF_INFO, PROF_TREE, SHIP_TREE, next_rank_text, prof, prof_available, prof_price,
                              prof_rank_held, prof_ranks, rank_needed, ship_available, ship_price, ship_rank,
                              ship_ranks, unlock_prof, unlock_ship)
from game.skilltree import TREE

log = logging.getLogger(__name__)
STATIC = Path(__file__).resolve().parent / "static"
LINK_TTL = 10 * 60  # seconds a login link stays valid
SESSION_TTL = 7 * 24 * 60 * 60  # a week: bookmark the site and stay logged in
COOKIE = "nebulizer_session"
PAGES = {"skill": "/", "licenses": "/licenses", "professions": "/professions", "map": "/map",
         "profile": "/profile", "ships": "/ships", "modules": "/ships#modules", "trade": "/trade", "crafting": "/crafting",
         "structures": "/structures", "leaders": "/leaders", "station": "/station", "market": "/market",
         "fitting": "/fitting", "crew": "/crew", "fight": "/fight", "quests": "/quests", "industry": "/industry",
         "explore": "/explore", "pilot": "/pilot", "gear": "/pilot?tab=gear", "party": "/pilot?tab=party",
         "create": "/create", "prio": "/pilot?tab=prio", "colonies": "/colonies", "auto": "/auto", "assets": "/assets"}  # Discord button -> page
PAGES.update({f"prof:{pid}": "/professions" for pid in PROF_INFO})  # old per-profession links: the one board


SHORT = {"hp": "HP", "str": "ATK", "mag": "TEC", "def": "DEF", "spd": "SPD", "crit": "CRT", "critdmg": "CDM",
         "acc": "ACC", "eva": "EVA", "res": "RES"}
SERVICE_NAMES = {"merc": "⚔️ Merc contracts", "guild": "🏛️ Guild jobs", "clone": "🧬 Cloning bay",
                 "outfit": "🛒 Outfitter", "market": "📈 Market", "refinery": "⚗️ Refinery",
                 "shipyard": "🚀 Shipyard", "industry": "🏭 Industry", "corp": "📋 Corp office"}


def _short(tree, n: dict) -> str | None:
    """Text drawn inside a node: the stat it gives, or the region letter for a keystone."""
    if n["kind"] == "stat":
        return n.get("short") or SHORT[next(iter(n["stats"]))]
    if n["kind"] == "keystone":
        return n.get("glyph") or tree.regions[n["region"]]["name"][:1]
    return None


def _info(tree, nid: str) -> str:
    """What a skill board ability node actually does, for the node card: each ability in plain text."""
    return "\n\n".join(f"{ABILITIES[a]['name']}: " + ability_text(a).replace("**", "")
                       for a in tree.node_abilities(nid))


def tree_json(tree) -> dict:
    ship = tree is not TREE  # License and profession boards: each node says what it does in its desc
    return {
        "regions": {rid: {"name": r["name"], "color": r.get("color", [200, 200, 200]), "label_pos": r.get("label_pos"),
                          "arc": r.get("arc")}
                    for rid, r in tree.regions.items()},
        "nodes": {nid: {"name": n["name"], "kind": n["kind"], "region": n["region"], "pos": n["pos"],
                        "cost": tree.cost(nid), "desc": n.get("desc", "") if ship else tree.describe(nid),
                        "short": _short(tree, n),
                        "info": "" if ship else _info(tree, nid)}
                  for nid, n in tree.nodes.items()},
        "links": sorted({tuple(sorted((a, b))) for a, bs in tree.links.items() for b in bs}),
    }


def _name(item: str) -> str:
    return COMMODITIES.get(item, {}).get("name", item.replace("_", " ").title())


def _fmt_stats(stats: dict) -> dict:
    return {STAT_LABELS[k]: f"{v}{'%' if k in PCT_STATS else ''}" for k, v in stats.items() if k in STAT_LABELS}



@lru_cache(maxsize=256)
def _sprite_png(shape: str, color: str, size: int, flip: bool) -> bytes:
    """One fighter picture as a transparent PNG."""
    import io
    from game.art import SHAPES, sprite
    from game.ship_sprites import SHIP_SHAPES
    if shape not in (SHIP_SHAPES if size else SHAPES):  # like Discord's picture: an unknown shape draws the default
        shape = "frigate" if size else "drone"
    rgb = [max(0, min(255, int(v))) for v in color.split(",")]
    if len(rgb) != 3 or not 0 <= size <= 5:
        raise ValueError(color)
    img = sprite({"shape": shape, "color": rgb, "ship": bool(size), "size": size or 1}, 160, flip=flip)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()

class WebServer:
    def __init__(self, db, host: str = "127.0.0.1", port: int = 8080, public_url: str | None = None):
        self.db = db
        self.host = host
        self.port = port
        self.public_url = (public_url or f"http://127.0.0.1:{port}").rstrip("/")
        self._links: dict[str, tuple[int, float, str]] = {}  # token -> (user_id, expires, page)
        self._sessions: dict[str, tuple[int, float]] = {}  # session id -> (user_id, expires)
        self._runner: web.AppRunner | None = None
        self._trees = {"skill": tree_json(TREE), "licenses": tree_json(SHIP_TREE),
                       "professions": tree_json(PROF_TREE)}

    # ------------------------------------------------------------ links and sessions
    def login_link(self, user_id: int, page: str = "skill") -> str:
        now = time.time()
        self._links = {t: v for t, v in self._links.items() if v[1] > now}
        token = secrets.token_urlsafe(24)
        self._links[token] = (user_id, now + LINK_TTL, PAGES.get(page, "/"))
        return f"{self.public_url}/login?token={token}"

    @staticmethod
    def _hash(sid: str) -> str:
        return hashlib.sha256(sid.encode()).hexdigest()

    def _user(self, request: web.Request) -> int | None:
        sid = request.cookies.get(COOKIE)
        if not sid:
            return None
        now = time.time()
        entry = self._sessions.get(sid)
        if entry and entry[1] >= now:
            return entry[0]
        if hasattr(self.db, "web_session_user"):  # saved logins survive a restart
            uid = self.db.web_session_user(self._hash(sid), now)
            if uid is not None:
                self._sessions[sid] = (uid, now + 3600)  # cache it for an hour
                return uid
        return None

    def _char(self, request: web.Request):
        """(character, None) or (None, an error response)."""
        uid = self._user(request)
        if uid is None:
            return None, web.json_response({"error": "login"}, status=401)
        c = self.db.get(uid)
        if not c:
            return None, web.json_response({"error": "no_character"}, status=404)
        return c, None

    # ------------------------------------------------------------ handlers
    async def login(self, request: web.Request) -> web.Response:
        entry = self._links.pop(request.query.get("token", ""), None)
        if not entry or entry[1] < time.time():
            raise web.HTTPFound("/?expired=1")
        sid = secrets.token_urlsafe(32)
        now = time.time()
        self._sessions[sid] = (entry[0], now + SESSION_TTL)
        if hasattr(self.db, "web_session_add"):
            self.db.web_session_add(self._hash(sid), entry[0], now + SESSION_TTL, now)
        resp = web.HTTPFound(entry[2])
        resp.set_cookie(COOKIE, sid, max_age=SESSION_TTL, httponly=True, samesite="Lax",
                        secure=self.public_url.startswith("https://"))
        raise resp

    def _page(self, name: str):
        async def handler(request: web.Request) -> web.FileResponse:
            return web.FileResponse(STATIC / name, headers={"Cache-Control": "no-cache"})
        return handler

    # ---- the two boards
    def _board_state(self, c, board: str) -> dict:
        info = c.class_info
        if board == "professions":
            gaps = {nid: rank_needed(c, nid) for nid in PROF_TREE.nodes}
            me = {"points": c.pp, "unit": "PP", "unlocked": sorted(set(c.prof_nodes)), "available": prof_available(c),
                  "prices": {nid: prof_price(c, nid) for nid in PROF_TREE.nodes},
                  "ranks": {nid: [prof_rank_held(c, nid), prof_ranks(nid)] for nid in PROF_TREE.nodes
                            if prof_ranks(nid) > 1},
                  "locked": {nid: f"Needs {PROF_INFO[g[0]]['name']} rank {g[1]}" for nid, g in gaps.items() if g},
                  "stats": {f"{v['emoji']} {v['name']}": f"rank {prof(c, k)['level']}" for k, v in PROF_INFO.items()},
                  "capped": False, "max_licenses": 1,
                  "sub": "PP from corp jobs · rank from doing the work",
                  "rank_info": {k: next_rank_text(c, k) for k in PROF_INFO}}
        elif board == "licenses":
            owned = set(c.ship_nodes)
            ship = U.active_ship(c)
            me = {"points": c.ap, "unit": "LP", "unlocked": sorted(owned), "available": ship_available(c),
                  "prices": {nid: ship_price(c, nid) for nid in SHIP_TREE.nodes},
                  "ranks": {nid: [ship_rank(c, nid), ship_ranks(nid)] for nid in SHIP_TREE.nodes if ship_ranks(nid) > 1},
                  "stats": _fmt_stats(U.ship_combat(c)), "capped": False, "max_licenses": 1,
                  "sub": f"Flying the {HULLS[ship['hull']]['name']}" if ship else "No ship yet",
                  "flyable": [h["name"] for k, h in HULLS.items() if U.can_fly(c, k)[0] and h.get("price")]}
        else:
            me = {"points": c.sp, "unit": "SP", "unlocked": sorted(c.unlocked), "available": TREE.available(c.unlocked),
                  "stats": _fmt_stats(c.stats()),
                  "capped": TREE.keystone_count(c.unlocked) >= TREE.max_keystones, "max_licenses": TREE.max_keystones,
                  "sub": f"LV {c.level} · {c.title} · {info['role']}",
                  "prices": {nid: c.node_price(nid) for nid in TREE.nodes},
                  "price_notes": {nid: c.price_note(nid) for nid in TREE.keystones if c.price_note(nid)}}
        me.update(name=c.name, cls=c.cls, class_name=info["name"], color=info["sprite"]["color"], level=c.level,
                  gold=c.gold, board=board)
        return {"me": me, "tree": self._trees[board]}

    async def state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        return web.json_response(self._board_state(c, self._board_name(request.query.get("board", ""))))

    def _board_name(self, board: str) -> str:
        return board if board in self._trees else "skill"

    async def unlock(self, request: web.Request) -> web.Response:
        # The custom header can't be sent cross-site without CORS, which blocks forged requests.
        if request.headers.get("X-Nebulizer") != "1":
            return web.json_response({"error": "bad request"}, status=400)
        try:  # read the body first: loading the character after the last await means two quick clicks can't
            body = await request.json()  # both start from the same saved state (one unlock would be lost)
            node, board = str(body.get("node", "")), str(body.get("board", "skill"))
        except Exception:  # noqa: BLE001 - any bad body is just a bad request
            return web.json_response({"error": "bad request"}, status=400)
        c, err = self._char(request)
        if err:
            return err
        board = self._board_name(board)
        if board == "professions":
            ok, msg = unlock_prof(c, node)
        elif board == "licenses":
            ok, msg = unlock_ship(c, node)
        else:
            board = "skill"
            ok, msg = c.unlock(node)
        if ok:
            self.db.save(c)
        out = self._board_state(c, board)
        out.update(ok=ok, message=msg.replace("**", ""))
        return web.json_response(out)

    # ---- star map
    async def map_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        systems, now = {}, time.time()
        for sid, s in SYSTEMS.items():
            infl = self.db.influence(sid) if hasattr(self.db, "influence") else s.get("influence", {})
            total = sum(infl.values()) or 1
            systems[sid] = {
                "name": s["name"], "sec": s["sec"], "sec_label": U.sec_label(s["sec"]), "pos": s["pos"],
                "color": s.get("color", [180, 180, 200]), "blurb": s.get("blurb", ""), "gates": s["gates"],
                "belts": [f"{_name(x)} · {U.belt_left(sid, x, now) / U.belt_size(sid):.0%} left"
                          for x in s.get("belts", [])], "exports": [_name(x) for x in s.get("exports", [])],
                "imports": [_name(x) for x in s.get("imports", [])],
                "wormholes": s.get("wormholes", 0), "anomalies": s.get("anomalies", 0),
                "sites": len(s.get("sites", [])),
                "influence": {f: round(100 * p / total) for f, p in sorted(infl.items(), key=lambda kv: -kv[1])},
                "stations": [{"id": st["id"], "name": st["name"], "owner": st.get("owner"),
                              "services": [SERVICE_NAMES.get(x, x) for x in st["services"]],
                              "svc": list(st["services"])} for st in s["stations"]],
            }
        loc = c.location if c.location in SYSTEMS else (c.wh or {}).get("home")
        clone_sys = next((sid for sid, s in SYSTEMS.items() for st in s["stations"]
                          if st["id"] == c.clone.get("station")), None)
        ship = U.active_ship(c)
        return web.json_response({
            "systems": systems,
            "factions": {f: {"name": v["name"], "short": v.get("short", v["name"]), "emoji": v.get("emoji", ""),
                             "color": v.get("color", [200, 200, 200])} for f, v in FACTIONS.items()},
            "me": {"name": c.name, "color": c.class_info["sprite"]["color"], "location": loc,
                   "in_wormhole": U.in_wormhole(c), "docked": c.docked, "clone": clone_sys,
                   "ship": HULLS[ship["hull"]]["name"] if ship else None,
                   "standing": {f: round(U.standing(c, f), 2) for f in FACTIONS}},
        })

    # ---- pilot profile
    async def profile_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        info = c.class_info
        abilities = []
        for a in c.ability_order() if c.priority else c.abilities():
            ab = ABILITIES[a]
            abilities.append({"name": ab["name"], "cooldown": ab.get("cooldown", 0),
                              "text": ability_text(a).replace("**", "")})
        gear = [{"slot": slot, "name": ITEMS[i]["name"], "stats": _fmt_stats(ITEMS[i].get("stats", {})),
                 "desc": ITEMS[i].get("description", ""), "color": ITEMS[i].get("color", [180, 180, 200])}
                for slot, i in c.equipped.items() if i in ITEMS]
        ships = []
        for i, s in enumerate(c.ships):
            h = HULLS[s["hull"]]
            ships.append({"name": s.get("name") or h["name"], "hull": h["name"], "class": h["class"],
                          "color": h.get("color", [180, 180, 200]), "active": i == c.active_ship,
                          "faction": h.get("faction"), "combat": _fmt_stats({k: v for k, v in U.ship_combat(c, s).items()
                                                                            if k in ("shield", "armor", "hull", "str", "def")}),
                          "cargo": h["cargo"], "parts": [PARTS[p]["name"] for p in s.get("upgrades", []) + s.get("rigs", [])
                                                         if p in PARTS]})
        return web.json_response({
            "name": c.name, "title": c.title, "class_name": info["name"], "role": info["role"],
            "color": info["sprite"]["color"], "level": c.level, "sp": c.sp, "lp": c.ap, "gold": c.gold,
            "licenses": [CLASSES[k]["name"] for k in c.licenses],
            "board": {"skill": [len(c.unlocked), len(TREE.nodes)], "licenses": [len(set(c.ship_nodes)), len(SHIP_TREE.nodes)],
                      "professions": [len(set(c.prof_nodes)), len(PROF_TREE.nodes)]},
            "stats": _fmt_stats(c.stats()), "ship_stats": _fmt_stats(c.stats(True)) if U.active_ship(c) else None,
            "abilities": abilities, "auto_priority": not c.priority, "gear": gear,
            "supplies": [{"name": ITEMS[i]["name"], "qty": n} for i, n in c.supplies.items() if i in ITEMS],
            "ships": ships,
            "standing": [{"name": f["name"], "emoji": f.get("emoji", ""), "color": f.get("color", [200, 200, 200]),
                          "value": round(U.standing(c, fid), 2)} for fid, f in FACTIONS.items()],
            "clone": {"station": c.clone.get("station"), "insured": c.clone.get("insured", 0)},
            "juno": {"done": JR.done(c), "rustwing": bool(c.flags.get("rustwing"))},
        })

    async def ships_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        from game.shipcatalog import catalog
        return web.json_response(catalog(c))

    async def trade_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        from game.webdata import my_sales, trade_routes
        data = trade_routes(self.db)
        data["mine"] = my_sales(self.db, c)
        ship = U.active_ship(c)
        data["me"] = {"location": c.location if c.location in SYSTEMS else None,
                      "cargo": U.cargo_capacity(c) if ship else 0,
                      "credits": c.gold}
        return web.json_response(data)

    async def crafting_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        from game.webdata import crafting
        from web import play as P
        data = dict(crafting(), owned=sorted({b["bp"] for b in c.bps}), outputs=P.outputs())
        return web.json_response(data)

    async def my_blueprints(self, request: web.Request) -> web.Response:
        """Your blueprints with build plans (Crafting page, loaded after the tree so a slow or failed plan never
        blocks the page)."""
        c, err = self._char(request)
        if err:
            return err
        from web import play as P
        try:
            return web.json_response({"mine": P.blueprints(self.db, c)})
        except Exception:  # noqa: BLE001 - show the tree anyway, and log what went wrong
            log.exception("Blueprint planner failed for %s", c.user_id)
            return web.json_response({"mine": None, "error": "Couldn't work out your build plans right now."})

    async def pins_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        from game.webdata import map_pins
        return web.json_response(map_pins(c, self.db))

    async def structures_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        from game.webdata import my_structures
        return web.json_response({"structures": my_structures(c, self.db), "now": time.time()})

    async def leaders_state(self, request: web.Request) -> web.Response:
        c, err = self._char(request)
        if err:
            return err
        from game.webdata import leaderboards
        data = dict(leaderboards(self.db))
        data["me"] = c.name
        return web.json_response(data)

    # ---- playing: station, market, fitting (web/play.py)
    def _play_page(self, page: str):
        """GET handler for a playable page's data: web/play.<page>(db, c, notes)."""
        async def handler(request: web.Request) -> web.Response:
            uid = self._user(request)
            if uid is None:
                return web.json_response({"error": "login"}, status=401)
            from web import play as P
            c, notes = P.load(self.db, uid)
            if not c:
                return web.json_response({"error": "no_character"}, status=404)
            return web.json_response(getattr(P, page)(self.db, c, notes))
        return handler

    async def create_state(self, request: web.Request) -> web.Response:
        """✨ The new-character page works before you have a character."""
        uid = self._user(request)
        if uid is None:
            return web.json_response({"error": "login"}, status=401)
        from web import play as P
        return web.json_response(P.create_info(self.db, uid))

    async def fight_state(self, request: web.Request) -> web.Response:
        uid = self._user(request)
        if uid is None:
            return web.json_response({"error": "login"}, status=401)
        from web import play as P
        try:
            since = int(request.query.get("from", "0"))
        except ValueError:
            since = 0
        return web.json_response(P.fight_state(uid, since, getattr(self, "bot", None)))

    async def alerts(self, request: web.Request) -> web.Response:
        uid = self._user(request)
        if uid is None:
            return web.json_response({"error": "login"}, status=401)
        from web import play as P
        return web.json_response(P.alerts(self.db, uid, getattr(self, "bot", None)))

    async def _service_worker(self, request: web.Request) -> web.Response:
        """Served from the top of the site so it covers every page (only used for notifications; it caches nothing)."""
        return web.Response(text=(STATIC / "sw.js").read_text(encoding="utf-8"), content_type="application/javascript",
                            headers={"Cache-Control": "no-cache"})

    async def sprite(self, request: web.Request) -> web.Response:
        """🖼️ A fighter's picture for the website's Fight page: the same art Discord's fight image draws."""
        q = request.query
        try:
            png = _sprite_png(q.get("s", "drone"), q.get("c", "180,180,200"), int(q.get("z", "0")), q.get("f") == "1")
        except (ValueError, KeyError):
            return web.Response(status=400)
        return web.Response(body=png, content_type="image/png", headers={"Cache-Control": "public, max-age=604800"})

    async def act(self, request: web.Request) -> web.Response:
        if request.headers.get("X-Nebulizer") != "1":  # can't be sent cross-site without CORS
            return web.json_response({"error": "bad request"}, status=400)
        try:  # read the body before loading the character (see unlock)
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError
        except Exception:  # noqa: BLE001 - any bad body is just a bad request
            return web.json_response({"error": "bad request"}, status=400)
        uid = self._user(request)
        if uid is None:
            return web.json_response({"error": "login"}, status=401)
        from web import play as P
        bot = getattr(self, "bot", None)
        do = body.get("do")
        if isinstance(do, str) and do.replace("_", "").isalnum():
            try:
                self.db.record_use(uid, f"web.{do}", time.time())
            except Exception:  # noqa: BLE001 - counting must never break an action
                pass
        if do in ("engage", "face", "quest_fight", "guild", "merc", "juno"):
            out = await P.start_fight(self.db, bot, uid, do, str(body.get("id") or "")[:80])
        elif do in ("fight_heat", "fight_warp"):
            out = P.fight_order(bot, uid, do.split("_")[1])
        elif do == "duel_send":
            out = await P.duel_send(self.db, bot, uid, body.get("id"), str(body.get("mode") or "foot"))
        elif do in ("duel_accept", "duel_decline"):
            out = await P.duel_answer(bot, uid, body.get("id"), do == "duel_accept")
        elif do == "char_switch":
            out = P.switch_character(self.db, bot, uid, body.get("id"))
        elif do == "char_create":
            out = P.create_character(self.db, bot, uid, body.get("cls"), body.get("name"))
        else:
            out = P.act(self.db, uid, body, bot=bot)
            if do == "party_invite" and out.get("ok"):
                await P.ping_invite(self.db, bot, uid, body.get("id"))
        if hasattr(self.db, "touch"):
            self.db.touch(uid, time.time())
        return web.json_response(out)

    # ------------------------------------------------------------ lifecycle
    def app(self) -> web.Application:
        @web.middleware
        async def fresh_static(request: web.Request, handler):
            """Browsers check scripts and styles for changes on every visit, so an update shows up right away (an
            unchanged file is a quick 'not modified')."""
            resp = await handler(request)
            if request.path.startswith("/static/"):
                resp.headers["Cache-Control"] = "no-cache"
            return resp

        app = web.Application(middlewares=[fresh_static])
        app.add_routes([
            web.get("/", self._page("index.html")),
            web.get("/licenses", self._page("index.html")),
            web.get("/professions", self._page("index.html")),
            web.get("/map", self._page("map.html")),
            web.get("/profile", self._page("profile.html")),
            web.get("/ships", self._page("ships.html")),
            web.get("/api/ships", self.ships_state),
            web.get("/trade", self._page("trade.html")),
            web.get("/crafting", self._page("crafting.html")),
            web.get("/structures", self._page("structures.html")),
            web.get("/leaders", self._page("leaders.html")),
            web.get("/api/trade", self.trade_state),
            web.get("/api/crafting", self.crafting_state),
            web.get("/api/myblueprints", self.my_blueprints),
            web.get("/api/map_pins", self.pins_state),
            web.get("/api/structures", self.structures_state),
            web.get("/api/structure", self._play_page("structure")),
            web.get("/api/leaders", self.leaders_state),
            web.get("/login", self.login),
            web.get("/api/state", self.state),
            web.post("/api/unlock", self.unlock),
            web.get("/api/map", self.map_state),
            web.get("/api/fight", self.fight_state),
            web.get("/api/alerts", self.alerts),
            web.get("/sprite.png", self.sprite),
            web.get("/sw.js", self._service_worker),
            web.get("/api/profile", self.profile_state),
            web.get("/station", self._page("station.html")),
            web.get("/market", self._page("market.html")),
            web.get("/fitting", self._page("fitting.html")),
            web.get("/crew", self._page("crew.html")),
            web.get("/fight", self._page("fight.html")),
            web.get("/quests", self._page("quests.html")),
            web.get("/api/quests", self._play_page("quests")),
            web.get("/industry", self._page("industry.html")),
            web.get("/api/industry", self._play_page("industry")),
            web.get("/api/colonies", self._play_page("colonies")),
            web.get("/api/auto", self._play_page("auto")),
            web.get("/auto", self._page("auto.html")),
            web.get("/api/assets", self._play_page("assets")),
            web.get("/assets", self._page("assets.html")),
            web.get("/colonies", self._page("colonies.html")),
            web.get("/api/trading", self._play_page("trading")),
            web.get("/api/exchange", self._play_page("exchange")),
            web.get("/explore", self._page("explore.html")),
            web.get("/pilot", self._page("pilot.html")),
            web.get("/create", self._page("create.html")),
            web.get("/api/create", self.create_state),
            web.get("/api/pilot", self._play_page("pilot")),
            web.get("/api/explore", self._play_page("explore")),
            web.get("/api/crew", self._play_page("crew")),
            web.get("/api/station", self._play_page("station")),
            web.get("/api/market", self._play_page("market")),
            web.get("/api/fitting", self._play_page("fitting")),
            web.post("/api/act", self.act),
            web.static("/static", STATIC),
        ])
        return app

    async def start(self) -> None:
        self._runner = web.AppRunner(self.app(), access_log=None)
        await self._runner.setup()
        try:
            await web.TCPSite(self._runner, self.host, self.port).start()
        except OSError as e:
            await self._runner.cleanup()
            raise SystemExit(
                f"\nCan't start the web pages: port {self.port} is already in use.\n"
                "Most likely another copy of the bot is still running (check other terminals, or Task Manager\n"
                "for python.exe). Close it and try again. Two copies would also answer every button twice.\n"
                f"If something else uses port {self.port}, set WEB_PORT in .env to a different number, e.g. 8081.\n"
                f"(details: {e})"
            ) from None
        log.info("Web pages running at %s (listening on %s:%s)", self.public_url, self.host, self.port)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
