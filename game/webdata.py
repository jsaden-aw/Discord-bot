"""Data for the browser pages: 📈 Trade routes, 🏭 Crafting tree, 🌌 live map pins, 🏰 My structures and
🏆 Leaderboards. Everything here only reads the game; the web server turns it into JSON."""
import time

from . import expeditions as X
from . import jspace as J
from . import market as M
from . import pos as P
from . import raids as R
from . import relichunt as RH
from . import universe as U
from .data import BLUEPRINTS, COMMODITIES, ENEMIES, HULLS, ITEMS, PARTS, STATIONS, SYSTEMS

CAT_NAMES = {"ore": "Ore", "mineral": "Minerals", "trade": "Trade goods", "salvage": "Salvage", "moon": "Moon materials",
             "equipment": "Equipment", "structure": "Structure parts", "gas": "Gas", "freight": "Freight",
             "planet": "Planet materials"}


def _gases() -> set[str]:
    return {g for j in J.JSYS.values() for g in j.get("gases", [])}


def _cat(item: str) -> str:
    return "gas" if item in _gases() else COMMODITIES[item]["cat"]


# ---------------------------------------------------------------- 📈 trade routes
def market_systems() -> list[str]:
    return sorted({st["system"] for st in STATIONS.values() if "market" in st.get("services", []) and st["system"] in SYSTEMS})


def my_sales(db, c, now: float | None = None) -> dict:
    """Your 🏪 Exchange listings and market orders, and how each is doing."""
    from . import exchange as X
    now = now or time.time()
    for region in {x["region"] for x in db.listings_of(c.user_id)}:
        X.settle_region(db, region, now)  # let NPC buyers catch up first
    listings = []
    for x in db.listings_of(c.user_id):
        val = X.value(x["kind"], x["item"], x["data"]) or 0
        sold = x.get("sold", 0)
        listings.append({"name": X.thing_name(x["kind"], x["item"], x["data"]), "kind": x["kind"],
                         "station": STATIONS[x["station"]]["name"] if x["station"] in STATIONS else x["station"],
                         "region": X.region_name(x["region"]), "left": x["qty"], "sold": sold,
                         "npc": x.get("npc", 0), "price": x["price"], "value": val,
                         "ratio": round(x["price"] / val, 2) if val else None,
                         "waiting": x.get("earned", 0), "eta": X.eta_text(x), "expires": x["expires"]})
    orders = []
    for o in c.orders:
        hours = M.eta_hours(o["side"], o["price"], o["system"], o["item"], o["qty"], now) if o["qty"] else 0
        orders.append({"side": o["side"], "name": COMMODITIES[o["item"]]["name"], "left": o["qty"],
                       "done": o["total"] - o["qty"], "total": o["total"], "price": o["price"],
                       "station": STATIONS[o["station"]]["name"] if o["station"] in STATIONS else o["station"],
                       "market": round((M.ask if o["side"] == "sell" else M.bid)(  # the price you'd be matching
                           o["system"], o["item"], now, db.book.get(o["system"], o["item"], now)), 1),
                       "eta_h": round(hours, 1) if hours != float("inf") else None,
                       "expires": o["placed"] + M.ORDER_MAX_DAYS * 86400})
    return {"listings": listings, "orders": orders, "tax": X.SALES_TAX}


def trade_routes(db, now: float | None = None) -> dict:
    """Every market's buy and sell price for every traded good, and the best runs between them."""
    now = now or time.time()
    book = db.book
    systems = market_systems()
    items = [k for k in COMMODITIES if M.traded(k)]
    prices = {}
    for sid in systems:
        row = {}
        for item in items:
            p = book.get(sid, item, now)
            row[item] = {"buy": round(M.ask(sid, item, now, p), 1) if M.npc_sells(item) else None,
                         "sell": round(M.bid(sid, item, now, p), 1), "trend": round(M.trend(sid, item, now), 3)}
        prices[sid] = row
    jumps = {}
    for a in systems:
        for b in systems:
            if a != b:
                path = U.route(a, b)
                jumps[f"{a}>{b}"] = len(path) if path else None
    routes = []
    for item in items:
        if not M.npc_sells(item):
            continue
        for a in systems:
            buy = prices[a][item]["buy"]
            for b in systems:
                if a == b or jumps.get(f"{a}>{b}") is None:
                    continue
                sell = prices[b][item]["sell"] * (1 - M.SALES_TAX)
                if sell > buy:
                    routes.append({"item": item, "from": a, "to": b, "buy": buy, "sell": round(sell, 1),
                                   "profit": round(sell - buy, 1), "per_m3": round((sell - buy) / COMMODITIES[item]["vol"], 1),
                                   "jumps": jumps[f"{a}>{b}"]})
    routes.sort(key=lambda r: -r["per_m3"])
    news = [{"system": e["system"], "item": e["item"], "text": e["headline"], "kind": e["kind"], "until": e["end"]}
            for e in M.events(now)]
    return {"systems": {s: {"name": SYSTEMS[s]["name"], "sec": SYSTEMS[s]["sec"], "sec_label": U.sec_label(SYSTEMS[s]["sec"])}
                        for s in systems},
            "items": {i: {"name": COMMODITIES[i]["name"], "cat": CAT_NAMES.get(COMMODITIES[i]["cat"], COMMODITIES[i]["cat"]),
                          "vol": COMMODITIES[i]["vol"], "base": COMMODITIES[i]["price"],
                          "color": COMMODITIES[i].get("color", [180, 180, 200])} for i in items},
            "prices": prices, "routes": routes[:150], "news": news, "tax": M.SALES_TAX, "depth": M.MARKET_DEPTH, "at": now}


# ---------------------------------------------------------------- 🏭 crafting tree
def sources() -> dict[str, list[str]]:
    """Where each raw material comes from."""
    out: dict[str, list[str]] = {}

    def add(item, text):
        if item in COMMODITIES and text not in out.setdefault(item, []):
            out[item].append(text)
    belts: dict[str, list[str]] = {}
    for sid, s in SYSTEMS.items():
        for ore in s.get("belts", []):
            belts.setdefault(ore, []).append(s["name"])
    for ore, where in belts.items():
        add(ore, "⛏️ Mined in belts: " + ", ".join(sorted(where)))
    for ore, c in COMMODITIES.items():
        for mineral in c.get("refine", {}):
            add(mineral, f"🔥 Refined from {c['name']}")
    for kind, key in (("moons", "🌕 Moon drill"), ("gases", "☁️ Gas siphon / harvesting")):
        by: dict[str, set[str]] = {}
        for j in J.JSYS.values():
            for m in j.get(kind, []):
                by.setdefault(m, set()).add(j["cls"])
        for m, cls in by.items():
            add(m, f"{key} in Class {', '.join(sorted(cls))} wormholes")
    for e in ENEMIES:
        for item, chance, *_ in e.get("loot", []):
            add(item, f"⚔️ Dropped by {e['name']}")
    for item in COMMODITIES:
        c = COMMODITIES[item]
        if M.npc_sells(item):
            add(item, "📈 Bought at markets")
        elif c.get("colony"):
            add(item, "🌍 Planet colonies (players only: no NPC sells it)")
    add("sleeper_relics", "🔐 Hacking Sleeper relic sites")
    add("data_cores", "🔐 Hacking data sites")
    add("sleeper_core", "👑 Sleeper Strongholds and the Sleeper Citadel Core")
    for k in out:  # keep each list short: the first few enemy drops are enough
        fights = [x for x in out[k] if x.startswith("⚔️")]
        if len(fights) > 3:
            out[k] = [x for x in out[k] if not x.startswith("⚔️")] + fights[:3] + [f"⚔️ …and {len(fights) - 3} more enemies"]
    return out


def _made(kind: str, pid: str) -> dict:
    table = {"part": PARTS, "hull": HULLS, "item": ITEMS, "goods": COMMODITIES}.get(kind, {})
    x = table.get(pid, {})
    return {"name": x.get("name", pid), "desc": x.get("desc") or x.get("description") or x.get("effect_text") or "",
            "color": x.get("color", [180, 180, 200])}


GROUP = {"part": "Ship parts", "hull": "Ships", "item": "Gear & supplies", "goods": "Goods & structures"}


def crafting() -> dict:
    """Every blueprint: what it makes, what it needs, and where each material comes from."""
    bps = []
    for bid, b in BLUEPRINTS.items():
        if not isinstance(b, dict) or "makes" not in b:
            continue
        kind, pid, qty = b["makes"]
        made = _made(kind, pid)
        group = GROUP.get(kind, "Other")
        if kind == "goods" and COMMODITIES.get(pid, {}).get("cat") == "structure":
            group = "Structures"
        elif kind == "part" and PARTS.get(pid, {}).get("type") == "rig":
            group = "Rigs"
        elif kind == "part" and PARTS.get(pid, {}).get("type") == "charge":
            group = "Charges"
        bps.append({"id": bid, "kind": kind, "makes": pid, "name": made["name"], "desc": made["desc"], "qty": qty,
                    "color": made["color"], "group": group,
                    "price": None if b.get("invented_from") or b.get("drop_only") else b.get("price"),
                    "minutes": b.get("minutes"), "fee": b.get("fee", 0), "mats": b.get("mats", {}),
                    "t2": bool(b.get("invented_from")), "t3": bool(b.get("drop_only")), "needs": b.get("needs")})
    mats = {}
    used = {m for b in bps for m in b["mats"]}
    src = sources()
    for m in used:
        c = COMMODITIES.get(m)
        if not c:
            continue
        mats[m] = {"name": c["name"], "cat": CAT_NAMES.get(_cat(m), _cat(m)), "price": c["price"], "vol": c["vol"],
                   "color": c.get("color", [180, 180, 200]), "sources": src.get(m, ["Unknown"]),
                   "refined_from": [o for o, oc in COMMODITIES.items() if m in oc.get("refine", {})]}
    return {"blueprints": sorted(bps, key=lambda b: (b["group"], b["price"] or 0)), "materials": mats}


# ---------------------------------------------------------------- 🌌 live map pins
def map_pins(c, db, now: float | None = None) -> dict:
    now = now or time.time()
    derelicts = [{"system": d["system"], "name": d["name"], "size": d["size"], "level": d["level"], "until": d["until"],
                  "done": X.done(c, d["id"])} for d in X.derelicts(now) if not d["station"]]
    calls = [{"system": p["system"], "name": p["settlement"], "planet": p["planet"], "threat": p["threat_name"],
              "level": p["level"], "stages": p["stages"], "until": p["until"], "done": X.done(c, p["id"])}
             for p in X.distress_calls(now)]
    hunts = [{"system": h["system"], "name": h["relic"], "fix": h.get("fix", 0), "has": bool(h.get("has")),
              "deliver": STATIONS[h["station"]]["system"], "station": STATIONS[h["station"]]["name"],
              "until": h["deadline"]} for h in RH.active(c)]
    from .security import active as sec_active
    missions = [{"system": m["system"], "name": m["name"], "level": m["level"]} for m in sec_active(c)]
    structures = [{"name": P.name(t), "wormhole": J.JSYS[t["system"]]["name"], "cls": J.JSYS[t["system"]]["cls"]}
                  for t in db.towers_of(c.user_id) if t["system"] in J.JSYS]
    return {"derelicts": derelicts, "distress": calls, "hunts": hunts, "missions": missions,
            "structures": structures}


# ---------------------------------------------------------------- 🏰 my structures
def my_structures(c, db, now: float | None = None) -> list[dict]:
    now = now or time.time()
    out = []
    for raw in db.towers_of(c.user_id):
        t = db.tower(raw["id"], now) or raw
        s = P.size(t)
        st = R.stats(t)
        j = J.JSYS.get(t["system"], {})
        gen = P.generated(t, now) if P.has(t, "generator") else None
        raid = t.get("raid", {})
        hangar = sorted(((COMMODITIES[k]["name"], n, COMMODITIES[k].get("color", [180, 180, 200]))
                         for k, n in t.get("hangar", {}).items() if n and k in COMMODITIES), key=lambda x: -x[1])
        out.append({
            "name": P.name(t), "kind": s["name"], "system": j.get("name", t["system"]), "cls": j.get("cls"),
            "moon": t.get("moon"), "material": COMMODITIES.get(P.material(t), {}).get("name"),
            "public": bool(t.get("public")), "online": P.online(t, now) and not P.under_siege(t),
            "fuel": round(P.fuel_left(t, now)), "fuel_rate": round(P.fuel_rate(t), 2),
            "fuel_until": P.fuel_until(t) if P.online(t, now) else None,
            "hangar_used": round(P.hangar_volume(t)), "hangar_max": P.hangar_m3(t),
            "hangar": [{"name": n, "qty": q, "color": col} for n, q, col in hangar[:14]],
            "addons": [P.ADDONS[a]["name"] for a in P.addons(t) if a in P.ADDONS],
            "addon_slots": s["slots"],
            "defenses": [R.DEFENSES[d]["name"] for d in R.defenses(t)], "defense_slots": s["defense"],
            "rigs": [R.RIGS[r]["name"] for r in R.rigs(t)], "rig_slots": s["rigs"],
            "full_defense": R.full_defense(t),
            "stats": {"damage": st["dmg"], "shields": st["shield"], "hull": st["hull"], "capacitor": st["cap"]},
            "gas": {"Ember Haze": t["hangar"].get(R.AMMO_GAS, 0), "Hollow Gas": t["hangar"].get(R.BOOST_GAS, 0)},
            "raid": {"state": raid.get("state", "calm"), "due": raid.get("due"), "until": raid.get("until"),
                     "next": raid.get("next")},
            "generator": ({"state": "open" if now >= gen["start"] else "charging", "to": J.label(gen["b"]),
                           "opens": gen["start"], "until": gen["end"]} if gen else None),
        })
    return out


# ---------------------------------------------------------------- 🏆 leaderboards
_BOARD: dict = {"at": 0.0, "data": None}
BOARD_TTL = 300


def leaderboards(db, now: float | None = None) -> dict:
    """Top pilots, worked out at most every few minutes."""
    now = now or time.time()
    if _BOARD["data"] and now - _BOARD["at"] < BOARD_TTL:
        return _BOARD["data"]
    rows = db.conn.execute("SELECT user_id FROM characters").fetchall()
    pilots = []
    towers: dict[int, int] = {}
    for t in db.all_towers():
        towers[t["owner"]] = towers.get(t["owner"], 0) + 1
    for (uid,) in rows:
        c = db.get(uid)
        if not c:
            continue
        fleet = sum(HULLS[s["hull"]].get("base_price", HULLS[s["hull"]].get("price") or 0) or 0 for s in c.ships)
        pilots.append({"name": c.name, "title": c.title, "cls": c.class_info["name"], "color": c.class_info["sprite"]["color"],
                       "level": c.level, "credits": c.gold, "fleet": fleet, "ships": len(c.ships),
                       "capitals": sum(1 for s in c.ships if HULLS[s["hull"]].get("size", 1) >= 4),
                       "structures": towers.get(uid, 0), "licenses": len(c.ship_nodes),
                       "explored": len(c.flags.get("exp_done", [])), "relics": len(c.flags.get("relics_done", []))})
    boards = {}
    for key, title, emoji in (("level", "Highest level", "🧠"), ("credits", "Richest", "💰"),
                              ("fleet", "Biggest fleet value", "🚀"), ("capitals", "Capital ships", "👑"),
                              ("structures", "Structures anchored", "🏰"), ("licenses", "License board nodes", "📜"),
                              ("explored", "Derelicts & distress calls", "🛰️")):
        top = sorted((p for p in pilots if p[key]), key=lambda p: -p[key])[:10]
        boards[key] = {"title": title, "emoji": emoji, "rows": [{"name": p["name"], "title": p["title"], "cls": p["cls"],
                                                                 "color": p["color"], "value": p[key]} for p in top]}
    data = {"boards": boards, "pilots": len(pilots), "at": now}
    _BOARD.update(at=now, data=data)
    return data
