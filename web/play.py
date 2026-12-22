"""Playing from the browser: the 🏠 Station, 📈 Market and 🔧 Fitting pages.

Every action runs the same game function the Discord buttons do (game/universe.py), so the rules, prices and checks
are identical; this module only turns a character into page data and a request into a call.
"""
import random
import time
from functools import lru_cache
from types import SimpleNamespace

from game import universe as U
from game.data import ABILITIES, CLASSES, COMMODITIES, FACTIONS, HULLS, PARTS, STATIONS, SYSTEMS
from game.data import BLUEPRINTS as BLUEPRINTS_
STATIONS_ = STATIONS
from game.data import SYSTEMS as SYSTEMS_
from game.professions import prof

SLOTS = ("high", "mid", "low")
CAT_ORDER = ("equipment", "trade", "mineral", "ore", "moon", "salvage", "planet")
CAT_NAMES = {"equipment": "Equipment", "trade": "Trade goods", "mineral": "Minerals", "ore": "Ore and gas",
             "moon": "Moon materials", "salvage": "Salvage", "planet": "Planet materials"}
SERVICES = {"merc": "⚔️ Merc contracts", "guild": "🏛️ Guild jobs", "clone": "🧬 Cloning bay", "outfit": "🛒 Outfitter",
            "market": "📈 Market", "refinery": "⚗️ Refinery", "shipyard": "🚀 Shipyard", "industry": "🏭 Industry",
            "corp": "📋 Corp office"}
MAX_QTY = 10 ** 9


def load(db, user_id: int):
    """(character, notes) with anything time-based settled, exactly as the Discord screens load it."""
    from cogs import station as S  # imported here: the cogs import a lot
    return S.load(SimpleNamespace(db=db), user_id)


def _lock(c) -> str | None:
    from cogs import station as S
    return S.needs_ship(c)


def _ship_summary(c, ship: dict | None) -> dict | None:
    if not ship:
        return None
    h = HULLS[ship["hull"]]
    return {"name": ship["name"], "hull": h["name"], "class": h["class"], "color": h.get("color", [180, 180, 200]),
            "integrity": round(U.hull_integrity(ship), 3), "level": U.ship_level(c, ship),
            "heat": U.heat(ship), "max_heat": U.MAX_HEAT}


def _cargo(c) -> list[dict]:
    return [{"id": i, "name": COMMODITIES[i]["name"], "qty": n, "vol": round(COMMODITIES[i]["vol"] * n, 1)}
            for i, n in sorted(c.cargo.items()) if n and i in COMMODITIES]


def _storage(c) -> list[dict]:
    box = c.stash.get(c.docked, {}) if c.docked else {}
    return [{"id": i, "name": COMMODITIES[i]["name"], "qty": n} for i, n in sorted(box.items()) if n and i in COMMODITIES]


def _head(c) -> dict:
    s = U.system(c)
    st = U.station(c)
    ship = U.active_ship(c)
    return {"name": c.name, "level": c.level, "cls": c.class_info["name"], "cls_emoji": c.class_info["emoji"],
            "cls_color": c.class_info.get("color"), "gold": c.gold, "sp": c.sp, "lp": c.ap, "pp": c.pp,
            "system": s["name"] if s else "Unknown", "sec": round(s["sec"], 1) if s else None,
            "sec_label": U.sec_label(s["sec"]) if s else "", "docked": bool(c.docked),
            "station": st["name"] if st else None,
            "owner": FACTIONS[st["owner"]]["name"] if st and st.get("owner") in FACTIONS else None,
            "ship": _ship_summary(c, ship), "locked": _lock(c),
            "cargo_used": round(U.cargo_volume(c), 1) if ship else 0, "cargo_cap": U.cargo_capacity(c) if ship else 0}


# ================================================================ pages
def _next_step(db, c) -> str | None:
    from game import unlocks as UL
    try:
        return UL.next_step(c, db.tried(c.user_id))
    except Exception:  # noqa: BLE001 - a hint must never break the page
        return None


def _reparations(c) -> dict | None:
    """🏛️ What you can pay the faction that owns this station to mend your standing (None if nothing to mend)."""
    offer = U.reparation_offer(c)
    if not offer:
        return None
    fac, debt = offer
    steps = [s for s in (0.1, 0.5, 1.0) if s < debt] + [round(debt, 2)]
    return {"faction": FACTIONS[fac]["name"], "emoji": FACTIONS[fac]["emoji"], "standing": -debt,
            "steps": [{"amount": s, "cost": int(round(s * U.REPARATION)), "all": s == round(debt, 2)} for s in steps]}


def station(db, c, notes: str | None) -> dict:
    from game import quests as Q
    now = time.time()
    st = U.station(c)
    ship = U.active_ship(c)
    here = U.ships_here(c) if c.docked else []
    repair = sum(U.repair_cost(c.ships[i], c) for i in here if U.needs_repair(c.ships[i])) if c.docked else 0
    premium, payout = U.insurance(ship) if ship else (0, 0)
    try:
        from cogs.menu import alerts
        news = alerts(now)[:6]
    except Exception:  # noqa: BLE001 - the newswire is a nice-to-have
        news = []
    return {
        **_head(c), "notes": notes,
        "services": [SERVICES.get(x, x) for x in st["services"] if U.has_service(c, x)] if st else [],
        "has": {k: bool(c.docked) and U.has_service(c, k) for k in ("market", "shipyard", "outfit")},
        "desc": (st or {}).get("desc") or (U.system(c) or {}).get("blurb", ""),
        "cargo": _cargo(c), "storage": _storage(c),
        "ships": [{"index": i, **_ship_summary(c, c.ships[i]), "active": i == c.active_ship} for i in here],
        "repair": repair,
        "reparations": _reparations(c),
        "insurance": ({"premium": premium, "payout": payout, "covered": U.insured(ship, now)}
                      if ship and c.docked and premium else None),
        "story": [line.replace("**", "") for line in Q.banner(c, 3)],
        "news": [n.replace("**", "") for n in news],
        "next": _next_step(db, c),
        **flight(db, c, now),
    }


# ================================================================ 🌌 flying: warp, dock, undock, gates, autopilot
SITE_ICON = {"station": "🛰️", "gate": "🌀", "belt": "🪨", "ore": "💎", "combat": "⚔️", "relic": "🔐", "wreck": "⚙️",
             "signature": "🕳️", "moon": "🌕", "derelict": "🛰️", "planet": "🪐", "relic_hunt": "🧭", "unknown": "❔",
             "contact": "🏴‍☠️", "world": "🌍"}
SITE_GROUPS = [("station", "Stations"), ("gate", "Jump gates"), ("combat", "Combat sites"), ("belt", "Asteroid belts"),
               ("ore", "Ore anomalies"), ("relic", "Relic sites"), ("signature", "Wormhole signatures"),
               ("derelict", "Derelicts"), ("planet", "Distress calls"), ("contact", "Haulers and miners"),
               ("unknown", "Unknown signatures"), ("relic_hunt", "Your relic hunts"), ("wreck", "Wrecks"),
               ("moon", "Moons"), ("world", "Planets")]
# What you do once you're there, for the sites the website can't play yet (Discord can).
IN_DISCORD = {"combat": "fight here", "belt": "mine here", "ore": "mine here", "relic": "hack it",
              "signature": "jump through", "moon": "anchor or visit a structure", "wreck": "loot it",
              "derelict": "go aboard", "planet": "land and help", "relic_hunt": "dig out the relic",
              "unknown": "see what it is", "contact": "hail them"}


# Things you can now do from the 🔭 Explore page
EXPLORE = {"belt": "mine here", "ore": "mine here", "relic": "hack it", "signature": "jump through",
           "wreck": "loot it", "derelict": "go aboard", "planet": "land and help", "relic_hunt": "dig out the relic",
           "unknown": "see what it is", "contact": "hail them", "world": "claim it or visit your colony"}


def _extras(db, c, now: float) -> dict:
    return {"towers": db.towers(c.location) if U.in_wormhole(c) and hasattr(db, "towers") else [],
            "wrecks": db.wrecks(c.location, now) if hasattr(db, "wrecks") else []}


def _site(c, x: dict, now: float, at: str | None) -> dict:
    from game.data import STATIONS
    out = {"id": x["id"], "kind": x["kind"], "icon": SITE_ICON.get(x["kind"], "•"), "name": x["name"],
           "here": x["id"] == at, "quest": bool(x.get("quest")), "cleared": U.cleared(c, x, now),
           "secs": U.warp_seconds(c, at, x["id"]) if U.active_ship(c) else None}
    if x["kind"] == "station":
        st = STATIONS.get(x.get("station")) or {}
        f = FACTIONS.get(x.get("owner") or "")
        out["note"] = (f"{f['emoji']} {f['name']}" if f else "Independent") + (" · 🧬 clone bay" if "clone" in st.get(
            "services", []) else "")
    elif x["kind"] == "gate":
        to = SYSTEMS_[x["to"]]
        out["note"] = f"Jump to {to['name']} ({U.sec_label(to['sec'])})"
        out["sec"] = to["sec"]
    elif x["kind"] == "combat" and x.get("level"):
        dot, word = U.fight_odds(c, x["level"])
        out["note"] = f"Enemy level {x['level']} · {dot} {word} for your ship"
    elif x["kind"] == "belt":
        out["note"] = U.belt_note(c.location, x.get("ore", ""), now)
    elif x["kind"] == "world":
        from game import planets as PL
        t = PL.TYPES[x["ptype"]]
        out["note"] = (f"{t['emoji']} {t['name']} · your colony" if x["planet"] in PL.colonies(c)
                       else f"{t['emoji']} {t['name']} · claim it · output ×{PL.danger(c.location)}")
    return out


def flight(db, c, now: float) -> dict:
    """Everything the flight controls need: where you are in the system, where you can warp, a trip in progress, and
    where the autopilot can take you."""
    out = {"pinned": U.pinned(c), "transit": None, "sites": [], "at": None, "can_jump": None, "can_dock": False,
           "destinations": [], "in_wormhole": U.in_wormhole(c), "busy": U.busy_reason(c), "location": c.location}
    t = c.transit
    if t:
        from game.data import STATIONS
        names = [SYSTEMS_[t["from"]]["name"]] + [SYSTEMS_[s]["name"] for s in t["path"]] + (
            [STATIONS[t["station"]]["name"]] if t.get("station") else [])
        out["transit"] = {"kind": t.get("kind", "jump"), "to": t.get("name") or names[-1], "names": names,
                          "legs": t["legs"], "start": t["id"] / 1000, "now": now}
        return out
    if not c.docked:
        sites = U.sites(c, now, **_extras(db, c, now))
        at = c.site
        here = next((x for x in sites if x["id"] == at), None)
        out["at"] = _site(c, here, now, at) if here else None
        if here and here["kind"] == "moon":
            out["at"]["manage"] = True
        elif here and here["kind"] in EXPLORE:
            out["at"]["explore"] = EXPLORE[here["kind"]]
        elif here and here["kind"] in IN_DISCORD:
            out["at"]["discord"] = IN_DISCORD[here["kind"]]
        out["can_dock"] = bool(here and here["kind"] == "station")
        out["dock_fee"] = U.dock_fee(c) if out["can_dock"] else 0
        if here and here["kind"] == "gate":
            out["can_jump"] = SYSTEMS_[here["to"]]["name"]
        order = {k: i for i, (k, _) in enumerate(SITE_GROUPS)}
        listed = [x for x in sites if x["id"] == at or not U.cleared(c, x, now)]
        listed.sort(key=lambda x: (order.get(x["kind"], 99), x["name"]))
        out["sites"] = [_site(c, x, now, at) for x in listed]
        out["groups"] = [[k, label] for k, label in SITE_GROUPS]
    if not U.in_wormhole(c) and c.location in SYSTEMS_:
        for sid, s in SYSTEMS_.items():
            if sid == c.location:
                continue
            path = U.route(c.location, sid)
            if not path:
                continue
            low = min(SYSTEMS_[p]["sec"] for p in path)
            out["destinations"].append({"id": sid, "name": s["name"], "sec": round(s["sec"], 1),
                                        "sec_label": U.sec_label(s["sec"]), "jumps": len(path),
                                        "lowest": round(low, 1), "via": [SYSTEMS_[p]["name"] for p in path],
                                        "secs": U.route_seconds(c, path), "fuel": U.jump_cost(c) * len(path)
                                        if U.active_ship(c) else 0})
        out["destinations"].sort(key=lambda d: (d["jumps"], d["name"]))
        from game.data import STATIONS  # 🛰️ stations too: jump there, warp to it and dock
        by_sys = {d["id"]: d for d in out["destinations"]}
        for st in STATIONS.values():
            if st.get("pos_id") or st["id"] == c.docked or st["system"] not in SYSTEMS_:
                continue
            d = by_sys.get(st["system"])
            if st["system"] != c.location and not d:
                continue
            s = SYSTEMS_[st["system"]]
            out["destinations"].append({
                "id": f"st:{st['id']}", "station": True, "name": st["name"], "system": s["name"],
                "sec": round(s["sec"], 1), "sec_label": U.sec_label(s["sec"]), "jumps": d["jumps"] if d else 0,
                "lowest": d["lowest"] if d else round(s["sec"], 1), "via": (d["via"] if d else []) + [st["name"]],
                "secs": (d["secs"] if d else 0) + (U.warp_seconds(c, None, f"station:{st['id']}") if U.active_ship(c) else 0),
                "fuel": d["fuel"] if d else 0, "clone": "clone" in st.get("services", [])})
    return out


def _fly(fn):
    """A move from the website: the same game function as Discord. A trip set here is marked so gate camps still
    catch you when you arrive, and any fight that starts is kept for Discord (you're pinned until you fight)."""
    def run(c, b, db):
        ok, msg = fn(c, b, db)
        if ok and c.transit and c.transit.get("kind") != "warp":
            c.transit["web"] = True
        held = U.hold_ambush(c)
        return ok, "\n".join(x for x in (msg, held) if x)
    return run


def _travel(c, b, db):
    dest = str(b.get("dest") or "")
    now = time.time()
    if dest.startswith("st:"):  # 🛰️ a station: jump there, warp to it and dock
        from game.data import STATIONS
        ok, msg = U.fly_to_station(c, dest[3:], now, random.Random(), **_extras(db, c, now))
        dest = (STATIONS.get(dest[3:]) or {}).get("system", "")
    else:
        ok, msg = U.travel(c, dest, now, random.Random())
    if ok and c.transit and c.transit.get("kind") != "warp":  # party members who were with you follow you
        try:
            from cogs.party import follow_leader
            msg = "\n".join([msg] + follow_leader(SimpleNamespace(db=db, get_cog=lambda name: None), c, dest, now))
        except Exception:  # noqa: BLE001 - following is a nice-to-have
            pass
    return ok, msg


FLY = {"warp", "dock", "undock", "jump", "travel"}


def market(db, c, notes: str | None) -> dict:
    now = time.time()
    book = db.book
    out = {**_head(c), "notes": notes, "goods": [], "parts": [], "hulls": [],
           "has": {k: bool(c.docked) and U.has_service(c, k) for k in ("market", "shipyard", "outfit")}}
    if out["has"]["market"]:
        from game import market as M
        U.see_market(c, now, book)
        here = c.location
        news = {e["item"] for e in M.events(now) if e["system"] == here}
        hangar = c.stash.get(c.docked, {})
        for item, info in COMMODITIES.items():
            if not M.traded(item):
                continue
            p = book.get(here, item, now)
            out["goods"].append({
                "id": item, "name": info["name"], "cat": info["cat"], "vol": info["vol"],
                "buy": round(U.buy_price(c, here, item, now, p), 2) if U.can_buy(item) else None,
                "sell": round(U.sell_price(c, here, item, now, p), 2),
                "hold": c.cargo.get(item, 0), "here": hangar.get(item, 0), "news": item in news,
                "colony": bool(info.get("colony"))})
        out["goods"].sort(key=lambda g: (CAT_ORDER.index(g["cat"]) if g["cat"] in CAT_ORDER else 99, g["name"]))
        out["tax"] = round(U.sales_tax(c) * 100, 1)
    if out["has"]["shipyard"] or out["has"]["outfit"]:
        for k, p in PARTS.items():
            if p.get("price") and not p.get("crafted"):
                out["parts"].append({"id": k, "name": p["name"], "slot": U.part_slot(k), "price": p["price"],
                                     "desc": p.get("desc", ""),
                                     "licensed": not p.get("license") or bool(U.perk(c, p["license"])),
                                     "here": U.stored(c, c.docked, k)})
        out["parts"].sort(key=lambda p: (["high", "mid", "low", "charge", "rig"].index(p["slot"])
                                         if p["slot"] in ("high", "mid", "low", "charge", "rig") else 9, p["price"]))
    if out["has"]["shipyard"]:
        for k, h in HULLS.items():
            if not (h.get("shipyard") and h.get("price") and U.sold_here(c, k)):
                continue
            ok, why = U.can_fly(c, k)
            if ok and h.get("faction") and not U.good_standing(c, h["faction"]):
                ok, why = False, f"Needs good standing with the {FACTIONS[h['faction']]['name']}."
            out["hulls"].append({"id": k, "name": h["name"], "class": h["class"], "price": h["price"],
                                 "level": U.hull_level(k), "cargo": h["cargo"], "desc": h.get("desc", ""),
                                 "color": h.get("color", [180, 180, 200]), "ok": ok, "why": why.replace("**", "")})
        out["hulls"].sort(key=lambda h: h["price"])
    out["shipyards"] = shipyards(c)
    out["freight"] = freight(c)
    return out


def freight(c) -> dict:
    """🚚 Your freight contracts and this station's Freight board."""
    from game import freight as F
    now = time.time()
    view = lambda j: {**{k: j[k] for k in ("id", "size", "emoji", "name", "vol", "jumps", "danger", "pay", "collateral")},  # noqa: E731
                      "to": j["to"], "to_name": STATIONS[j["to"]]["name"],
                      "to_system": SYSTEMS[STATIONS[j["to"]]["system"]]["name"], "expires": j.get("expires"),
                      "here": j["to"] == c.docked, "fits": U.cargo_free(c) >= j["vol"]}
    board = [view(j) for j in F.offers(c.docked, now) if not F.taken(c, j["id"])] if c.docked else []
    return {"mine": [view(j) for j in F.active(c)], "board": board, "max": F.MAX_ACTIVE,
            "free": int(U.cargo_free(c)) if U.active_ship(c) else 0,
            "next": (F.board_slot(now) + 1) * F.BOARD_HOURS * 3600}


def _freight(fn):
    def run(c, b, db):
        from game import freight as F
        cid = str(b.get("id") or "")
        return F.accept(c, cid, time.time()) if fn == "take" else F.abandon(c, cid)
    return run



def shipyards(c, n: int = 8) -> list[dict]:
    """🚀 The nearest stations with a shipyard: what they sell (their faction's warships, plus civilian hulls) and
    whether your standing lets you buy the faction ones."""
    here = c.location if c.location in SYSTEMS else None
    out = []
    for st in STATIONS.values():
        if "shipyard" not in st["services"] or st["system"] not in SYSTEMS:
            continue
        path = U.route(here, st["system"]) if here else None
        if here and path is None:
            continue
        f = st.get("owner")
        out.append({"id": st["id"], "name": st["name"], "system": SYSTEMS[st["system"]]["name"],
                    "sec": round(SYSTEMS[st["system"]].get("sec", 0), 1), "jumps": len(path or []),
                    "here": st["id"] == c.docked,
                    "faction": FACTIONS[f]["name"] if f in FACTIONS else None,
                    "standing_ok": (not f or f not in FACTIONS) or U.good_standing(c, f)})
    out.sort(key=lambda s: (s["jumps"], s["name"]))
    return out[:n]


def _part(p: str) -> dict:
    return {"id": p, "name": PARTS[p]["name"], "desc": PARTS[p].get("desc", ""), "slot": U.part_slot(p),
            "type": PARTS[p]["type"]}


def fitting(db, c, notes: str | None) -> dict:
    ship = U.active_ship(c)
    out = {**_head(c), "notes": notes, "ships": [], "fit": None, "spare": []}
    here = U.ships_here(c) if c.docked else []
    out["ships"] = [{"index": i, **_ship_summary(c, c.ships[i]), "active": i == c.active_ship,
                     "flyable": U.can_fly(c, c.ships[i]["hull"])[0]} for i in here]
    if c.docked:
        out["spare"] = [{**_part(p), "count": U.stored(c, c.docked, p),
                         "licensed": not PARTS[p].get("license") or bool(U.perk(c, PARTS[p]["license"]))}
                        for p in U.parts_here(c)]
    if ship:
        h = HULLS[ship["hull"]]
        st = U.ship_combat(c)
        fire, mix, vs = U.weapon_mix(ship)
        slots = {k: {"max": h["slots"][k], "parts": [_part(p) for p in ship["upgrades"] if U.part_slot(p) == k]}
                 for k in SLOTS}
        style = ship.get("style", "balanced")
        sig = h.get("signature_text")
        if h.get("flagship"):
            sig = f"{h['class']} (fight level {U.flagship_level(c, ship['hull'])}/{h['grow'][1]}): {sig}"
        elif h.get("prof_perks"):
            sig = f"{sig} (your rank: {prof(c, h['prof'])['level']})"
        out["fit"] = {
            **_ship_summary(c, ship), "desc": h.get("desc", ""), "slots": slots,
            "flex": int(U.perk(c, "extra_upgrade")),
            "rigs": {"max": U.slot_count(c, ship, "rig"), "parts": [_part(p) for p in ship["rigs"]]},
            "charges": [_part(p) for p in ship.get("charges", [])],
            "stats": {"shield": st["shield"], "armor": st["armor"], "hull": st["hull"], "cap": st["cap"],
                      "cap_regen": st["cap_regen"], "atk": st["str"], "def": st["def"]},
            "weapons": {"firepower": round(fire, 3), "mix": {k: round(v, 3) for k, v in mix.items()},
                        "vs": {k: round(v, 2) for k, v in vs.items()}, "hardpoints": U.hardpoints(ship["hull"])},
            "abilities": [ABILITIES[a]["name"] for a in U.ship_abilities(c) if a in ABILITIES],
            "style": {"id": style, "icon": U.SHIP_STYLES[style][0], "text": U.SHIP_STYLES[style][1]},
            "styles": {k: {"icon": v[0], "text": v[1]} for k, v in U.SHIP_STYLES.items()},
            "signature": (sig or "").replace("**", ""),
            "role": h.get("role_text", ""),
            "faction_bonus": U.FACTION_SHIP_BONUS.get(h.get("faction"), {}).get("text", ""),
        }
    return out


# ================================================================ actions
def _style(c, style: str):
    ship = U.active_ship(c)
    if not ship:
        return False, "No ship."
    if style not in U.SHIP_STYLES:
        return False, "No such fight style."
    ship["style"] = style
    return True, f"{U.SHIP_STYLES[style][0]} {U.SHIP_STYLES[style][1]}"


def _qty(v) -> int:
    if v in ("max", "all"):
        return MAX_QTY
    try:
        return max(0, min(MAX_QTY, int(v)))
    except (TypeError, ValueError):
        return 0


def _item(v) -> str:
    v = str(v or "")
    return v if v in COMMODITIES else ""


def _part_id(v) -> str:
    v = str(v or "")
    return v if v in PARTS else ""


ACTIONS = {
    # name: (function(c, body, db) -> (ok, msg), needs a ship-unlocked pilot)
    "buy_goods": lambda c, b, db: U.buy_goods(c, _item(b.get("item")), _qty(b.get("qty")), time.time(), db.book),
    "sell_goods": lambda c, b, db: U.sell_goods(c, _item(b.get("item")), _qty(b.get("qty")), time.time(), db.book),
    "buy_part": lambda c, b, db: U.buy_part(c, _part_id(b.get("part"))),
    "buy_hull": lambda c, b, db: U.buy_hull(c, str(b.get("hull") or "")),
    "fit": lambda c, b, db: U.fit_part(c, _part_id(b.get("part"))),
    "unfit": lambda c, b, db: U.unfit_part(c, _part_id(b.get("part"))),
    "switch": lambda c, b, db: U.switch_ship(c, b.get("index") if isinstance(b.get("index"), int) else -1),
    "repair": lambda c, b, db: U.repair_ships(c),
    "insure": lambda c, b, db: U.insure_ship(c, time.time()),
    "style": lambda c, b, db: _style(c, str(b.get("style") or "")),
    "store": lambda c, b, db: U.store_cargo(c, _item(b.get("item")) or None),
    "load": lambda c, b, db: U.load_cargo(c, _item(b.get("item")) or None),
    "warp": _fly(lambda c, b, db: U.warp(c, str(b.get("site") or ""), time.time(), **_extras(db, c, time.time()))),
    "dock": _fly(lambda c, b, db: U.dock(c)),
    "dock_pay": _fly(lambda c, b, db: U.dock(c, pay=True)),
    "reparations": lambda c, b, db: U.reparations(c, float(b.get("amount") or 0.1)),
    "undock": _fly(lambda c, b, db: U.undock(c)),
    "jump": _fly(lambda c, b, db: U.jump_gate(c, time.time(), random.Random())),
    "travel": _fly(_travel),
}


NO_SHIP = {"prio_move", "prio_auto", "juno_read"}  # fine before Juno's Last Run gives you a ship


def act(db, user_id: int, body: dict, bot=None) -> dict:
    """Run one action for this pilot and save. Returns {ok, message} (message in Discord markdown)."""
    name = str(body.get("do") or "")
    fn = ACTIONS.get(name)
    if not fn:
        return {"ok": False, "message": "Unknown action."}
    c, notes = load(db, user_id)
    if not c:
        return {"ok": False, "message": "No character found."}
    lock = _lock(c) if name not in NO_SHIP else None
    if lock:
        return {"ok": False, "message": lock}
    if name in FLY and bot is not None:  # mid-fight in Discord: stay put, like the Discord buttons
        cog = bot.get_cog("BattleCog")
        if cog and user_id in cog.busy:
            from cogs.menu import SQUAD_HOLD
            return {"ok": False, "message": SQUAD_HOLD}
    if name in ("buy_goods", "sell_goods") and not _item(body.get("item")):
        return {"ok": False, "message": "Unknown item."}
    if name in ("buy_part", "fit", "unfit") and not _part_id(body.get("part")):
        return {"ok": False, "message": "Unknown part."}
    from game import party as PARTY  # any press keeps the presser's party alive, like in Discord
    PARTY.touch(user_id)
    ok, msg = fn(c, body, db)
    story = None
    if ok:
        from game import quests as Q  # 📖 e.g. a hand-in that needed these goods
        story = Q.auto(c)
        db.save(c)
    return {"ok": ok, "message": "\n".join(x for x in (notes, msg, story) if x)}


# ================================================================ 🏭 your blueprints (top of the Crafting page)
NEEDS_NODE = {"bp_tier2": "Advanced Industry", "bp_ships": "Ship Construction"}  # Industry nodes (Profession board)
SHOW_STATIONS = 6  # cheapest places to build, plus always the one the blueprint is at


@lru_cache(maxsize=4096)
def _jumps(a: str | None, b: str) -> int | None:
    if not a:
        return None
    path = U.route(a, b)
    return None if path is None else len(path)


def _build_cost_at(c, db, st: dict, mats: dict[str, int], now: float, here: bool, asks: dict | None = None) -> dict:
    """What building at this station costs you: the fee plus buying what you don't already have there."""
    from game import market as M
    have_box = dict(c.stash.get(st["id"], {}))
    if here:  # your hold counts where you're docked
        for m, n in c.cargo.items():
            have_box[m] = have_box.get(m, 0) + n
    disc = U.price_discount(c, st)
    buy, unsold, missing, unsold_value = 0.0, [], 0, 0.0
    for m, n in mats.items():
        short = max(0, n - have_box.get(m, 0))
        if not short:
            continue
        missing += 1
        if "market" in st["services"] and U.can_buy(m) and M.traded(m):
            key = (st["system"], m)
            if asks is None or key not in asks:  # market prices are slow to work out: once per system and item
                price = M.ask(st["system"], m, now, db.book.get(st["system"], m, now))
                if asks is None:
                    asks = {}
                asks[key] = price
            unit = asks[key] * (1 - U.perk(c, "broker")) * (1 - disc)
            buy += unit * short
        else:  # ore, gas, moon materials: mined, or bought with a buy order; valued at the usual price
            unsold.append(COMMODITIES[m]["name"])
            unsold_value += COMMODITIES[m]["price"] * short
    return {"buy": round(buy), "unsold": unsold, "missing": missing, "unsold_value": round(unsold_value)}


SLOT_NAMES = {"high": "High-slot module", "mid": "Mid-slot module", "low": "Low-slot module", "charge": "Charge",
              "rig": "Rig", "weapon": "Hand weapon", "armor": "Body armor", "head": "Headgear", "hands": "Gloves",
              "feet": "Boots", "supply": "Supply"}


def _output(bp: dict) -> dict:
    """What a blueprint makes, for the Crafting page: name, kind, what it does and what it's worth."""
    from game import exchange as X
    from game.data import ITEMS
    from game.shop_art import item_text
    kind, pid, qty = bp["makes"]
    out = {"kind": kind, "id": pid, "qty": qty, "facts": []}
    if kind == "part":
        p = PARTS[pid]
        out.update(name=p["name"], what=SLOT_NAMES.get(U.part_slot(pid), "Module"), desc=p.get("desc", ""))
        if p.get("license"):
            out["facts"].append(f"Needs the {p['license'].replace('_', ' ')} license to fit")
        worth = X.value("part", pid)
    elif kind == "item":
        it = ITEMS[pid]
        out.update(name=it["name"], what=SLOT_NAMES.get(it["slot"], "Gear"), desc=it.get("description", ""))
        if item_text(pid):
            out["facts"].append(item_text(pid))
        worth = X.value("item", pid)
    elif kind == "hull":
        h = HULLS[pid]
        out.update(name=h["name"], what=h["class"], desc=h.get("desc", ""))
        sl = h.get("slots", {})
        out["facts"] += [f"Fight level {U.hull_level(pid)}", f"Cargo {h['cargo']:,} m³",
                         " · ".join(f"{sl[k]} {k}" for k in ("high", "mid", "low", "rig") if sl.get(k))]
        worth = X.value("ship", pid)
    else:
        g = COMMODITIES[pid]
        out.update(name=g["name"], what=g["cat"].replace("_", " ").capitalize(), desc=g.get("desc", ""))
        out["facts"].append(f"{g['vol']} m³ each")
        worth = g["price"]
    out["worth"] = round(worth or 0)
    return out


@lru_cache(maxsize=1)
def outputs() -> dict:
    """What every blueprint makes (the Crafting tree shows it for any blueprint you pick)."""
    from game.data import BLUEPRINTS
    return {k: _output(b) for k, b in BLUEPRINTS.items()}


def blueprints(db, c) -> list[dict]:
    """Each blueprint you own: what it takes, where you could build it and what that costs you there (job fee after
    your standing discount, plus buying the materials you don't already have at that station)."""
    from game.data import BLUEPRINTS, STATIONS, SYSTEMS
    now = time.time()
    me = c.location if c.location in SYSTEMS else None
    industry = [st for st in STATIONS.values() if "industry" in st.get("services", []) and not st.get("player")
                and st.get("system") in SYSTEMS]
    on_hand = dict(c.cargo)
    for m, n in (c.stash.get(c.docked, {}) if c.docked else {}).items():
        on_hand[m] = on_hand.get(m, 0) + n
    out, asks = [], {}
    for b in c.bps:
        bp = BLUEPRINTS.get(b["bp"])
        if not bp:
            continue
        kind, pid, qty = bp["makes"]
        mats = U.job_mats(c, b["bp"], b.get("lvl") or 0)
        value = sum(COMMODITIES[m]["price"] * n for m, n in mats.items() if m in COMMODITIES)
        places = []
        for st in industry:
            cost = _build_cost_at(c, db, st, mats, now, here=c.docked == st["id"], asks=asks)
            fee = U.job_fee(c, bp["fee"], st)
            places.append({"id": st["id"], "name": st["name"], "system": SYSTEMS[st["system"]]["name"],
                           "sec": round(SYSTEMS[st["system"]]["sec"], 1),
                           "sec_label": U.sec_label(SYSTEMS[st["system"]]["sec"]),
                           "owner": FACTIONS[st["owner"]]["name"] if st.get("owner") in FACTIONS else "Independent",
                           "discount": round(U.fee_discount(c, st) * 100),
                           "market": "market" in st["services"], "fee": fee, **cost,
                           "total": fee + cost["buy"] + cost["unsold_value"], "jumps": _jumps(me, st["system"]),
                           "here": c.docked == st["id"]})
        places.sort(key=lambda p: (len(p["unsold"]), p["total"], p["jumps"] if p["jumps"] is not None else 99))
        show = places[:SHOW_STATIONS]
        if c.docked and not any(p["here"] for p in show):
            show += [p for p in places if p["here"]]
        need = bp.get("needs")
        made = HULLS.get(pid) if kind == "hull" else None
        out.append({
            "uid": b["uid"], "bp": b["bp"], "name": U.product_name(b["bp"]), "kind": b["kind"],
            "runs": b.get("runs"), "lvl": b.get("lvl") or 0, "qty": qty, "busy": U.bp_busy(c, b["uid"]),
            "minutes": round(U.job_minutes(c, b["bp"], b.get("lvl") or 0)), "base_fee": bp["fee"],
            "mats": [{"id": m, "name": COMMODITIES[m]["name"], "qty": n, "have": on_hand.get(m, 0),
                      "price": COMMODITIES[m]["price"], "buyable": U.can_buy(m)}
                     for m, n in sorted(mats.items(), key=lambda kv: -COMMODITIES[kv[0]]["price"] * kv[1])],
            "value": round(value),
            "needs": NEEDS_NODE.get(need, need) if need and not U.perk(c, need) else None,
            "capital": bool(made and made.get("size", 1) >= 5),
            "output": _output(bp),
            "stations": show,
        })
    out.sort(key=lambda x: (x["kind"] != "bpc", x["name"]))
    return out


# ================================================================ 👥 crew
FOOT_STATS = ("hp", "str", "mag", "def", "spd", "crit", "acc", "eva")


def _class_board(cls: str) -> dict:
    """One class's region of the 🧠 Skill board, for a sidekick."""
    from game import crew as CREW
    tree = CREW._tree()
    ids = set(CREW.region_nodes(cls))
    return {"nodes": {n: {"name": tree.nodes[n]["name"], "kind": tree.nodes[n]["kind"], "pos": tree.nodes[n]["pos"],
                          "desc": tree.describe(n), "cost": CREW.node_cost(n)} for n in ids},
            "links": sorted({tuple(sorted((x, y))) for x in ids for y in tree.links[x] if y in ids})}


def crew(db, c, notes: str | None) -> dict:
    from game import crew as CREW
    from game import quests as Q
    from game.data import CLASSES
    CREW.tidy(c)
    you = c.stats()
    act = CREW.active_sidekick(c)
    sks = [{"id": sk["id"], "name": sk["name"], "color": list(sk.get("look") or CREW.LOOKS[0]), "cls": sk["cls"],
            "cls_name": CLASSES[sk["cls"]]["name"], "nodes": sk["nodes"], "active": bool(act and act["id"] == sk["id"]),
            "open": {n: CREW.node_cost(n) for n in CREW.open_nodes(sk)}, "spent": CREW.sidekick_spent(sk),
            "abilities": [ABILITIES[a]["name"] for a in CREW.sidekick_abilities(sk) if a in ABILITIES],
            "stats": {k: v for k, v in CREW.sidekick_stats(c, sk).items() if k in FOOT_STATS}}
           for sk in CREW.sidekicks(c)]
    ships = [{"index": i, "name": s["name"], "hull": s["hull"], "slots": CREW.slots(s), "cid": s.get("cid"),
              "active": i == c.active_ship, "crew": len(CREW.aboard_of(c, s)),
              "bonus": CREW.bonus_text(CREW.crew_bonus(c, s)) if CREW.aboard_of(c, s) else ""}
             for i, s in enumerate(c.ships)]
    crew_list = []
    for m in CREW.ship_crew(c):
        where = next((s for s in ships if s["cid"] is not None and s["cid"] == m.get("ship")), None)
        crew_list.append({"id": m["id"], "name": m["name"], "color": list(m.get("look") or CREW.LOOKS[0]),
                          "role": m["role"], "rank": m["rank"], "next": CREW.rank_cost(m),
                          "ship": where["index"] if where else None,
                          "gives": CREW.bonus_text({k: v * m["rank"] for k, v in CREW.ROLES[m["role"]][2].items()})})
    return {**_head(c), "notes": notes, "pool": CREW.pool(c), "share": CREW.XP_SHARE, "sidekicks": sks,
            "max_sidekicks": CREW.MAX_SIDEKICKS, "crew": crew_list, "ships": ships, "max_rank": CREW.MAX_RANK,
            "half": CREW.HALF, "stack": list(CREW.STACK), "story_done": Q.done(c, CREW.QUEST),
            "story_started": bool(Q.state(c, CREW.QUEST)),
            "roles": {k: {"name": v[0], "emoji": v[1], "what": v[3]} for k, v in CREW.ROLES.items()},
            "boards": {cls: _class_board(cls) for cls in sorted({sk["cls"] for sk in sks})},
            "you": {k: you.get(k, 0) for k in FOOT_STATS}}


def _crew_act(name: str):
    def run(c, b, db):
        from game import crew as CREW
        i = b.get("id")
        if name == "learn":
            return CREW.unlock(c, i, str(b.get("node") or ""))
        if name == "bring":
            return CREW.set_active(c, i)
        if name == "skretrain":
            return CREW.retrain(c, i)
        if name == "skdismiss":
            return CREW.dismiss_sidekick(c, i)
        if name == "assign":
            return CREW.assign(c, i, b.get("ship"))
        if name == "train":
            return CREW.train(c, i)
        return CREW.dismiss_crew(c, i)
    return run


ACTIONS.update({f"crew_{k}": _crew_act(k) for k in ("learn", "bring", "skretrain", "skdismiss", "assign", "train",
                                                     "dismiss")})


# ================================================================ ⚔️ fights, started and followed from the website
def _fight_channel(bot, c):
    """The channel this pilot plays in: fights post into their private fight thread there."""
    ids = [getattr(bot, "play_channel", {}).get(c.user_id)] + [int(k) for k in reversed(c.flags.get("fight_rooms", {}))]
    for cid in ids:
        ch = bot.get_channel(cid) if cid else None
        if ch is not None and hasattr(ch, "create_thread"):
            return ch
    return None


async def start_fight(db, bot, user_id: int, what: str, arg: str = "") -> dict:
    """⚔️ Engage the combat site you're at, 🚨 face the pirates holding you, or start a fight on foot from a station
    (a 📖 quest fight, a 🏛️ guild job or a ⚔️ merc contract), exactly as the Discord buttons do.
    The fight plays in your Discord fight thread too; the ⚔️ Fight page follows it live."""
    if bot is None or not bot.get_cog("BattleCog"):
        return {"ok": False, "message": "Fights need the bot running."}
    c, notes = load(db, user_id)
    if not c:
        return {"ok": False, "message": "No character found."}
    lock = _lock(c) if what != "juno" else None  # Juno's Last Run is how you get your ship
    if lock:
        return {"ok": False, "message": lock}
    cog, now = bot.get_cog("BattleCog"), time.time()
    if user_id in cog.busy:
        return {"ok": True, "message": "You're already in a fight.", "fight": True}
    channel = _fight_channel(bot, c)
    if channel is None:
        return {"ok": False, "message": "The bot doesn't know which channel you play in yet. Press 🎮 **Play** in "
                                        "Discord once (since the bot last restarted), then try again here."}
    held, contract = None, None
    if what in ("quest_fight", "guild", "merc", "juno"):  # 🦶 on foot, from the station you're docked at
        if not c.docked:
            return {"ok": False, "message": "Fights on foot start from a station: dock first."}
        site = None
        if what == "quest_fight":
            from game import quests as Q
            site, why = Q.foot_site(c, arg) if arg in Q.ARCS else (None, "No such story.")
            if not site:
                return {"ok": False, "message": why}
        elif what == "guild":
            from cogs import contracts as CT
            from game.data import CONTRACTS
            if arg not in CONTRACTS or not CT.visible(c, arg) or CONTRACTS[arg].get("story"):
                return {"ok": False, "message": "That guild job isn't posted here."}
            why = CT.blocked(c, arg)
            if why:
                return {"ok": False, "message": why + "."}
            contract = arg
        elif what == "juno":
            from cogs import contracts as CT
            from game import juno as JR
            if arg != JR.chapter(c) or c.flags.get("rustwing") or not CT.visible(c, arg):
                return {"ok": False, "message": "That chapter isn't open. Juno's at Port Calder."}
            why = CT.blocked(c, arg)
            if why:
                return {"ok": False, "message": why + "."}
            contract = arg
        elif not U.has_service(c, "merc"):
            return {"ok": False, "message": "No merc board at this station."}
        user = SimpleNamespace(id=user_id, name=c.name, display_name=c.name, mention=f"<@{user_id}>")
        ok, msg = await cog.open_lobby(channel, user, None, contract=contract, site=site)
        name = (site or {}).get("name", "")[2:] or (CONTRACTS[contract]["name"] if contract else "Merc contract")
        return {"ok": ok, "fight": ok, "message": (f"⚔️ **{name}** is on! Your party joins if they're docked here."
                                                   if ok else msg)}
    if what == "face":
        if not U.pinned(c):
            return {"ok": False, "message": "Nobody's holding you."}
        site = held = c.flags.pop("ambush")
        db.save(c)
    else:
        site = U.here(c, now, **_extras(db, c, now))
        if not site or site["kind"] != "combat":
            return {"ok": False, "message": "Warp to a combat site first."}
        if U.cleared(c, site, now):
            return {"ok": False, "message": "You've already cleared this one."}
        if not U.armed(c) and not site.get("landing"):
            return {"ok": False, "message": "No weapons fitted. Dock and fit a laser (🛸 Hangar)."}
    user = SimpleNamespace(id=user_id, name=c.name, display_name=c.name, mention=f"<@{user_id}>")
    ok, msg = await cog.open_lobby(channel, user, None, site=site)
    if not ok and held:  # couldn't start it: they're still holding you
        c = db.get(user_id)
        c.flags["ambush"] = held
        db.save(c)
    return {"ok": ok, "fight": ok, "message": (f"⚔️ **{site['name']}**: engaging! Your party joins if they're here."
                                               if ok else msg)}


def fight_order(bot, user_id: int, order: str) -> dict:
    """🔥 Overheat or 💨 warp out in the ship fight you're in (the same orders as the buttons in Discord)."""
    from game import livefight as LF
    cog = bot.get_cog("BattleCog") if bot is not None else None
    fid = LF.BY_USER.get(user_id)
    orders = cog.orders.get(fid) if cog and fid else None
    if orders is None or order not in ("heat", "warp"):
        return {"ok": False, "message": "You can't do that in this fight."}
    if user_id not in cog.busy:
        return {"ok": False, "message": "You're not flying in this fight."}
    orders.setdefault(user_id, set()).add(order)
    return {"ok": True, "message": "🔥 Overheating at the start of the next round." if order == "heat"
            else "💨 Trying to warp out at the start of the next round."}


def fight_state(user_id: int, since: int = 0, bot=None) -> dict:
    from game import livefight as LF
    feed = LF.for_user(user_id, max(0, since))
    if not feed:
        return {"fight": None}
    cog = bot.get_cog("BattleCog") if bot is not None else None
    feed["orders"] = bool(cog and not feed["done"] and feed["id"] in cog.orders and user_id in cog.busy)
    return {"fight": feed}


# ================================================================ 📖 quests & jobs: story arcs and every job board
def _quest_arc(c, arc_id: str) -> dict:
    from cogs.quests import _status, reward_text
    from game import quests as Q
    arc, s = Q.ARCS[arc_id], Q.state(c, arc_id)
    emo, status = _status(c, arc_id)
    why = None if s else Q.locked_reason(c, arc_id)
    giver = arc.get("giver") or {}
    fly = Q.fly_target(c, arc_id)
    out = {"id": arc_id, "name": arc["name"], "emoji": arc["emoji"], "blurb": arc.get("blurb", ""), "state": emo,
           "status": status, "steps": len(arc["steps"]), "step": s["step"] if s and not s.get("done") else None,
           "done": bool(s and s.get("done")), "started": bool(s), "locked": why,
           "start": None if s else Q.where_to_start(arc_id),
           "can_start": not s and not why and (not giver or c.docked == giver.get("station")),
           "reward": reward_text(arc.get("reward", {}), arc_id), "outro": arc.get("outro") if s and s.get("done")
           else None, "fly": {"to": fly[0], "name": fly[1]} if fly and (s or not why) else None, "now": None}
    if s and not s.get("done"):
        st = arc["steps"][s["step"]]
        ready, _ = Q.progress(c, arc_id)
        g = st["goal"]
        out["now"] = {"title": st["title"], "text": st["text"], "directions": Q.directions(c, arc_id),
                      "ready": ready, "type": g["type"], "skip": bool(st.get("skip")), "pays": reward_text(st["reward"]) if st.get("reward") else None,
                      "fight": g.get("name") if g["type"] == "fight_foot" else None,
                      "fight_here": g["type"] == "fight_foot" and c.docked == g.get("station")}
    return out


def _juno(c) -> dict | None:
    """🚀 Juno's Last Run (the opening story) while it's still going: the chapter to fight and the pages to read."""
    from cogs.menu import STORY_PAGES, story_pending, story_seen
    from game import juno as JR
    from game.story import JUNO_CHAPTERS
    pending = story_pending(c)
    if c.flags.get("rustwing") and not pending:
        return None
    cid = None if c.flags.get("rustwing") else JR.chapter(c)
    n = JR.number(cid) if cid else None
    seen = story_seen(c)
    return {"chapter": cid, "n": n, "of": len(JR.CHAPTERS), "here": c.docked == "port_calder",
            "title": JUNO_CHAPTERS[n - 1][0] if n else None, "brief": JUNO_CHAPTERS[n - 1][1] if n else None,
            "pending": pending, "read_n": seen + 1 if pending else None,
            "pages": {k: [{"title": t, "text": b} for t, b in v] for k, v in STORY_PAGES.items()},
            "replay": [k for k, ok in (("a", 1 <= seen), ("b", 2 <= seen)) if ok]}


def _juno_read(c, b, db):
    """The last page of a Juno chapter's story: mark it read (like Discord's story_done)."""
    from cogs.menu import story_seen
    from game import juno as JR
    n = _int(b.get("n"), 0)
    if not story_seen(c) < n <= JR.done(c):
        return True, ""
    c.flags["juno_seen"] = n
    if n == 3:
        c.flags["last_run_seen"] = True
        return True, ("🛸 **The Rustwing is yours, and so is the Reach.** Undock from the 🛰️ Station page and fly: "
                      "every station, gate, belt and site is out in space. More stories wait on this page.")
    return True, ""


def quests(db, c, notes: str | None) -> dict:
    """The 📖 Quests page: the story journal, then every job board at the station you're docked at."""
    from cogs import contracts as CT
    from game import missions as MS, quests as Q, relichunt as RH, security as SEC, simulator as SIM
    from game.data import CONTRACTS
    now = time.time()
    gone = SEC.expire(c, now) + RH.expire(c, now) + MS.expire(c, now)
    if gone:
        db.save(c)
    order = {a: i for i, a in enumerate(Q.ARCS)}
    groups = []
    for key, title in Q.GROUPS:
        arcs = [_quest_arc(c, a) for a in Q.ARCS if Q.ARCS[a]["group"] == key]
        rank = {"🟢": 0, "▶️": 1, "✨": 2, "📍": 3, "🔒": 4, "✅": 5}
        arcs.sort(key=lambda x: (rank.get(x["state"], 9), order[x["id"]]))
        if arcs:
            groups.append({"title": title, "arcs": arcs})
    here = c.docked
    juno = _juno(c)
    # 🎯 security missions
    fac = SEC.office(here) if here else None
    mine_sec = SEC.active(c)
    sec_board = [m for m in SEC.offers(here, now) if not any(x["id"] == m["id"] for x in mine_sec)
                 and m["id"] not in c.flags.get("secm_done", [])] if fac else []

    def sec_row(m):
        return {"id": m["id"], "level": m["level"], "name": m["name"], "system": SYSTEMS[m["system"]]["name"],
                "credits": m["credits"], "lp": m["lp"], "bring": SEC.RECOMMENDED[m["level"]], "text": SEC.describe(m, c),
                "fly": m["system"] if m["system"] != c.location else None}
    # 🏛️ guild jobs and ⚔️ merc contracts
    guild = []
    if here:
        for cid in CONTRACTS:
            if not CT.visible(c, cid) or CONTRACTS[cid].get("story"):
                continue
            con = CONTRACTS[cid]
            guild.append({"id": cid, "name": con["name"], "fights": len(con["stages"]), "text": con["description"],
                          "sp": CT.job_sp(c, cid, 1, None), "cr": CT.job_cr(c, cid, 1), "blocked": CT.blocked(c, cid),
                          "warn": CT.under_level(c, cid)})
    # 📋 corp jobs
    corp_board = [j for j in MS.offers(here, now) if not MS.taken(c, j["id"])] if here else []
    corp_mine = [{"id": m["id"], "title": m["title"], "text": MS.describe(m, c), "due": int(m["expires"]),
                  "to": STATIONS[m["to"]]["name"], "here": m["to"] == here,
                  "ready": m["to"] == here and MS.have(c, m) >= m["qty"],
                  "fly": f"st:{m['to']}" if m["to"] != here else None} for m in c.missions]
    # 🧭 relic hunts
    relic_board = [h for h in RH.offers(here, now) if h["id"] not in c.flags.get("relics_done", [])] if here else []

    def relic_row(h):
        t = RH.TIERS[h["tier"]]
        path = U.route(c.location, h["system"]) if c.location in SYSTEMS else None
        return {"id": h["id"], "relic": h["relic"], "who": h["who"], "signal": t["name"], "scan": t["min_scan"],
                "system": SYSTEMS[h["system"]]["name"], "jumps": len(path or []), "pay": h["pay"],
                "text": RH.describe(h), "fly": h["system"] if h["system"] != c.location else None}
    plans = [{"id": b, "name": U.product_name(b)} for b in RH.exchange_plans()] if here else []
    # 🎮 training simulator
    sess = SIM.session(c)
    sim = {"rate": SIM.RATE, "cap": SIM.DAILY_CAP, "banked": SIM.banked_today(c, now), "left": SIM.left_today(c, now),
           "pending": SIM.pending(c, now) if sess else 0, "reset": SIM.next_reset(now),
           "mode": sess["mode"] if sess else None, "since": int(sess["start"]) if sess else None,
           "modes": {k: {"name": m["name"], "emoji": m["emoji"], "unit": m["unit"]} for k, m in SIM.MODES.items()},
           "here": bool(here)}
    return {**_head(c), "notes": "\n".join(x for x in (notes, *gone) if x) or None, "focus": Q.current(c),
            "groups": groups, "juno": juno,
            "security": {"office": FACTIONS[fac]["name"] if fac else None, "board": [sec_row(m) for m in sec_board],
                         "mine": [sec_row(m) for m in mine_sec], "max": SEC.MAX_ACTIVE,
                         "standing": round(U.standing(c, fac), 2) if fac else None},
            "guild": {"jobs": guild, "merc": bool(here) and U.has_service(c, "merc"),
                      "supplies": sum(c.supplies.values())},
            "corp": {"offices": [MS.CORPS[k]["name"] for k in MS.corps_at(here)] if here else [],
                     "board": [{"id": j["id"], "title": j["title"], "text": MS.describe(j, c), "reward": j["reward"],
                                "pp": round(j["pp"] * MS.PP_PER_UNIT), "corp": MS.CORPS[j["corp"]]["name"]}
                               for j in corp_board],
                     "mine": corp_mine, "max": MS.MAX_ACTIVE},
            "relics": {"board": [relic_row(h) for h in relic_board], "mine": [relic_row(h) for h in RH.active(c)],
                       "max": RH.MAX_ACTIVE, "marks": RH.marks(c), "price": RH.MARK_PRICE, "plans": plans,
                       "scan": round(U.scan_strength(c), 2)},
            "sim": sim}


def _qid(b) -> str:
    return str(b.get("id") or "")[:80]


def _sim(fn):
    def run(c, b, db):
        from game import simulator as SIM
        return getattr(SIM, fn)(c, *([str(b.get("mode") or "")] if fn == "start" else []))
    return run


def _job(mod: str, fn: str, timed: bool = False):
    def run(c, b, db):
        import importlib
        f = getattr(importlib.import_module(f"game.{mod}"), fn)
        return f(c, _qid(b), time.time()) if timed else f(c, _qid(b))
    return run


ACTIONS.update({
    "quest_start": _job("quests", "start"),
    "quest_turn": _job("quests", "turn_in"),
    "quest_skip": _job("quests", "skip"),
    "secm_take": _job("security", "accept", True),
    "secm_drop": _job("security", "abandon"),
    "job_take": _job("missions", "accept", True),
    "job_done": _job("missions", "deliver", True),
    "job_drop": _job("missions", "abandon"),
    "relic_take": _job("relichunt", "accept", True),
    "relic_drop": _job("relichunt", "abandon"),
    "relic_buy": _job("relichunt", "buy_plan"),
    "sim_start": _sim("start"),
    "sim_stop": _sim("stop"),
})


# ================================================================ 🏭 industry and ⛏️ mining
def _bp_row(c, b: dict) -> dict:
    from game.data import BLUEPRINTS
    bp = BLUEPRINTS[b["bp"]]
    row = {"uid": b["uid"], "bp": b["bp"], "name": U.product_name(b["bp"]), "kind": b["kind"], "lvl": b.get("lvl", 0),
           "runs": b.get("runs"), "busy": U.bp_busy(c, b["uid"]), "label": U.bp_label(b),
           "locked": bool(bp.get("needs") and not U.perk(c, bp["needs"])), "build": None, "copy": None,
           "research": None, "invent": None}
    if b["kind"] == "bpc":
        mats = U.job_mats(c, b["bp"], row["lvl"])
        row["build"] = {"minutes": round(U.job_minutes(c, b["bp"], row["lvl"]), 1),
                        "fee": U.job_fee(c, bp["fee"]) if c.docked else bp["fee"],
                        "mats": [{"name": COMMODITIES[m]["name"], "need": n, "have": U.mats_on_hand(c, m)}
                                 for m, n in mats.items()]}
        if U.t2_of(b["bp"]):
            t2, fee, cores, mins, chance, runs = U.invent_cost(c, b)
            row["invent"] = {"name": U.product_name(t2), "fee": fee, "cores": cores, "minutes": round(mins),
                             "chance": round(chance, 3), "runs": runs}
    else:
        fee, minutes, runs = U.copy_cost(c, b)
        row["copy"] = {"fee": fee, "minutes": round(minutes), "runs": runs}
        if row["lvl"] < U.research_cap(c):
            cr, cores, mins = U.research_cost(c, b)
            row["research"] = {"fee": cr, "cores": cores, "minutes": round(mins), "to": row["lvl"] + 1}
    return row


def _plan_groups(c) -> list[dict]:
    """Every original for sale, grouped like Discord's menus."""
    from cogs.station import low_plan, structure_plan
    from game.data import BLUEPRINTS
    owned = {b["bp"] for b in c.bps if b["kind"] == "bpo"}

    def offered(b):  # capital plans: only from a faction that counts you as a friend
        made = HULLS.get(BLUEPRINTS[b]["makes"][1]) if BLUEPRINTS[b]["makes"][0] == "hull" else None
        return not (made and made.get("crafted") and not U.good_standing(c, made["faction"]))
    groups = {"goods": [], "high": [], "low": [], "ships": [], "structures": []}
    for b, bp in BLUEPRINTS.items():
        if bp.get("invented_from") or bp.get("drop_only") or not offered(b):
            continue
        kind, pid, _ = bp["makes"]
        key = ("structures" if structure_plan(b) else "ships" if kind == "hull" else "low" if low_plan(b)
               else "high" if kind == "part" else "goods")
        needs = {"bp_tier2": "Advanced Industry", "bp_ships": "Ship Construction"}.get(bp.get("needs"))
        groups[key].append({"id": b, "name": U.product_name(b), "price": bp["price"], "owned": b in owned,
                            "needs": needs, "locked": bool(bp.get("needs") and not U.perk(c, bp["needs"])),
                            "slot": U.part_slot(pid) if kind == "part" else None, "runs": U.copy_runs(b)})
    titles = {"goods": "🧪 Gear, supplies, goods and charges", "high": "🔫 High and mid slot modules",
              "low": "🟠 Low slot modules and rigs", "ships": "🚀 Ships", "structures": "🏰 Wormhole structures"}
    return [{"key": k, "title": titles[k], "plans": sorted(v, key=lambda p: (p["price"], p["name"]))}
            for k, v in groups.items() if v]


def industry(db, c, notes: str | None) -> dict:
    """The 🏭 Industry page: running jobs, your blueprints and what you can do with them, plans for sale, mining."""
    from game import minigames as G  # noqa: F401  (auto-mining lives there)
    now = time.time()
    done = U.collect_jobs(c, now)
    if done:
        db.save(c)

    def job(j):
        kind = j.get("kind") or ("research" if j.get("research") else "build")
        return {"kind": kind, "name": U.product_name(j["bp"]), "station": STATIONS_.get(j.get("station"), {}).get("name"),
                "start": j.get("start"), "done": int(j["done_at"])}
    office = bool(c.docked) and U.has_service(c, "industry")
    # ⛏️ belts here and auto-mining
    belts = []
    if c.location in SYSTEMS:
        at = U.here(c, now) if not c.docked else None
        for x in U.sites(c, now):
            if x["kind"] in ("belt", "ore"):
                ore = x["ore"]
                belts.append({"id": x["id"], "name": x["name"], "ore": COMMODITIES[ore]["name"],
                              "price": COMMODITIES[ore]["price"], "here": bool(at and at["id"] == x["id"]),
                              "licensed": bool(U.licensed(c, ore)),
                              "note": "⭐ ×2 yield today" if x["kind"] == "ore" else U.belt_note(c.location, ore, now)})
    run = c.mining if c.mining and c.mining.get("afk") else None
    ores = [{"id": o, "name": COMMODITIES[o]["name"], "qty": n, "batches": n // 10,
             "makes": " + ".join(f"{k} {COMMODITIES[m]['name']}" for m, k in COMMODITIES[o]["refine"].items())}
            for o, n in c.cargo.items() if "refine" in COMMODITIES.get(o, {})]
    return {**_head(c), "notes": "\n".join(x for x in (notes, *done) if x) or None,
            "office": office, "refinery": bool(c.docked) and U.has_service(c, "refinery"),
            "slots": {"build": [len(U.build_jobs(c)), U.job_slots(c)],
                      "science": [len(U.research_jobs(c)), U.research_slots(c)]},
            "cores": c.cargo.get("data_cores", 0), "jobs": [job(j) for j in sorted(c.jobs, key=lambda j: j["done_at"])],
            "bps": sorted((_bp_row(c, b) for b in c.bps if b["bp"] in BLUEPRINTS_),
                          key=lambda b: (b["kind"], b["name"])),
            "plans": _plan_groups(c) if office else [], "belts": belts, "ores": ores,
            "mining": {"ore": COMMODITIES[run["ore"]]["name"], "since": int(run["start"]),
                       "units": U.afk_units(c, now), "ganked": U.afk_ganked(c, now),
                       "max_hours": U.AFK_MAX_HOURS} if run else None,
            "can_mine": bool(not c.docked and U.here(c, now) and U.here(c, now)["kind"] in ("belt", "ore"))}


def _afk_start(c, b, db):
    from game import minigames as G
    now = time.time()
    site = U.here(c, now, **_extras(db, c, now))
    return G.start_afk(c, site, now, random.Random()) if site else (False, "Warp to an asteroid belt first.")


def _afk_stop(c, b, db):
    msg = U.stop_afk(c, time.time(), random.Random())
    if not msg:
        return False, "Your lasers weren't running."
    if c.ambush:  # pirates came for the rig: they hold you until you fight them (⚔️ Fight page or Discord)
        U.hold_ambush(c)
    return True, msg


def _uid(b) -> int:
    try:
        return int(b.get("uid"))
    except (TypeError, ValueError):
        return -1


ACTIONS.update({
    "ind_build": lambda c, b, db: U.start_job(c, _uid(b), time.time()),
    "ind_copy": lambda c, b, db: U.start_copy(c, _uid(b), time.time()),
    "ind_research": lambda c, b, db: U.start_research(c, _uid(b), time.time()),
    "ind_invent": lambda c, b, db: U.start_invent(c, _uid(b), time.time()),
    "bp_buy": lambda c, b, db: U.buy_blueprint(c, _qid(b)),
    "refine": lambda c, b, db: U.refine(c, _item(b.get("item"))),
    "afk_go": _afk_start,
    "afk_stop": _afk_stop,
})
FLY.update({"afk_go", "afk_stop"})  # out in space: not while you're in a Discord fight


# ================================================================ 📝 market orders and 🏪 the Exchange
def trading(db, c, notes: str | None) -> dict:
    """Your market orders, the station hangar, and order quotes for every good here (Market page tabs)."""
    from game import market as M
    now = time.time()
    quotes = []
    if c.docked and U.has_service(c, "market"):
        for item, info in COMMODITIES.items():
            if not M.traded(item):
                continue
            q = {"id": item, "name": info["name"], "cat": info["cat"], "have": U.mats_on_hand(c, item),
                 "bid": round(M.bid(c.location, item, now), 2), "ask": round(M.ask(c.location, item, now), 2)}
            for side in ("buy", "sell"):
                q[side] = [{"price": round(p, 2), "eta100": round(min(999, M.eta_hours(side, p, c.location, item, 100,
                                                                                          now)), 1)}
                           for p in (M.preset_price(side, k, c.location, item, now) for k in range(4))]
            quotes.append(q)
    orders = [{"id": o["id"], "side": o["side"], "item": COMMODITIES[o["item"]]["name"], "price": o["price"],
               "filled": o["total"] - o["qty"], "total": o["total"], "station": STATIONS_[o["station"]]["name"],
               "here": o["station"] == c.docked, "rate": round(M.fill_rate(o["side"], o["price"], o["system"],
                                                                           o["item"], now))} for o in c.orders]
    hangars = [{"station": STATIONS_[sid]["name"], "here": sid == c.docked,
                "items": [{"name": COMMODITIES[i]["name"], "qty": n} for i, n in items.items()]}
               for sid, items in c.stash.items() if items]
    return {**_head(c), "notes": notes, "quotes": quotes, "orders": orders, "max_orders": M.MAX_ORDERS,
            "fee": round(U.order_fee(c) * 100, 2), "tax": round(U.order_tax(c) * 100, 2), "hangars": hangars}


def exchange(db, c, notes: str | None) -> dict:
    """🏪 The player market in your region: buy, list what's stored here, and your own listings."""
    from game import exchange as X
    now = time.time()
    paid = X.collect(db, c, now)
    if paid:
        db.save(c)
    region = X.region_of(c.docked)
    others = []
    if region:
        X.settle_region(db, region, now)
        others = sorted((x for x in db.listings(region) if x["seller"] != c.user_id and x["qty"] > 0
                         and x["expires"] > now), key=lambda x: (X.thing_name(x["kind"], x["item"], x["data"]), x["price"]))

    def row(x, mine=False):
        out = {"id": x["id"], "name": X.thing_name(x["kind"], x["item"], x["data"]), "qty": x["qty"],
               "price": x["price"], "station": STATIONS_[x["station"]]["name"], "seller": x["seller_name"],
               "value": X.value(x["kind"], x["item"], x["data"]), "kind": x["kind"]}
        if mine:
            out.update(region=X.region_name(x["region"]), ends=int(x["expires"]), eta=X.eta_text(x))
        return out
    stock = []
    if region and U.has_service(c, "market"):
        for code, name, n in X.listable(c):
            d = X.describe(c, code)
            if not d:
                continue
            kind, item, data, have = d
            val = X.value(kind, item, data)
            steps = []
            for f in X.PRICE_STEPS:
                p = max(1, round(val * f))
                if not any(s["price"] == p for s in steps):
                    steps.append({"price": p, "pct": round((f - 1) * 100),
                                  "eta": X.eta_text({"kind": kind, "item": item, "price": p, "qty": 1})})
            stock.append({"code": code, "name": name, "have": n, "value": val, "npc": bool(X.demand_class(kind, item)),
                          "steps": steps})
    return {**_head(c), "notes": "\n".join(x for x in (notes, *paid) if x) or None,
            "region": X.region_name(region) if region else None, "listings": [row(x) for x in others],
            "mine": [row(x, True) for x in db.listings_of(c.user_id)], "max": X.MAX_LISTINGS, "stock": stock,
            "fee": round(X.LIST_FEE * 100), "tax": round(X.SALES_TAX * 100)}


def _int(v, default=0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


ACTIONS.update({
    "order": lambda c, b, db: U.place_order(c, "buy" if b.get("side") == "buy" else "sell", _item(b.get("item")),
                                            _int(b.get("code"), -1), 10 ** 9 if b.get("qty") == "max"
                                            else max(0, _int(b.get("qty"))), time.time()),
    "order_cancel": lambda c, b, db: U.cancel_order(c, _int(b.get("id"), -1)),
    "collect": lambda c, b, db: U.collect_stash(c),
    "ex_buy": lambda c, b, db: __import__("game.exchange", fromlist=["buy"]).buy(
        db, c, _int(b.get("id"), -1), max(1, _int(b.get("qty"), 1)), time.time()),
    "ex_list": lambda c, b, db: __import__("game.exchange", fromlist=["create"]).create(
        db, c, str(b.get("code") or "")[:120], max(1, _int(b.get("qty"), 1)), max(0, _int(b.get("price"))), time.time()),
    "ex_cancel": lambda c, b, db: __import__("game.exchange", fromlist=["cancel"]).cancel(
        db, c, _int(b.get("id"), -1), time.time()),
})


# ================================================================ 🔭 exploring: whatever you're doing at this site
DIG_TEXT = {"calm": "🟢 calm", "tremor": "🟡 a tremor building", "quake": "🔴 a quake coming"}


def _game_view(c) -> dict | None:
    from game import minigames as G
    g = c.game
    if not g:
        return None
    out = {"type": g["type"], "name": g["name"], "log": g.get("log", ""), "rows": G.ROWS, "cols": G.COLS,
           "threat": U.threat_label(g.get("threat", 0.0)), "cells": []}
    if g["type"] == "hack":
        reach = G.hack_clickable(g)
        core = g["cells"].index("core")
        for i in range(G.CELLS):
            if i in g["open"]:
                kind = g["cells"][i]
                out["cells"].append({"open": True, "kind": kind,
                                     "dist": G.dist(i, core) if kind == "empty" else None})
            else:
                out["cells"].append({"open": False, "can": i in reach})
        out.update(hp=max(0, g["hp"]), max=g["max"],
                   loot=", ".join(f"{n} {COMMODITIES[k]['name']}" for k, n in g["loot"].items()) or "nothing yet")
    else:
        for i in range(G.CELLS):
            if i in g["mined"]:
                out["cells"].append({"open": True, "kind": "gas" if i in g["volatile"] else f"r{g['rich'][i]}"})
            else:
                out["cells"].append({"open": False, "can": True})
        out.update(cycles=max(0, g["cycles"]), got=g["got"], ore=COMMODITIES[g["ore"]]["name"], unit=g["unit"],
                   hold=[round(U.cargo_volume(c)), U.cargo_capacity(c)])
    return out


def _exp_view(c) -> dict | None:
    from game import expeditions as EX
    from game.data import ITEMS
    e = EX.run(c)
    if not e:
        return None
    planet = e["kind"] == "planet"
    haul = [f"{n} {COMMODITIES[k]['name']}" for k, n in e["haul"].items() if k in COMMODITIES]
    haul += [f"🧪 {n} {ITEMS[k[4:]]['name']}" for k, n in e["haul"].items() if k.startswith("sup:")]
    return {"name": e["name"], "planet": planet, "room": min(e["room"] + 1, e["rooms"]), "rooms": e["rooms"],
            "level": EX._level(c, e), "hp": e["hp"], "max": e["max"], "cr": e["cr"], "haul": haul,
            "rescued": len(e["rescued"]), "saved": e.get("saved", 0), "log": e["log"], "survivor": e.get("survivor"),
            "cleared": e.get("over") == "cleared",
            "doors": [{"label": d["label"], "hint": d["hint"]} for d in e["doors"]] if not e.get("over") else [],
            "heals": [{"id": k, "name": ITEMS[k]["name"], "n": n, "text": ITEMS[k].get("effect_text", "")}
                      for k, n in c.supplies.items() if ITEMS.get(k, {}).get("use", {}).get("heal_pct")]}


def explore(db, c, notes: str | None) -> dict:
    """The 🔭 Explore page: probes and wormholes, and the activity at the site you're at."""
    from game import jspace as J, piracy as PIR, relichunt as RH, unknown as UK
    from game import expeditions as EX
    now = time.time()
    at = None if c.docked or c.transit else U.here(c, now, **_extras(db, c, now))
    out = {**_head(c), "notes": notes, "probes": J.probes(c), "scan": round(U.scan_strength(c), 2),
           "chance": round(U.scan_chance(c), 2), "in_space": not c.docked and not c.transit,
           "wormhole": bool(U.in_wormhole(c)), "at": _site(c, at, now, c.site) if at else None, "game": _game_view(c),
           "exp": _exp_view(c), "event": None, "contact": None, "dig": None, "pinned": U.pinned(c),
           "hunts": [{"relic": h["relic"], "system": SYSTEMS[h["system"]]["name"], "here": h["system"] == c.location}
                     for h in RH.active(c)], "sites": []}
    if out["in_space"]:
        out["sites"] = [_site(c, x, now, c.site) for x in U.sites(c, now, **_extras(db, c, now))
                        if x["kind"] in EXPLORE and x["id"] != c.site and not U.cleared(c, x, now)]
    if not at:
        return out
    k = at["kind"]
    if k == "unknown":
        s = UK.find_here(c, at["unk"]["id"], now)
        if s:
            title, tier, _, scene, choices = UK.EVENTS[s["event"]]
            out["event"] = {"id": s["id"], "title": title, "scene": scene, "tier": UK.TIERS[tier]["label"],
                            "band": s["band"], "choices": [{"key": k2, "label": l, "emoji": e} for k2, l, e in choices]}
    elif k == "contact":
        x = PIR.find_here(c, at["contact"]["id"], now)
        if x:
            title, scene = PIR.SCENES[x["kind"]]
            out["contact"] = {"id": x["id"], "title": title, "name": x["name"], "scene": scene,
                              "high": x["band"] == "high",
                              "choices": [{"key": k2, "label": l, "emoji": e} for k2, (l, e) in PIR.CHOICES.items()]}
    elif k == "relic_hunt":
        h = RH.find(c, at["hunt"])
        d = (h or {}).get("dig")
        out["dig"] = {"hunt": at["hunt"], "relic": h["relic"] if h else "", "who": h["who"] if h else "",
                      "started": bool(d)}
        if d:
            out["dig"].update(progress=d["progress"], target=d["target"], integrity=max(0, d["integrity"]),
                              reading=DIG_TEXT.get(d["reading"], d["reading"]), log=d.get("log", []))
    elif k in ("derelict", "planet"):
        thing = at.get("derelict") or at.get("call")
        out["at"]["explored"] = bool(thing and EX.done(c, thing["id"]) and not EX.run(c))
    elif k == "wreck":
        out["at"]["items"] = [f"{n} {COMMODITIES[i]['name']}" for i, n in at["wreck"]["items"].items()
                              if i in COMMODITIES]
    elif k == "relic":
        out["at"]["done"] = bool(U.cleared(c, at, now))
    elif k == "signature":
        out["at"]["sig"] = at["sig"]["id"]
        out["at"]["eol"] = bool(at.get("eol"))
    return out


def _here(c, db):
    now = time.time()
    return U.here(c, now, **_extras(db, c, now))


def _hold(c, ok_msg):
    """After anything that can bring pirates (or a fight from an event): keep the fight for the ⚔️ Fight page."""
    ok, msg = ok_msg
    held = U.hold_ambush(c) if c.ambush else None
    return ok, "\n".join(x for x in (msg, held) if x)


def _scan(c, b, db):
    found, msg = U.scan(c, time.time(), random.Random())
    return found != [] or msg.startswith("📡"), msg


def _game_start(kind):
    def run(c, b, db):
        from game import minigames as G
        site = _here(c, db)
        if not site:
            return False, "Warp to a site first."
        if c.game and c.game["site"] == c.site:
            return True, "Back at it."
        now = time.time()
        return (G.start_hack(c, site, now, random.Random()) if kind == "hack"
                else G.start_mine(c, site, random.Random()))
    return run


def _game_move(kind):
    def run(c, b, db):
        from game import minigames as G
        if not c.game or c.game["type"] != kind:
            return False, "That game is over."
        over, msg = (G.hack if kind == "hack" else G.mine)(c, _int(b.get("cell"), -1), random.Random())
        if over:
            return _hold(c, (True, msg))
        return True, ""
    return run


def _game_end(c, b, db):
    from game import minigames as G
    if not c.game:
        return False, "You're not playing anything."
    return _hold(c, (True, G.finish(c).strip() or "You warp off."))


def _loot(c, b, db):
    site = _here(c, db)
    if not site or site["kind"] != "wreck":
        return False, "The wreck is gone."
    ok, msg, left = U.loot_wreck(c, site["wreck"])
    if ok:
        db.set_wreck_items(site["wreck"]["id"], left)
        if not left:
            c.site = None
    return _hold(c, (ok, msg))


def _exp(fn):
    """A step inside a derelict or a planet: falling there wakes you in your clone (like in Discord)."""
    def run(c, b, db):
        from game import expeditions as EX
        if fn == "start":
            if EX.run(c):
                return True, "Back inside."
            site = _here(c, db)
            if not site or site["kind"] not in ("derelict", "planet"):
                return False, "Warp to a derelict or a planet first."
            return EX.start(c, site, time.time())
        if not EX.run(c):
            return False, "You're not inside anything."
        if fn == "go":
            ok, msg = EX.choose(c, _int(b.get("door"), -1))
        elif fn == "surv":
            ok, msg = EX.survivor(c, str(b.get("how") or ""))
        elif fn == "heal":
            ok, msg = EX.use_supply(c, str(b.get("item") or ""))
            if ok:
                EX.run(c)["log"] = [msg]
        else:
            ok, msg = EX.leave(c)
        e = EX.run(c)
        if e and e.get("over") == "dead":
            now = time.time()
            EX.died(c)
            lost, wreck = U.die(c, now, random.Random(), pos=db.clone_tower(c, now), on_foot=True)
            if wreck:
                db.add_wreck(wreck)
            return True, msg + "\n💀 **You fell inside.** Everything you were carrying is gone.\n" + U.death_note(c, lost)
        return ok, msg
    return run


def _choice(mod):
    def run(c, b, db):
        import importlib
        m = importlib.import_module(f"game.{mod}")
        ok, lines = m.play(c, _qid(b), str(b.get("choice") or ""), time.time(), random.Random())
        return _hold(c, (ok, "\n".join(x for x in lines if x)))
    return run


def _dig(c, b, db):
    from game import relichunt as RH
    hunt, how = _qid(b), str(b.get("how") or "")
    if c.site != f"relic:{hunt}":
        return False, "Warp to the relic first."
    if not how:
        return RH.start_dig(c, hunt)
    return RH.dig(c, hunt, how)


ACTIONS.update({
    "scan": _scan,
    "wh_enter": lambda c, b, db: U.enter_wormhole(c, _qid(b), time.time()),
    "hack_go": _game_start("hack"), "mine_go": _game_start("mine"),
    "hk": _game_move("hack"), "mn": _game_move("mine"), "game_end": _game_end,
    "loot": _loot,
    "exp_start": _exp("start"), "exp_go": _exp("go"), "exp_surv": _exp("surv"), "exp_heal": _exp("heal"),
    "exp_leave": _exp("leave"),
    "unk_do": _choice("unknown"), "pir_do": _choice("piracy"),
    "rdig": _dig,
})
FLY.update({"scan", "wh_enter", "hack_go", "mine_go", "exp_start", "unk_do", "pir_do", "loot", "rdig"})


# ================================================================ 🧑 Pilot: gear, outfitter, clone bay, party, characters
def _stat_text(stats: dict) -> str:
    from game.shop_art import stat_text
    return stat_text(stats or {})


def _gear_row(c, i: str, shop: bool = False) -> dict:
    from game.data import ITEMS
    from game.shop_art import item_text, tab_of
    it = ITEMS[i]
    row = {"id": i, "name": it["name"], "slot": it["slot"], "tab": tab_of(i), "text": item_text(i),
           "desc": it.get("description", ""), "worn": c.equipped.get(it["slot"]) == i, "owned": i in c.gear,
           "sell": c.sell_price(i) if i in c.gear else None, "color": it.get("color", [180, 180, 200])}
    if shop:
        row.update(price=it.get("price"), crafted=bool(it.get("crafted")), rare=bool(it.get("wardrobe")),
                   carry=c.supplies.get(i, 0) if it["slot"] == "supply" else None)
    return row


def pilot(db, c, notes: str | None) -> dict:
    """The 🧑 Pilot page: your gear, the Outfitter, the cloning bay, your party and your characters."""
    from cogs import station as S
    from cogs.menu import MAX_CHARACTERS
    from game import party as PARTY
    from game.character import INSURANCE, MAX_SUPPLY
    from game.data import CLASSES, ITEMS, SHOP_TABS, SLOTS
    from game.shop_art import tab_items
    now = time.time()
    out = {**_head(c), "notes": notes}
    # 🎒 gear
    out["slots"] = [{"slot": s, "item": _gear_row(c, c.equipped[s]) if c.equipped.get(s) in ITEMS else None}
                    for s in SLOTS]
    out["gear"] = [_gear_row(c, i) for i in c.gear if i in ITEMS]
    out["supplies"] = [{"id": k, "name": ITEMS[k]["name"], "n": n, "text": ITEMS[k].get("effect_text", "")}
                       for k, n in c.supplies.items() if k in ITEMS and n]
    out["stats"] = _stat_text(c.stats())
    out["gear_bonus"] = _stat_text(c.gear_bonus())
    # 🛒 the Outfitter
    out["outfitter"] = bool(c.docked and U.has_service(c, "outfit"))
    out["max_supply"] = MAX_SUPPLY
    out["shop"] = [{"tab": t, "items": [_gear_row(c, i, shop=True) for i in tab_items(c, t)]} for t in SHOP_TABS]
    # 🧬 the cloning bay
    cl = c.clone
    near = None if U.in_wormhole(c) else U.nearest_clone(c)
    out["clone"] = {
        "here": bool(c.docked and U.has_service(c, "clone")),
        "where": (f"your tower's clone bay ({cl['pos']['system']})" if cl.get("pos") else
                  (STATIONS.get(cl.get("station")) or STATIONS["port_calder"])["name"]),
        "is_here": bool(c.docked and cl.get("station") == c.docked and not cl.get("pos")),
        "insured": c.insured, "at_risk": c.at_risk(), "sp": c.sp,
        "policies": [{"i": i, "cover": cover, "cost": S.insurance_price(c, cost)} for i, (cover, cost) in
                     enumerate(INSURANCE)],
        "near": {"name": near[0]["name"], "id": near[0]["id"], "system": SYSTEMS[near[0]["system"]]["name"],
                 "jumps": len(near[1])} if near else None,
        "covenant": (U.station(c) or {}).get("owner") == "covenant"}
    # 👥 the party
    p = PARTY.party_of(c.user_id, now)
    out["invites"] = [{"id": lid, "name": (db.get(lid).name if db.get(lid) else "Someone"),
                       "risky": [SYSTEMS[s]["name"] for s in PARTY.risky_systems(c, db.get(lid).location)]
                       if db.get(lid) else []} for lid in PARTY.invites_for(c.user_id, now)]
    party = None
    if p:
        leader = db.get(p["leader"])
        members = []
        for uid in p["members"]:
            m = db.get(uid)
            where = "no character"
            if m:
                where = ("flying" if m.transit else U.system(m)["name"]) + (
                    " · with the leader" if leader and uid != leader.user_id and m.location == leader.location
                    and not m.transit else "")
            members.append({"id": str(uid), "name": m.name if m else str(uid), "level": m.level if m else 0,
                            "leader": uid == p["leader"], "me": uid == c.user_id, "where": where})
        party = {"leader": leader.name if leader else "?", "lead": p["leader"] == c.user_id, "members": members,
                 "invited": [(db.get(u).name if db.get(u) else str(u)) for u in p["invites"]],
                 "room": len(p["members"]) + len(p["invites"]) < PARTY.MAX,
                 "can_fly": bool(leader and p["leader"] != c.user_id and c.location != leader.location
                                 and not c.transit)}
    out["party"], out["party_max"], out["idle_minutes"] = party, PARTY.MAX, PARTY.IDLE_MINUTES
    in_party = {u for u in (p["members"] if p else [])} | set(p["invites"] if p else [])
    out["players"] = [{"id": str(uid), "name": name, "level": lv, "seen": at}
                      for uid, name, lv, at in (db.roster() if hasattr(db, "roster") else [])
                      if uid != c.user_id and uid not in in_party][:40]
    # 👤 your characters
    others = db.benched(c.user_id) if hasattr(db, "benched") else []
    out["characters"] = {"me": {"name": c.name, "level": c.level, "class": c.class_info["name"],
                                "emoji": c.class_info["emoji"], "where": U.system(c)["name"]},
                         "others": [{"id": o["id"], "name": o["name"], "level": o["level"],
                                     "class": CLASSES.get(o["cls"], {}).get("name", o["cls"]),
                                     "emoji": CLASSES.get(o["cls"], {}).get("emoji", "❔")} for o in others],
                         "max": MAX_CHARACTERS}
    from game.data import ABILITIES
    from game.describe import KIND_ICON, ability_text
    out["prio"] = {"custom": bool(c.priority), "order": [
        {"id": a, "name": ABILITIES[a]["name"], "icon": KIND_ICON.get(ABILITIES[a]["kind"], "✨"),
         "text": ability_text(a)} for a in c.ability_order()]}
    out["duels"] = duels(db, BOT[0], c.user_id) if BOT else []
    out["can_fly"] = bool(c.flags.get("rustwing") and U.active_ship(c))
    return out


BOT: list = []  # the running bot, set by the web server (pages are built without it)


def _prio_move(c, b, db):
    from cogs.priority import move
    where = str(b.get("where") or "")
    if where not in ("top", "up", "down") or not move(c, str(b.get("id") or ""), where):
        return False, "Can't move that."
    return True, ""


def _prio_auto(c, b, db):
    c.priority = []
    return True, "🤖 Back to **smart auto**: the game picks the best ability each turn."


# ================================================================ ✨ making a character on the website
NAME_MIN, NAME_MAX = 2, 20  # the same limits as the Discord name pop-up


def create_info(db, user_id: int) -> dict:
    """The starting classes and how many characters you can still make."""
    from cogs.menu import MAX_CHARACTERS
    count = db.character_count(user_id)
    return {"count": count, "max": MAX_CHARACTERS, "has": db.get(user_id) is not None,
            "min": NAME_MIN, "maxlen": NAME_MAX,
            "classes": [{"id": k, "name": v["name"], "emoji": v["emoji"], "role": v.get("role", ""),
                         "desc": v.get("description", ""), "color": v.get("color"),
                         "base": {s: v["base"].get(s, 0) for s in ("hp", "str", "mag", "def", "spd", "crit")}}
                        for k, v in CLASSES.items() if v.get("starter")],
            "advanced": [f"{v['emoji']} {v['name']}" for v in CLASSES.values() if not v.get("starter")]}


def create_character(db, bot, user_id: int, cls, name) -> dict:
    """✨ A new character, like the Discord name pop-up: benches the one you're playing."""
    from cogs.menu import MAX_CHARACTERS
    from game.character import Character
    cls, name = str(cls or ""), " ".join(str(name or "").split())
    if cls not in CLASSES or not CLASSES[cls].get("starter"):
        return {"ok": False, "message": "Pick a starting class."}
    if not NAME_MIN <= len(name) <= NAME_MAX:
        return {"ok": False, "message": f"Names are {NAME_MIN} to {NAME_MAX} characters."}
    if db.character_count(user_id) >= MAX_CHARACTERS:
        return {"ok": False, "message": f"You already have {MAX_CHARACTERS} characters."}
    cog = bot.get_cog("BattleCog") if bot is not None else None
    if cog and user_id in cog.busy:
        return {"ok": False, "message": "Finish your fight first."}
    db.bench(user_id)
    c = Character.new(user_id, name, cls)
    db.save(c)
    return {"ok": True, "message": f"🚀 **{c.name}** the {c.class_info['name']} is ready. Missions on foot pay **SP** "
                                   f"for the 🧠 Skill board; ship fights pay **LP** for the 🚀 License board "
                                   f"(you start with {c.ap} LP). 📖 Juno's story starts on the Quests page."}


def _outfit(fn):
    def run(c, b, db):
        from game.data import ITEMS
        item = str(b.get("item") or "")
        if item not in ITEMS:
            return False, "Unknown item."
        return fn(c, item)
    return run


def _shop_buy(c, item):
    if not (c.docked and U.has_service(c, "outfit")):
        return False, "Dock at a station with an 🛒 Outfitter to buy gear."
    return c.buy(item)


def _party(kind):
    def run(c, b, db):
        import random as R
        from game import party as PARTY
        now = time.time()
        other = _int(b.get("id"), 0)
        if kind == "invite":
            if not db.get(other):
                return False, "They don't have a character yet."
            ok, msg = PARTY.invite(c.user_id, other, now)
            return ok, (f"Invited **{db.get(other).name}**. {msg}" if ok else msg)
        if kind == "accept":
            leader = db.get(other)
            if not leader or c.user_id not in PARTY._parties().get(other, {}).get("invites", {}):
                return False, "That invite isn't for you, or has expired."
            ok, msg = PARTY.accept(c.user_id, other, now)
            if ok:
                fly_ok, fly = PARTY.fly_to(c, leader, now, R.Random())
                msg += " " + (fly if fly_ok else f"Autopilot: {fly}")
            return ok, msg
        if kind == "decline":
            return PARTY.decline(c.user_id, other)
        if kind == "leave":
            return PARTY.leave(c.user_id, now)
        if kind == "kick":
            return PARTY.kick(c.user_id, other, now)
        if kind == "disband":
            return PARTY.disband(c.user_id)
        lid = PARTY.leader_of(c.user_id, now)
        leader = db.get(lid) if lid else None
        if not leader:
            return False, "You're not in a party."
        return PARTY.fly_to(c, leader, now, R.Random())
    return run


def _clone_act(kind):
    def run(c, b, db):
        from cogs import station as S
        from game.character import INSURANCE
        if not (c.docked and U.has_service(c, "clone")):
            return False, "There's no cloning bay here."
        if kind == "move":
            return c.move_clone(c.docked)
        i = _int(b.get("i"), -1)
        if not 0 <= i < len(INSURANCE):
            return False, "Pick a policy."
        cover, cost = INSURANCE[i]
        return c.buy_insurance(cover, S.insurance_price(c, cost))
    return run


ACTIONS.update({
    "gear_equip": _outfit(lambda c, i: c.equip(i)),
    "gear_unequip": _outfit(lambda c, i: c.unequip(__import__("game.data", fromlist=["ITEMS"]).ITEMS[i]["slot"])),
    "gear_sell": _outfit(lambda c, i: c.sell(i)),
    "gear_buy": _outfit(_shop_buy),
    "clone_move": _clone_act("move"), "clone_insure": _clone_act("insure"),
    "party_invite": _party("invite"), "party_accept": _party("accept"), "party_decline": _party("decline"),
    "party_leave": _party("leave"), "party_kick": _party("kick"), "party_disband": _party("disband"),
    "party_fly": _party("fly"),
})
FLY.update({"party_accept", "party_fly"})


def switch_character(db, bot, user_id: int, slot) -> dict:
    """👤 Play as another of your characters (benches the current one). Not mid-fight, like in Discord."""
    cog = bot.get_cog("BattleCog") if bot is not None else None
    if cog and user_id in cog.busy:
        return {"ok": False, "message": "You can't switch characters in the middle of a fight."}
    slot_id = _int(slot, -1)
    if slot_id < 0 or not db.switch_to(user_id, slot_id):
        return {"ok": False, "message": "That character is gone."}
    c = db.get(user_id)
    return {"ok": True, "message": f"👥 Now playing **{c.name}**."}


async def ping_invite(db, bot, user_id: int, target) -> None:
    """A party invite sent from the website: tell them in Discord too, where they last played."""
    import discord
    target = _int(target, 0)
    channel_id = (getattr(bot, "play_channel", {}) or {}).get(target) if bot is not None else None
    channel = bot.get_channel(channel_id) if channel_id else None
    me = db.get(user_id)
    if not channel or not me:
        return
    from cogs.common import NavButton, nav_view
    view = nav_view(NavButton("party_accept", str(user_id), label="Accept", emoji="✅",
                              style=discord.ButtonStyle.success),
                    NavButton("party_decline", str(user_id), label="Decline", emoji="✖️"))
    view.timeout = None
    try:
        await channel.send(f"📨 <@{target}>, **{me.name}** invites you to their party. Accept and your autopilot "
                           f"flies you to them (they're in **{U.system(me)['name']}**).", view=view,
                           allowed_mentions=discord.AllowedMentions(users=[discord.Object(target)]))
    except discord.HTTPException:
        pass


# ================================================================ ⚔️ duels from the website
def duels(db, bot, user_id: int) -> list[dict]:
    """Open practice-duel challenges you sent or received."""
    cog = bot.get_cog("DuelCog") if bot is not None else None
    out = []
    for v in (cog.open_for(user_id) if cog else []):
        mine = v.challenger.id == user_id
        other = db.get(v.target.id if mine else v.challenger.id)
        out.append({"id": str(v.target.id if mine else v.challenger.id), "name": other.name if other else "?",
                    "mine": mine, "mode": v.mode, "expires": v.expires})
    return out


async def duel_send(db, bot, user_id: int, target, mode: str) -> dict:
    cog = bot.get_cog("DuelCog") if bot is not None else None
    if not cog:
        return {"ok": False, "message": "Duels need the bot running."}
    target = _int(target, 0)
    mode = "ship" if mode == "ship" else "foot"
    chans = getattr(bot, "play_channel", {}) or {}
    channel = bot.get_channel(chans.get(user_id) or chans.get(target) or 0)
    if channel is None:
        return {"ok": False, "message": "The challenge is posted in Discord: press 🎮 **Play** there once first, so "
                                        "the bot knows your channel."}
    try:
        me = bot.get_user(user_id) or await bot.fetch_user(user_id)
        them = bot.get_user(target) or await bot.fetch_user(target)
    except Exception:  # noqa: BLE001 - an unknown id
        return {"ok": False, "message": "Couldn't find that player."}
    ok, msg = await cog.challenge(channel, me, them, mode)
    return {"ok": ok, "message": f"⚔️ Challenge sent to **{db.get(target).name}**: it's posted in Discord too."
            if ok else msg}


async def duel_answer(bot, user_id: int, other, accept: bool) -> dict:
    cog = bot.get_cog("DuelCog") if bot is not None else None
    if not cog:
        return {"ok": False, "message": "Duels need the bot running."}
    ok, msg = await cog.answer(user_id, _int(other, 0), accept)
    return {"ok": ok, "message": msg}


# ================================================================ 🏰 running your structure from the website
def _tower_here(db, c, now: float) -> dict | None:
    """Your structure where you are: at its moon in space, or docked inside it. Settled up to now."""
    from game import pos as POS
    if not U.in_wormhole(c) or not hasattr(db, "towers"):
        return None
    for t in db.towers(c.location):
        if t["owner"] == c.user_id and (c.site == f"moon:{t['moon']}" or c.docked == POS.station_id(t)):
            POS.settle(t, now)
            db.save_tower(t)
            return t
    return None


def structure(db, c, notes: str | None) -> dict:
    """The controls for the structure you're at (or the moon you could anchor one on)."""
    from game import pos as POS
    from game import raids as R
    from game.character import POS_CLONE_COST
    now = time.time()
    out = {**_head(c), "notes": notes, "here": None, "anchor": None}
    t = _tower_here(db, c, now)
    if not t:
        if U.in_wormhole(c) and c.site and c.site.startswith("moon:") and not c.docked:
            moon = _int(c.site[5:], -1)
            taken = any(x["moon"] == moon for x in db.towers(c.location))
            out["anchor"] = {"moon": moon + 1, "taken": taken, "kits": [
                {"kind": k, "name": s["name"], "have": c.cargo.get(s["kit"], 0), "kit": COMMODITIES[s["kit"]]["name"]}
                for k, s in POS.SIZES.items()]}
        return out
    s = POS.size(t)
    have = POS.addons(t)
    stock = lambda item: c.cargo.get(item, 0) or (c.stash.get(c.docked, {}).get(item, 0) if c.docked else 0)
    fit = [{"id": a, "name": i["name"], "emoji": i["emoji"], "desc": i["desc"]} for a, i in POS.ADDONS.items()
           if a not in have and not (i["big"] and not s["dock"]) and stock(i["item"]) and len(have) < s["slots"]]
    defs = []
    for kind, table, slots, field in (("def", R.DEFENSES, s["defense"], "defenses"), ("rig", R.RIGS, s["rigs"], "rigs")):
        if len(t.get(field, [])) < slots:
            defs += [{"what": "fit", "kind": kind, "key": k, "name": i["name"], "emoji": i["emoji"], "desc": i["desc"]}
                     for k, i in table.items() if stock(i["item"])]
        defs += [{"what": "rm", "kind": kind, "key": k, "name": table[k]["name"], "emoji": "➖",
                  "desc": "Goes into the structure hangar" if kind == "def" else "Destroys the rig"}
                 for k in dict.fromkeys(t.get(field, []))]
    gen = POS.generated(t, now) if POS.has(t, "generator") else None
    out["here"] = {
        "id": t["id"], "name": POS.name(t), "kind": s["name"], "online": POS.online(t), "dock": s["dock"],
        "public": bool(t.get("public")), "fuel": round(t["fuel"]), "rate": POS.fuel_rate(t),
        "until": POS.fuel_until(t) if POS.online(t) else None, "fuel_aboard": c.cargo.get(POS.FUEL, 0),
        "addons": [{"id": a, "name": POS.ADDONS[a]["name"], "emoji": POS.ADDONS[a]["emoji"]} for a in have],
        "slots": s["slots"], "fit": fit, "defs": defs, "def_lines": [l for l in __import__(
            "cogs.wspace", fromlist=["defense_lines"]).defense_lines(t)],
        "hangar": [{"id": i, "name": COMMODITIES[i]["name"], "n": n} for i, n in t["hangar"].items() if i in COMMODITIES],
        "hangar_used": round(POS.hangar_volume(t)), "hangar_max": POS.hangar_m3(t), "hold": bool(c.cargo),
        "clone_bay": POS.has(t, "clone_bay"), "clone_here": (c.clone.get("pos") or {}).get("id") == t["id"],
        "clone_cost": POS_CLONE_COST,
        "generator": (None if not POS.has(t, "generator") else
                      {"ready": not gen and POS.online(t), "to": J_label(gen["b"]) if gen else None,
                       "opens": gen["start"] if gen else None, "closes": gen["end"] if gen else None,
                       "kinds": [{"k": k, "name": v} for k, v in POS.GEN_KINDS.items()],
                       "gas": POS.GEN_GAS_COST, "gas_name": COMMODITIES[POS.GEN_GAS]["name"], "fuel": POS.GEN_FUEL}),
        "raid": t.get("raid", {}).get("state") or "calm", "docked_inside": c.docked == POS.station_id(t),
        "raid_ready": R.can_start(t), "fight": _raid_view(t)}
    return out


def _raid_view(t: dict) -> dict | None:
    """🛡️ The raid defense you're in the middle of (or None)."""
    from game import raids as R
    f = t.get("fight")
    if not f:
        return None
    st = R.stats(t)
    cost = {"fire": R.CAP_FIRE * st["batteries"], "overload": R.CAP_OVERLOAD * st["batteries"],
            "boost": R.CAP_BOOST * max(1, st["generators"]), "harden": R.CAP_HARDEN, "recharge": 0}
    acts = []
    for key, (emoji, label, _) in R.ACTIONS.items():
        off = (key in ("fire", "overload") and not st["batteries"]) or (key == "boost" and not st["generators"]) \
            or (key == "overload" and f["heat"]) or f["cap"] < cost[key]
        acts.append({"id": key, "emoji": emoji, "label": label, "cap": cost[key], "off": bool(off)})
    return {**{k: f[k] for k in ("turn", "wave", "waves", "enemy_hp", "enemy_max", "dmg", "shield", "shield_max",
                                 "hull", "hull_max", "cap", "cap_max", "regen", "heat", "log", "over")},
            "next": None if f["over"] else R.INTENT_TEXT[f["intent"]], "acts": acts,
            "ammo": t["hangar"].get(R.AMMO_GAS, 0), "boost_gas": t["hangar"].get(R.BOOST_GAS, 0),
            "ammo_name": COMMODITIES[R.AMMO_GAS]["name"], "boost_name": COMMODITIES[R.BOOST_GAS]["name"]}


def _raid_start(db, c, t, b):
    from game import pos as POS
    from game import raids as R
    if t.get("fight"):
        return True, "Back to the fight."
    if not R.can_start(t):
        return False, "No raid to fight here."
    if not POS.online(t):
        return False, "Out of fuel: the defenses have no power."
    r = t["raid"]
    r["tries"] = r.get("tries", 0) + 1
    t["fight"] = R.new_fight(t, r["plan"], f"{t['id']}:{r['n']}:{r['tries']}")
    return True, "🛡️ **Raid defense!** Pick your move each turn."


def _raid_act(db, c, t, b):
    from game import raids as R
    if not t.get("fight"):
        return False, "That fight is over."
    act = str(b.get("move") or "")
    f = R.step(t, t["fight"], act if act in R.ACTIONS else "recharge")
    if not f["over"]:
        return True, ""
    was = t["raid"]["state"]
    R.finish(t, f, time.time())
    if f["over"] == "won":
        return True, "🏆 **Raid beaten.** The structure is safe" + (" and back online." if was == "reinforced" else ".")
    return True, ("🔥 **The structure is reinforced.** Add-ons and services are offline until you beat the raid. "
                  "Restock gas, check your fit and try again before time runs out." if was == "warned" else
                  "🔥 Still reinforced. Restock gas, check your fit, and try again before time runs out.")


def J_label(sys_id: str) -> str:
    from game import jspace as J
    return J.label(sys_id)


def _tower_act(fn):
    def run(c, b, db):
        now = time.time()
        t = _tower_here(db, c, now)
        if not t:
            return False, "Warp to your structure first."
        ok, msg = fn(db, c, t, b)
        if ok and t.get("id"):
            db.save_tower(t)
        return ok, msg
    return run


def _anchor(c, b, db):
    from game import pos as POS
    moon = _int(c.site[5:], -1) if c.site and c.site.startswith("moon:") else -1
    taken = any(t["moon"] == moon for t in db.towers(c.location)) if hasattr(db, "towers") else False
    ok, msg, t = POS.anchor(c, moon, time.time(), taken, str(b.get("kind") or "outpost"))
    if ok:
        db.add_tower(t)
    return ok, msg


def _pack(db, c, t, b):
    from game import pos as POS
    sid = POS.station_id(t)
    if POS.size(t)["dock"] and (c.store.get(sid) or c.stash.get(sid) or any(s.get("at") == sid for s in c.ships)):
        return False, "Take your own things out of this station's storage first (ships, parts and goods)."
    if c.docked == sid:
        return False, "Undock first: you can't pack up a station you're sitting in."
    busy = POS.size(t)["dock"] and db.docked_or_stored_at(sid, exclude=c.user_id)
    ok, msg = POS.unanchor(c, t, someone_docked=busy)
    if ok:
        db.delete_tower(t["id"])
        t.pop("id")
    return ok, msg


def _pos_def(db, c, t, b):
    from game import raids as R
    if t.get("fight"):
        return False, "Not in the middle of a fight: finish it first."
    kind, key = str(b.get("kind") or ""), str(b.get("key") or "")
    return R.fit(c, t, kind, key) if b.get("what") == "fit" else R.unfit(t, kind, key)


def _pos_addon(db, c, t, b):
    from game import pos as POS
    a = str(b.get("addon") or "")
    if b.get("what") == "gen":
        return POS.generate(t, a, time.time())
    return POS.fit_addon(c, t, a) if b.get("what") == "fit" else POS.remove_addon(t, a)


def _P():
    from game import pos as POS
    return POS


ACTIONS.update({
    "pos_anchor": _anchor,
    "pos_fuel": _tower_act(lambda db, c, t, b: _P().add_fuel(c, t)),
    "pos_store": _tower_act(lambda db, c, t, b: _P().store_all(c, t)),
    "pos_take": _tower_act(lambda db, c, t, b: _P().take(c, t, _item(b.get("item")) or None)),
    "pos_clone": _tower_act(lambda db, c, t, b: _P().clone_here(
        c, t, t["id"], __import__("game.character", fromlist=["POS_CLONE_COST"]).POS_CLONE_COST)),
    "pos_public": _tower_act(lambda db, c, t, b: _P().set_public(t, bool(b.get("public")))),
    "pos_rename": _tower_act(lambda db, c, t, b: _P().rename(t, str(b.get("name") or "")[:40])),
    "pos_addon": _tower_act(_pos_addon),
    "pos_def": _tower_act(_pos_def),
    "pos_pack": _tower_act(_pack),
    "raid_start": _tower_act(_raid_start),
    "prio_move": _prio_move,
    "juno_read": _juno_read,
    "prio_auto": _prio_auto,
    "raid_act": _tower_act(_raid_act),
})


def alerts(db, uid: int, bot=None) -> dict:
    """🔔 What the website's alert check needs: a trip, finished industry jobs, party invites, duel challenges, pirates.
    The page compares it with what it saw last time and tells you what changed."""
    from game import party as PARTY
    c = db.get(uid)
    if not c:
        return {"none": True}
    now = time.time()
    t = c.transit
    to = None
    if t:
        from game.data import STATIONS
        to = t.get("name") or (STATIONS[t["station"]]["name"] if t.get("station") else SYSTEMS_[(t["path"] or [t["from"]])[-1]]["name"])
    duels = 0
    cog = bot.get_cog("DuelCog") if bot is not None else None
    if cog is not None and hasattr(cog, "open_for"):
        duels = sum(1 for v in cog.open_for(uid) if v.target.id == uid)
    return {"now": now, "transit": to, "where": (STATIONS_.get(c.docked, {}).get("name") if c.docked else None)
            or SYSTEMS_.get(c.location, {}).get("name", "space"),
            "jobs": [{"id": f"{j.get('bp')}:{int(j['done_at'])}", "name": U.product_name(j["bp"]),
                      "kind": j.get("kind") or ("research" if j.get("research") else "build"), "done": int(j["done_at"])}
                     for j in c.jobs],
            "invites": [(db.get(lid).name if db.get(lid) else "Someone") for lid in PARTY.invites_for(uid, now)],
            "duels": duels, "pinned": bool(U.pinned(c))}


# ================================================================ 🌍 planetary colonies
def colonies(db, c, notes: str | None) -> dict:
    """The 🌍 Colonies page: the planet you're at (claim it) and every colony you run."""
    from game import planets as PL
    now = time.time()
    p = PL.at_planet(c, now)
    here = None
    if p:
        t = PL.TYPES[p["type"]]
        here = {"id": p["id"], "name": p["name"], "type": t["name"], "emoji": t["emoji"],
                "raw": [COMMODITIES[r]["name"] for r in t["raw"]], "product": COMMODITIES[t["product"]]["name"],
                "danger": PL.danger(c.location), "danger_label": PL.danger_label(c.location),
                "rate": PL.RATE * PL.danger(c.location), "cost": PL.claim_cost(c.location),
                "mine": p["id"] in PL.colonies(c),
                "stations": [{"id": st["id"], "name": st["name"]} for st in PL.stations_in(c.location)]}
    mine = [PL.summary(c, pid, now) for pid in PL.colonies(c)]
    return {**_head(c), "notes": notes, "now": now, "here": here, "colonies": mine, "max": PL.max_colonies(c),
            "rules": {"rate": PL.RATE, "max_ext": PL.MAX_EXTRACTORS, "days": PL.PROGRAM_HOURS // 24},
            "planets": [{"id": x["id"], "name": x["name"], "mine": x["planet"] in PL.colonies(c),
                         "here": x["id"] == c.site, "secs": U.warp_seconds(c, c.site, x["id"]) if U.active_ship(c) else None}
                        for x in (PL.sites_here(c.location, c) if not c.docked and not c.transit and c.location in SYSTEMS_ else [])]}


def _col_ext(c, b, db):
    from game import planets as PL
    pid = str(b.get("colony") or "")
    col = PL.colonies(c).get(pid)
    i = b.get("index")
    if not col or not isinstance(i, int) or not 0 <= i < len(col["ext"]):
        return False, "No such extractor."
    return PL.set_extractor(c, pid, i, 1 - col["ext"][i])


def _col(fn_name):
    def run(c, b, db):
        from game import planets as PL
        return getattr(PL, fn_name)(c, str(b.get("colony") or ""))
    return run


def _pl_claim(c, b, db):
    from game import planets as PL
    return PL.claim(c, str(b.get("station") or ""))


def _col_station(c, b, db):
    from game import planets as PL
    return PL.set_station(c, str(b.get("colony") or ""), str(b.get("station") or ""))


ACTIONS.update({
    "pl_claim": _pl_claim,
    "col_ext": _col_ext,
    "col_restart": _col("restart"),
    "col_buyx": _col("buy_extractor"),
    "col_plant": _col("buy_plant"),
    "col_drop": _col("abandon"),
    "col_station": _col_station,
})


# ================================================================ 🤖 auto & daily: sorties, the daily check-in, remote selling
def auto(db, c, notes: str | None) -> dict:
    from game import daily as D
    from game import sorties as SO
    now = time.time()
    s = SO.current(c)
    sortie = None
    if s:
        k = SO.KINDS[s["kind"]]
        sortie = {"kind": s["kind"], "emoji": k["emoji"], "name": k["name"], "ship": s["ship"], "hours": s["hours"],
                  "station": STATIONS[s["station"]]["name"], "here": c.docked == s["station"],
                  "start": s["start"], "end": SO.finishes(c), "ready": SO.ready(c, now)}
    kinds = []
    can_send = bool(c.docked and U.active_ship(c) and not s)
    for k, info in SO.KINDS.items():
        rates, why = SO.plan(c, k) if can_send else (None, "")
        kinds.append({"id": k, "emoji": info["emoji"], "name": info["name"], "what": info["what"],
                      "pays": _plain(SO.describe(c, k).split(":", 1)[1]) if rates else None, "why": why or None})
    cr, sp = D.bonus(c, now)
    return {**_head(c), "notes": notes, "now": now,
            "daily": {"claimed": D.claimed_today(c, now), "streak": D.streak(c, now), "cr": cr, "sp": sp,
                      "jobs": sum(1 for j in c.jobs if j["done_at"] <= now)},
            "sortie": sortie, "can_send": can_send, "ship_name": (U.active_ship(c) or {}).get("name"),
            "docked": STATIONS[c.docked]["name"] if c.docked else None,
            "kinds": kinds, "hours": list(SO.HOURS), "fee": U.REMOTE_FEE,
            "far": [{"station": st, "station_name": STATIONS[st]["name"], "item": i, "name": COMMODITIES[i]["name"],
                     "n": n} for st, i, n in sorted(U.remote_goods(c), key=lambda x: -x[2])]}


def _plain(text: str) -> str:
    return text.replace("**", "").strip().rstrip(".")


def _sortie_send(c, b, db):
    from game import sorties as SO
    h = b.get("hours")
    return SO.send(c, str(b.get("kind") or ""), h if isinstance(h, int) else 0, time.time())


def _sortie_collect(recall: bool):
    def run(c, b, db):
        from game import sorties as SO
        return SO.collect(c, time.time(), recall=recall)
    return run


def _daily(c, b, db):
    from game import daily as D
    return D.checkin(c, time.time())


def _rsell(c, b, db):
    return U.sell_remote(c, str(b.get("station") or ""), _item(b.get("item")), _qty(b.get("qty")) or 10 ** 9,
                         time.time(), db.book)


ACTIONS.update({
    "sortie_send": _sortie_send,
    "sortie_get": _sortie_collect(False),
    "sortie_recall": _sortie_collect(True),
    "daily": _daily,
    "rsell": _rsell,
})


# ================================================================ 📋 everything you own, at every station
def assets(db, c, notes: str | None) -> dict:
    from game.data import ITEMS
    ship = U.active_ship(c)
    names = lambda d, t: [{"id": k, "name": t[k]["name"], "n": n} for k, n in sorted(d.items(), key=lambda kv: -kv[1])]  # noqa: E731
    rows = []
    for p in U.assets(c):
        rows.append({"station": p["station"], "name": p["name"], "system": p["system"], "jumps": p["jumps"],
                     "here": p["station"] == c.docked, "value": p["value"],
                     "goods": names(p["goods"], COMMODITIES), "parts": names(p["parts"], PARTS),
                     "gear": names(p["gear"], ITEMS),
                     "ships": [{"name": s["name"], "cls": HULLS[s["hull"]]["class"]} for s in p["ships"]]})
    return {**_head(c), "notes": notes, "rows": rows,
            "active": {"name": ship["name"], "cls": HULLS[ship["hull"]]["class"],
                       "where": STATIONS[c.docked]["name"] if c.docked else U.system(c)["name"],
                       "hold": names({k: n for k, n in c.cargo.items() if n > 0 and k in COMMODITIES}, COMMODITIES)}
            if ship else None}


ACTIONS.update({"freight_take": _freight("take"), "freight_drop": _freight("drop")})  # 🚚 the Market page's Freight tab
