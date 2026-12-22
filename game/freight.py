"""🚚 Freight contracts: haul sealed containers from one station's market to another, for pay.

Every station with a market posts a Freight board, the same for every pilot, refreshed every BOARD_HOURS. There is
nothing to buy: you load the containers, put up collateral, and fly them to the destination before the deadline. The
contract pays out (with the collateral back) as soon as you dock there with the containers aboard.

Contracts come in four sizes, so every hull has work: parcels fit anything, heavy freight needs a freighter. Pay is
volume x jumps x a per-m³ rate (cheaper per m³ for bigger loads), times the route's danger: x2 if it passes through
low-sec, x3 through null-sec. Lose the ship and the containers go with it: the contract fails at its deadline and
the collateral is kept. You can hold MAX_ACTIVE contracts at once, so pick up several going the same way.
"""
import random

from . import universe as U
from .data import COMMODITIES, STATIONS, SYSTEMS

ITEM = "freight_containers"
BOARD_HOURS = 4
MAX_ACTIVE = 3
DEADLINE_HOURS = 24
MAX_JUMPS = 6
COLLATERAL = 1.5  # collateral is this many times the pay
PP = {"parcel": 1, "load": 1, "bulk": 2, "heavy": 3}  # PP job units for finishing one
PROF = "navigation"  # hauling is Navigation work (it took over the old Lantern Line courier runs)
# size: (emoji, name, min m³, max m³, Cr per m³ per jump, how many on each board)
SIZES = {
    "parcel": ("📦", "Parcel", 200, 400, 5.0, 2),  # always fits a starter hold
    "load": ("🚚", "Load", 1500, 2500, 2.5, 2),
    "bulk": ("🚛", "Bulk freight", 6000, 8000, 1.2, 1),
    "heavy": ("🏗️", "Heavy freight", 20000, 40000, 0.8, 1),
}


def _markets() -> list[str]:
    return sorted(s for s, v in STATIONS.items() if "market" in v["services"] and v["system"] in SYSTEMS)


def danger(path: list[str], start: str) -> int:
    """x1 if the route stays in high-sec, x2 if any of it is low-sec, x3 if any of it is null-sec."""
    worst = min(SYSTEMS[s].get("sec", 0) for s in [start] + path)
    return 1 if worst >= 0.5 else 2 if worst > 0 else 3


def board_slot(now: float) -> int:
    return int(now // (BOARD_HOURS * 3600))


def offers(station_id: str, now: float) -> list[dict]:
    """This station's Freight board right now (the same for everyone until it refreshes)."""
    st = STATIONS.get(station_id)
    if not st or "market" not in st["services"] or st["system"] not in SYSTEMS:
        return []
    slot = board_slot(now)
    rng = random.Random(f"freight:{station_id}:{slot}")
    dests = []
    for d in _markets():
        ds = STATIONS[d]["system"]
        if ds == st["system"]:
            continue
        path = U.route(st["system"], ds)
        if path and 1 <= len(path) <= MAX_JUMPS:
            dests.append((d, path))
    if not dests:
        return []
    out = []
    for size, (emoji, name, lo, hi, rate, n) in SIZES.items():
        for i in range(n):
            dest, path = rng.choices(dests, weights=[1 / len(p) for _, p in dests])[0]  # nearer runs are commoner
            vol = int(rng.randint(lo, hi) // 50 * 50)
            jumps = len(path)
            mult = danger(path, st["system"])
            pay = int(round((500 + vol * jumps * rate) * mult * rng.uniform(0.9, 1.1), -1))
            out.append({"id": f"fr-{station_id}-{slot}-{size}{i}", "size": size, "emoji": emoji, "name": name,
                        "from": station_id, "to": dest, "vol": vol, "jumps": jumps, "danger": mult, "pay": pay,
                        "collateral": int(round(pay * COLLATERAL, -2)), "pp": PP[size]})
    return out


def active(c) -> list[dict]:
    return c.flags.setdefault("freight", [])


def taken(c, cid: str) -> bool:
    return cid in c.flags.get("freight_done", {}) or any(x["id"] == cid for x in active(c))


def _aboard(c) -> int:
    return c.cargo.get(ITEM, 0)


def accept(c, cid: str, now: float) -> tuple[bool, str]:
    if not c.docked:
        return False, "Dock at a station with a market to take freight."
    job = next((j for j in offers(c.docked, now) if j["id"] == cid), None)
    if not job:
        return False, "That contract is no longer on the board."
    if taken(c, cid):
        return False, "You've already taken that contract."
    if len(active(c)) >= MAX_ACTIVE:
        return False, f"You can carry {MAX_ACTIVE} freight contracts at once."
    if not U.active_ship(c):
        return False, "You need a ship to haul freight."
    if U.cargo_free(c) < job["vol"]:
        return False, f"This needs **{job['vol']:,} m³** of free hold; you have {int(U.cargo_free(c)):,} m³."
    if c.gold < job["collateral"]:
        return False, f"The shipper wants **{job['collateral']:,} Cr** collateral (refunded on delivery)."
    c.gold -= job["collateral"]
    U.add_cargo(c, ITEM, job["vol"])
    job = dict(job, accepted=now, expires=now + DEADLINE_HOURS * 3600)
    active(c).append(job)
    done = c.flags.setdefault("freight_done", {})
    done[cid] = now + 2 * BOARD_HOURS * 3600
    for k in [k for k, t in done.items() if t < now]:
        del done[k]
    return True, (f"{job['emoji']} Loaded **{job['vol']:,} m³** of freight for **{STATIONS[job['to']]['name']}** "
                  f"({job['jumps']} jump{'s' if job['jumps'] != 1 else ''}). Pays **{job['pay']:,} Cr** on delivery, "
                  f"plus your {job['collateral']:,} Cr collateral back. Due <t:{int(job['expires'])}:R>.")


def deliver_here(c, now: float) -> list[str]:
    """Docked at a contract's destination with its containers aboard: it pays out. Returns a line per contract."""
    from .professions import earn_pp
    out = []
    for job in [j for j in active(c) if j["to"] == c.docked and j["expires"] > now]:
        if _aboard(c) < job["vol"]:
            continue
        U.take_cargo(c, ITEM, job["vol"])
        active(c).remove(job)
        c.gold += job["pay"] + job["collateral"]
        out.append(f"{job['emoji']} **Freight delivered** to {STATIONS[job['to']]['name']}: **+{job['pay']:,} Cr** "
                   f"(and {job['collateral']:,} Cr collateral back)." + earn_pp(c, PROF, job["pp"]))
    return out


def expire(c, now: float) -> list[str]:
    """Contracts past their deadline fail: the shipper keeps the collateral and recalls the containers."""
    out = []
    for job in [j for j in active(c) if j["expires"] <= now]:
        active(c).remove(job)
        U.take_cargo(c, ITEM, min(job["vol"], _aboard(c)))
        out.append(f"⌛ Your freight for {STATIONS[job['to']]['name']} ran out of time: the shipper keeps the "
                   f"{job['collateral']:,} Cr collateral.")
    return out


def abandon(c, cid: str) -> tuple[bool, str]:
    job = next((j for j in active(c) if j["id"] == cid), None)
    if not job:
        return False, "You don't have that contract."
    active(c).remove(job)
    U.take_cargo(c, ITEM, min(job["vol"], _aboard(c)))
    return True, f"Dropped the freight for {STATIONS[job['to']]['name']}. The shipper keeps your {job['collateral']:,} Cr collateral."


def settle(c, now: float) -> list[str]:
    """Run on every screen load: pay out deliveries where you're docked, then fail anything past its deadline."""
    if not c.flags.get("freight"):
        return []
    return (deliver_here(c, now) if c.docked else []) + expire(c, now)


def line(job: dict, c=None) -> str:
    """One line for a board offer or a contract you hold."""
    fits = "" if c is None or "accepted" in job or U.cargo_free(c) >= job["vol"] else " · ⚠️ too big for your hold"
    risk = {1: "high-sec", 2: "⚠️ through low-sec ×2", 3: "☠️ through null-sec ×3"}[job["danger"]]
    return (f"{job['emoji']} **{job['name']}** · {job['vol']:,} m³ → **{STATIONS[job['to']]['name']}** "
            f"({job['jumps']} jump{'s' if job['jumps'] != 1 else ''}, {risk}) · pays **{job['pay']:,} Cr** · "
            f"🔒 {job['collateral']:,} collateral{fits}")
