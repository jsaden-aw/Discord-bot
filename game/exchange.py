"""🏪 The Exchange: the player market for things you make or find.

List anything you own at a station at your own price: ship parts, gear and clothing (stored or carried), supplies,
blueprints, parked ships, and goods (ore, minerals, salvage, colony goods, kits, fuel) from the hangar or your hold. Other
pilots docked anywhere in the same region see the listing and can buy it; what they buy goes into their storage at
the station where it was listed (fly there to pick it up). NPC buyers also take listed goods, slowly: they pay
around what a crafted one is worth (data.CRAFT_VALUE × its build cost), buy faster when you undercut that, and not
at all above NPC_MAX × it. They never buy blueprints: those only sell to players.

Credits from sales wait on the listing until the seller opens the Exchange. Listing costs a fee up front; sales pay
a tax. Listings run LIST_DAYS days; whatever's left then goes back into the seller's storage at that station.

Everything is settled lazily (when someone in the region opens the Exchange), in whole hours, with steady
pseudo-random numbers, so it doesn't matter who looks or when.
"""
import hashlib
import math

from .data import BLUEPRINTS, COMMODITIES, CRAFT_VALUE, HULLS, ITEMS, PARTS, STATIONS, build_cost

REGIONS = {
    "concord_core": ("Concord Core", ("halcyon", "aurel", "teshra", "verity", "kessra")),
    "vashti_expanse": ("Vashti Expanse", ("rosemark", "vashti_prime", "lantern", "freeholm", "vashti_reach")),
    "ashen_marches": ("Ashen Marches", ("cinderhold", "pyre", "ashfall", "vigil", "morrows_rest")),
    "frontier": ("The Frontier", ("brightwater", "hollow_spire", "redline", "saltmarch", "dead_meridian",
                                  "grave_drift", "obsidian_gulf")),
}
SYSTEM_REGION = {s: r for r, (_, systems) in REGIONS.items() for s in systems}

LIST_FEE = 0.02  # of the listing's full value, paid up front (not refunded)
SALES_TAX = 0.05  # taken from every sale
LIST_DAYS = 30
MAX_LISTINGS = 10
NPC_MAX = 1.3  # NPC buyers pay up to this × an item's value
USED = 0.6  # value of things nobody crafts (shop gear, starter ships): this × their shop price
# NPC buyers per region per day, for listings at exactly the value (×2 at 0.7 of it, ×3 at 0.4 or under)
NPC_PER_DAY = {"supply": 8.0, "gear": 2.0, "upgrade": 2.0, "rig": 1.0, "hull": 0.5, "capital": 0.1}
PRICE_STEPS = (0.7, 0.85, 1.0, 1.15, 1.3, 1.6, 2.0, 3.0)  # list at these × the value


def region_of(station_id: str | None) -> str | None:
    st = STATIONS.get(station_id or "")
    return SYSTEM_REGION.get(st["system"]) if st else None


def region_name(region: str | None) -> str:
    return REGIONS[region][0] if region in REGIONS else "nowhere"


# ---------------------------------------------------------------- what things are and what they're worth
def thing_name(kind: str, item: str, data: dict | None = None) -> str:
    if kind == "bp":
        from .universe import bp_label
        return bp_label(data)
    if kind == "ship":
        return f"🛸 {data.get('name') or HULLS[item]['name']} ({HULLS[item]['class']})"
    if kind == "goods":
        return COMMODITIES[item]["name"]
    return (PARTS.get(item) or ITEMS.get(item) or {}).get("name", item)


def demand_class(kind: str, item: str) -> str | None:
    """Which NPC demand pool a thing is in (None: NPCs don't buy it)."""
    if kind in ("bp", "goods"):  # goods have the station market for NPCs: here they're for players
        return None
    if kind == "ship":
        return "capital" if HULLS[item].get("crafted") else "hull"
    if item in PARTS:
        return "rig" if PARTS[item]["type"] == "rig" else "upgrade"
    return "supply" if ITEMS[item]["slot"] == "supply" else "gear"


def value(kind: str, item: str, data: dict | None = None) -> int:
    """What one is worth: the price NPC buyers pay and the middle of the suggested listing prices."""
    if kind == "bp":
        bp = BLUEPRINTS[data["bp"]]
        research = 1 + 0.1 * (data.get("lvl") or 0)
        if data["kind"] == "bpo":
            return int(bp["price"] * 0.8 * research)
        from .universe import copy_runs
        return max(10, int(bp["price"] * 0.15 * research * (data.get("runs") or 1) / copy_runs(data["bp"])))
    if kind == "goods":
        return max(1, round(COMMODITIES[item]["price"]))
    table, ptype = (HULLS, "hull") if kind == "ship" else (PARTS, "part") if item in PARTS else (ITEMS, "item")
    cost = build_cost(ptype, item)
    if cost is not None:
        return max(1, round(cost * CRAFT_VALUE))
    return max(1, round((table[item].get("base_price") or table[item].get("price") or 0) * USED))


def npc_rate(ratio: float) -> float:
    """How keen NPC buyers are at price/value = ratio: 1 at the value, more below, 0 above NPC_MAX."""
    if ratio > NPC_MAX:
        return 0.0
    return min(3.0, (NPC_MAX - ratio) / (NPC_MAX - 1.0))


def _unit(*key) -> float:
    h = hashlib.sha256(":".join(map(str, key)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2 ** 32


# ---------------------------------------------------------------- listing, buying, settling
def carried(c, item: str) -> int:
    """Gear and supplies you carry that you could hand over (not what you're wearing)."""
    worn = sum(1 for v in c.equipped.values() if v == item)
    return max(0, c.gear.count(item) - worn) + int(c.supplies.get(item, 0))


def listable(c) -> list[tuple[str, str, int]]:
    """What you can list from this station: (code, name, how many). Codes: s-<item> (stored), k-<item> (carried),
    b-<uid> (blueprint), p-<ship index> (parked ship), g-<good> (hangar and hold)."""
    from . import universe as U
    if not c.docked:
        return []
    out = []
    for k, n in c.store.get(c.docked, {}).items():
        if n > 0 and (k in PARTS or k in ITEMS):
            out.append((f"s-{k}", thing_name("item", k), n))
    for k in dict.fromkeys(list(c.gear) + list(c.supplies)):
        n = carried(c, k) if k in ITEMS else 0
        if n > 0:
            out.append((f"k-{k}", thing_name("item", k) + " (carried)", n))
    for b in U.bps_here(c):
        if not U.bp_busy(c, b["uid"]):
            out.append((f"b-{b['uid']}", U.bp_label(b), 1))
    for i in U.ships_here(c):
        if i != c.active_ship:
            s = c.ships[i]
            out.append((f"p-{i}", thing_name("ship", s["hull"], s), 1))
    for k in dict.fromkeys(list(c.stash.get(c.docked, {})) + list(c.cargo)):
        n = U.mats_on_hand(c, k) if k in COMMODITIES and COMMODITIES[k]["cat"] != "freight" else 0  # never contract cargo
        if n > 0:
            out.append((f"g-{k}", thing_name("goods", k), n))
    return out


def describe(c, code: str) -> tuple[str, str, dict | None, int] | None:
    """(kind, item, data, how many you have here) for a listable code, or None."""
    from . import universe as U
    kind, _, key = code.partition("-")
    if not c.docked:
        return None
    if kind == "s" and (key in PARTS or key in ITEMS):
        n = c.store.get(c.docked, {}).get(key, 0)
        return ("item", key, None, n) if n > 0 else None
    if kind == "k" and key in ITEMS:
        n = carried(c, key)
        return ("item", key, None, n) if n > 0 else None
    if kind == "g" and key in COMMODITIES:
        n = U.mats_on_hand(c, key)
        return ("goods", key, None, n) if n > 0 else None
    if kind == "b":
        b = U.bp_get(c, key)
        if b and not U.bp_busy(c, b["uid"]):
            return "bp", b["bp"], b, 1
        return None
    if kind == "p" and key.isdigit():
        i = int(key)
        if i in U.ships_here(c) and i != c.active_ship:
            return "ship", c.ships[i]["hull"], c.ships[i], 1
    return None


def take_thing(c, code: str, qty: int) -> tuple[str, str, dict | None, int] | None:
    """Takes up to qty of a listable thing out of this station's storage: (kind, item, data, how many), or None."""
    from . import universe as U
    d = describe(c, code)
    if not d:
        return None
    kind, item, data, have = d
    qty = max(1, min(qty, have))
    src = code.partition("-")[0]
    if src == "k":  # carried: supplies first, then spare (unworn) gear
        n = qty
        from_supplies = min(n, int(c.supplies.get(item, 0)))
        if from_supplies:
            c.supplies[item] -= from_supplies
            if not c.supplies[item]:
                del c.supplies[item]
            n -= from_supplies
        for _ in range(n):
            c.gear.remove(item)
        return kind, item, None, qty
    if kind == "goods":
        U._use_mats(c, {item: qty})
        return kind, item, None, qty
    if kind == "item":
        U.store_take(c, c.docked, item, qty)
        return kind, item, None, qty
    if kind == "bp":
        c.bps.remove(data)
        return kind, item, {k: v for k, v in data.items() if k not in ("uid", "at")}, 1
    i = int(code.partition("-")[2])
    ship = c.ships.pop(i)
    if c.active_ship > i:
        c.active_ship -= 1
    return kind, item, {k: v for k, v in ship.items() if k != "at"}, 1


def create(db, c, code: str, qty: int, price: int, now: float) -> tuple[bool, str]:
    from . import universe as U
    if not c.docked or not U.has_service(c, "market"):
        return False, "Dock at a station with a market to list things."
    d = describe(c, code)
    if not d:
        return False, "That isn't in this station's storage any more."
    kind, item, data, have = d
    qty = max(1, min(qty, have))
    if price < 1:
        return False, "Pick a price."
    if len(db.listings_of(c.user_id)) >= MAX_LISTINGS:
        return False, f"You can have {MAX_LISTINGS} listings at once. Wait for some to sell or cancel one."
    fee = max(1, math.ceil(qty * price * LIST_FEE))
    if c.gold < fee:
        return False, f"Listing costs a {fee:,} Cr fee; you have {c.gold:,}."
    c.gold -= fee
    kind, item, data, qty = take_thing(c, code, qty)
    db.add_listing({"seller": c.user_id, "seller_name": c.name, "station": c.docked, "region": region_of(c.docked),
                    "kind": kind, "item": item, "data": data, "qty": qty, "price": int(price), "created": now,
                    "settled": now, "expires": now + LIST_DAYS * 86400})
    return True, (f"🏪 Listed **{qty:,}× {thing_name(kind, item, data)}** at **{price:,} Cr** each in "
                  f"{region_name(region_of(c.docked))} (fee {fee:,} Cr). Buyers anywhere in the region can buy it.")


def deliver(c, listing: dict, n: int) -> None:
    """Puts n of a listing into c's storage at the listing's station."""
    from . import universe as U
    st = listing["station"]
    if listing["kind"] == "item":
        U.store_add(c, st, listing["item"], n)
    elif listing["kind"] == "goods":
        hangar = c.stash.setdefault(st, {})
        hangar[listing["item"]] = hangar.get(listing["item"], 0) + n
    elif listing["kind"] == "bp":
        d = listing["data"]
        c.bps.append(U.new_bp(c, d["bp"], d["kind"], st, runs=d.get("runs"), lvl=d.get("lvl") or 0))
    else:
        c.ships.append(dict(listing["data"], at=st))


def buy(db, c, listing_id, qty: int, now: float) -> tuple[bool, str]:
    if not c.docked or not region_of(c.docked):
        return False, "Dock at a station to buy on the Exchange."
    listing = db.listing(listing_id)
    if listing:
        settle_region(db, listing["region"], now)
        listing = db.listing(listing_id)
    if not listing or listing["qty"] <= 0 or listing["expires"] <= now:
        return False, "That listing is gone: someone bought it first, or it expired."
    if listing["region"] != region_of(c.docked):
        return False, "You can only buy listings in the region you're docked in."
    if listing["seller"] == c.user_id:
        return False, "That's your own listing. Cancel it to take it back."
    n = max(1, min(qty, listing["qty"]))
    cost = n * listing["price"]
    if c.gold < cost:
        return False, f"That costs **{cost:,} Cr**; you have {c.gold:,}."
    c.gold -= cost
    listing["qty"] -= n
    listing["sold"] = listing.get("sold", 0) + n
    listing["earned"] = listing.get("earned", 0) + int(cost * (1 - SALES_TAX))
    db.save_listing(listing)
    deliver(c, listing, n)
    where = STATIONS[listing["station"]]["name"]
    here = " (here)" if listing["station"] == c.docked else ": fly there to use it"
    return True, (f"🏪 Bought **{n:,}× {thing_name(listing['kind'], listing['item'], listing['data'])}** for "
                  f"**{cost:,} Cr**. It's in your storage at **{where}**{here}.")


def settle_region(db, region: str | None, now: float) -> None:
    """Lets NPC buyers work through a region's listings, hour by hour, up to now."""
    if not region:
        return
    listings = db.listings(region)
    groups: dict[tuple, list[dict]] = {}
    for x in listings:
        cls = demand_class(x["kind"], x["item"])
        if cls:
            groups.setdefault((x["kind"], x["item"]), []).append(x)
    hour_now = int(now // 3600)
    for (kind, item), group in groups.items():
        val = value(kind, item)
        per_hour = NPC_PER_DAY[demand_class(kind, item)] / 24
        start = min(int(x["settled"] // 3600) + 1 for x in group)
        for h in range(max(start, hour_now - 24 * LIST_DAYS), hour_now + 1):
            t = h * 3600
            budget = per_hour * 3  # NPCs can't buy more than this in an hour, however cheap
            for x in sorted(group, key=lambda x: (x["price"], x["id"])):
                if x["qty"] <= 0 or t <= x["settled"] or t > x["expires"] or budget <= 0:
                    continue
                want = min(budget, per_hour * npc_rate(x["price"] / val))
                if want <= 0:
                    continue
                budget -= want
                x["frac"] = x.get("frac", 0.0) + want
                n = int(x["frac"]) + (1 if _unit(x["id"], h) < x["frac"] % 1 else 0)
                n = min(n, x["qty"])
                if n:
                    x["frac"] = max(0.0, x["frac"] - n)
                    x["qty"] -= n
                    x["sold"] = x.get("sold", 0) + n
                    x["npc"] = x.get("npc", 0) + n
                    x["earned"] = x.get("earned", 0) + int(n * x["price"] * (1 - SALES_TAX))
    for x in listings:
        x["settled"] = max(x["settled"], now)
        db.save_listing(x)


def collect(db, c, now: float) -> list[str]:
    """Pays the seller for what's sold, and takes back what expired (into storage where it was listed)."""
    notes = []
    for x in db.listings_of(c.user_id):
        settle_region(db, x["region"], now)
    for x in db.listings_of(c.user_id):
        name = thing_name(x["kind"], x["item"], x["data"])
        if x.get("earned"):
            c.gold += x["earned"]
            notes.append(f"💰 **{name}**: sold {x.get('sold', 0) - x.get('paid_for', 0):,} for **{x['earned']:,} Cr** "
                         f"after tax.")
            x["paid_for"] = x.get("sold", 0)
            x["earned"] = 0
        if x["qty"] > 0 and x["expires"] <= now:
            deliver(c, x, x["qty"])
            notes.append(f"⌛ Your listing of **{name}** expired: {x['qty']:,} went back into storage at "
                         f"{STATIONS[x['station']]['name']}.")
            x["qty"] = 0
        if x["qty"] <= 0:
            db.delete_listing(x["id"])
        else:
            db.save_listing(x)
    return notes


def cancel(db, c, listing_id, now: float) -> tuple[bool, str]:
    x = db.listing(listing_id)
    if not x or x["seller"] != c.user_id:
        return False, "That isn't one of your listings."
    settle_region(db, x["region"], now)
    notes = collect(db, c, now)  # pays what sold first
    x = db.listing(listing_id)
    if not x:
        return True, "\n".join(notes + ["It had already sold out."])
    deliver(c, x, x["qty"])
    db.delete_listing(x["id"])
    return True, "\n".join(notes + [f"Cancelled: {x['qty']:,}× {thing_name(x['kind'], x['item'], x['data'])} went "
                                    f"back into storage at {STATIONS[x['station']]['name']} (the fee isn't refunded)."])


def eta_text(x: dict) -> str:
    """Roughly how fast NPC buyers will take a listing, ignoring other sellers."""
    cls = demand_class(x["kind"], x["item"])
    if not cls:
        return "players only"
    rate = NPC_PER_DAY[cls] * npc_rate(x["price"] / value(x["kind"], x["item"]))
    if rate <= 0:
        return "too dear for NPC buyers: players only"
    days = x["qty"] / rate
    return f"NPC buyers clear it in about {days * 24:.0f} h" if days < 2 else f"NPC buyers clear it in about {days:.0f} days"
