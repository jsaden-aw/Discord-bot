"""Playing from the browser: the 🏠 Station, 📈 Market and 🔧 Fitting pages.

Every action runs the same game function the Discord buttons do (game/universe.py), so the rules, prices and checks
are identical; this module only turns a character into page data and a request into a call.
"""
import time
from types import SimpleNamespace

from game import universe as U
from game.data import ABILITIES, COMMODITIES, FACTIONS, HULLS, PARTS
from game.professions import prof

SLOTS = ("high", "mid", "low")
CAT_ORDER = ("equipment", "trade", "mineral", "ore", "moon", "salvage")
CAT_NAMES = {"equipment": "Equipment", "trade": "Trade goods", "mineral": "Minerals", "ore": "Ore and gas",
             "moon": "Moon materials", "salvage": "Salvage"}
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
    return {"name": c.name, "level": c.level, "gold": c.gold, "sp": c.sp, "lp": c.ap, "pp": c.pp,
            "system": s["name"] if s else "Unknown", "sec": round(s["sec"], 1) if s else None,
            "sec_label": U.sec_label(s["sec"]) if s else "", "docked": bool(c.docked),
            "station": st["name"] if st else None,
            "owner": FACTIONS[st["owner"]]["name"] if st and st.get("owner") in FACTIONS else None,
            "ship": _ship_summary(c, ship), "locked": _lock(c),
            "cargo_used": round(U.cargo_volume(c), 1) if ship else 0, "cargo_cap": U.cargo_capacity(c) if ship else 0}


# ================================================================ pages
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
        "insurance": ({"premium": premium, "payout": payout, "covered": U.insured(ship, now)}
                      if ship and c.docked and premium else None),
        "story": [line.replace("**", "") for line in Q.banner(c, 3)],
        "news": [n.replace("**", "") for n in news],
    }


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
                "hold": c.cargo.get(item, 0), "here": hangar.get(item, 0), "news": item in news})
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
    return out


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
}


def act(db, user_id: int, body: dict) -> dict:
    """Run one action for this pilot and save. Returns {ok, message} (message in Discord markdown)."""
    name = str(body.get("do") or "")
    fn = ACTIONS.get(name)
    if not fn:
        return {"ok": False, "message": "Unknown action."}
    c, notes = load(db, user_id)
    if not c:
        return {"ok": False, "message": "No character found."}
    lock = _lock(c)
    if lock:
        return {"ok": False, "message": lock}
    if name in ("buy_goods", "sell_goods") and not _item(body.get("item")):
        return {"ok": False, "message": "Unknown item."}
    if name in ("buy_part", "fit", "unfit") and not _part_id(body.get("part")):
        return {"ok": False, "message": "Unknown part."}
    ok, msg = fn(c, body, db)
    story = None
    if ok:
        from game import quests as Q  # 📖 e.g. a hand-in that needed these goods
        story = Q.auto(c)
        db.save(c)
    return {"ok": ok, "message": "\n".join(x for x in (notes, msg, story) if x)}
