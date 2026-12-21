"""The Reach's commodity markets.

A system's price for an item ("mid") is:

    base × regional × drift × events × pressure

- regional: what a system exports is a little cheap there, what it imports a little dear (±10%, not more).
- drift: three slow waves (about 6 hours, 2 days and a week) with their own phase for every system and item,
  so prices wander and different routes open and close over time.
- events: news on the Reach Newswire. Every few hours something happens somewhere (a refinery fire, a plague
  scare, a convoy dumping cargo) and one item's price in one system spikes or crashes for a day or two.
  Rumors show up a few hours before an event starts.
- pressure: players move prices. Dumping a big haul drops the price (and buying a lot raises it); the effect
  fades with a half-life of a few hours. Big hauls have to be split across markets or time.

You buy instantly at the ask (mid + SPREAD) and sell instantly at the bid (mid − SPREAD), minus sales tax. Or
you trade like a station trader: place a buy order under the market or a sell order over it (a broker fee up
front) and NPC traders fill it over time. The closer your price to the best one, the faster it fills.

Everything is deterministic for a given time (no dice), so it can be tested and every player sees one market.
"""
import hashlib
import math
import random

from .data import COMMODITIES, STATIONS, SYSTEMS

EXPORT_MOD, IMPORT_MOD = 0.9, 1.12
SPREAD = 0.06  # instant buys pay mid +6%, instant sells get mid −6%
SALES_TAX = 0.04
BROKER_FEE = 0.015  # paid up front on an order's full value
MARKET_DEPTH = 1_500_000  # credits of goods traded at once that move a price by a factor of e (150k Cr ≈ 10%)
PRESSURE_HALF_LIFE = 6 * 3600
FLOW_CR = 5000  # credits of NPC trade per hour, per item, per market: how fast orders at the best price fill
ORDER_STEP = 900  # orders are settled in 15-minute steps
ORDER_MAX_DAYS = 14
MAX_ORDERS = 5
EVENT_SLOT = 6 * 3600  # one news event starts somewhere in every slot
EVENT_RAMP_IN, EVENT_RAMP_OUT = 3 * 3600, 6 * 3600
RUMOR_AHEAD = 4 * 3600
TRADED = ("ore", "mineral", "trade", "salvage", "moon", "equipment", "planet")  # freight crates aren't traded
BUYABLE = ("trade", "mineral", "equipment")  # instant buys; anything traded can be bought with a buy order
WAVES = ((9 * 3600, 0.03), (41 * 3600, 0.06), (7 * 86400, 0.06))  # (period, amplitude)


def npc_sells(item: str) -> bool:
    """Whether station markets sell this (instant buys, and NPC sellers filling buy orders). Colony goods only come
    from players' planets: NPCs buy them but never sell them."""
    info = COMMODITIES[item]
    return info["cat"] in BUYABLE and not info.get("colony")


def traded(item: str) -> bool:
    return COMMODITIES.get(item, {}).get("cat") in TRADED


def _unit(*key) -> float:
    """A steady pseudo-random number in [0, 1) for this key."""
    h = hashlib.sha256(":".join(map(str, key)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2 ** 32


def regional(system_id: str, item: str) -> float:
    s = SYSTEMS[system_id]
    return EXPORT_MOD if item in s["exports"] else IMPORT_MOD if item in s["imports"] else 1.0


def drift(system_id: str, item: str, t: float) -> float:
    return 1 + sum(a * math.sin(2 * math.pi * (t / p + _unit("wave", p, system_id, item))) for p, a in WAVES)


# ---------------------------------------------------------------- news events
SHORTAGE = [
    "{sys}: a refinery fire cuts local {item} supply",
    "{sys} stations report a run on {item}",
    "Fleet requisition order empties {sys}'s {item} stocks",
    "Shipping lane closure leaves {sys} short of {item}",
    "{sys} colony boom: {item} buyers queue at the docks",
]
GLUT = [
    "A freighter convoy dumps {item} on the {sys} market",
    "Record {item} haul floods {sys}",
    "Bankrupt trading house liquidates its {item} in {sys}",
    "{sys} warehouses overflow with unsold {item}",
]


def _event(slot: int) -> dict:
    rng = random.Random(f"market-event:{slot}")
    items = sorted(i for i in COMMODITIES if traded(i))
    item = rng.choice(items)
    sid = rng.choice(sorted(SYSTEMS))
    shortage = rng.random() < 0.6
    mult = rng.uniform(1.35, 1.9) if shortage else rng.uniform(0.5, 0.75)
    start = slot * EVENT_SLOT + rng.uniform(0, EVENT_SLOT)
    end = start + rng.uniform(18, 54) * 3600
    text = rng.choice(SHORTAGE if shortage else GLUT).format(sys=SYSTEMS[sid]["name"], item=COMMODITIES[item]["name"])
    return {"id": slot, "kind": "shortage" if shortage else "glut", "item": item, "system": sid, "mult": mult,
            "start": start, "end": end, "headline": text}


def events(t: float, rumors: bool = False) -> list[dict]:
    """News events active at time t (and, with rumors=True, ones starting within RUMOR_AHEAD)."""
    out = []
    first = int((t - 54 * 3600) // EVENT_SLOT) - 1
    for slot in range(first, int((t + RUMOR_AHEAD) // EVENT_SLOT) + 1):
        e = _event(slot)
        if e["start"] <= t < e["end"] or (rumors and t < e["start"] <= t + RUMOR_AHEAD):
            out.append(e)
    return out


def event_mod(system_id: str, item: str, t: float) -> float:
    mod = 1.0
    for e in events(t):
        if e["system"] == system_id and e["item"] == item:
            ramp = max(0.0, min(1.0, (t - e["start"]) / EVENT_RAMP_IN, (e["end"] - t) / EVENT_RAMP_OUT))
            mod *= 1 + (e["mult"] - 1) * ramp
    return mod


# ---------------------------------------------------------------- player pressure
class MemoryBook:
    """Price pressure from player trades, kept in memory (the bot keeps it in the database: game/db.py)."""

    def __init__(self):
        self.rows: dict[tuple[str, str], tuple[float, float]] = {}

    def get(self, system_id: str, item: str, now: float) -> float:
        value, at = self.rows.get((system_id, item), (0.0, now))
        return decay(value, now - at)

    def add(self, system_id: str, item: str, delta: float, now: float) -> None:
        self.rows[(system_id, item)] = (self.get(system_id, item, now) + delta, now)


def decay(value: float, seconds: float) -> float:
    return value * 0.5 ** (max(0.0, seconds) / PRESSURE_HALF_LIFE)


def pressure_delta(value_cr: float) -> float:
    return value_cr / MARKET_DEPTH


# ---------------------------------------------------------------- prices
def mid(system_id: str, item: str, t: float, pressure: float = 0.0) -> float:
    return (COMMODITIES[item]["price"] * regional(system_id, item) * drift(system_id, item, t)
            * event_mod(system_id, item, t) * math.exp(pressure))


def ask(system_id: str, item: str, t: float, pressure: float = 0.0) -> float:
    return mid(system_id, item, t, pressure) * (1 + SPREAD)


def bid(system_id: str, item: str, t: float, pressure: float = 0.0) -> float:
    return mid(system_id, item, t, pressure) * (1 - SPREAD)


def trend(system_id: str, item: str, t: float, hours: float = 6) -> float:
    """Where the price is heading over the next few hours, as a fraction (+0.05 = 5% up). Ignores news."""
    return drift(system_id, item, t + hours * 3600) / drift(system_id, item, t) - 1


def flow(item: str) -> float:
    """Units an hour that NPC traders move for an order at the best price."""
    return FLOW_CR / COMMODITIES[item]["price"]


def fill_rate(side: str, price: float, system_id: str, item: str, t: float) -> float:
    """Units an hour that fill for an order at this price right now."""
    if side == "buy":
        best = bid(system_id, item, t)
        gap = (best - price) / best  # how far under the best bid you are
    else:
        best = ask(system_id, item, t)
        gap = (price - best) / best  # how far over the best ask you are
    return flow(item) * min(3.0, math.exp(-gap / 0.02))


def eta_hours(side: str, price: float, system_id: str, item: str, qty: int, t: float) -> float:
    rate = fill_rate(side, price, system_id, item, t)
    return qty / rate if rate > 0 else float("inf")


def preset_price(side: str, code: int, system_id: str, item: str, t: float) -> float:
    """The order price for one of the order screen's presets.
    buy: 0 = match the best bid, 1 = outbid by 1%, 2 = 3% under, 3 = 7% under.
    sell: 0 = match the best ask, 1 = undercut by 1%, 2 = 3% over, 3 = 7% over."""
    if side == "buy":
        return bid(system_id, item, t) * (1, 1.01, 0.97, 0.93)[code]
    return ask(system_id, item, t) * (1, 0.99, 1.03, 1.07)[code]


def settle(order: dict, now: float, tax: float) -> tuple[int, float]:
    """Fill an order from its last check up to now. Returns (units filled, credits paid out for sell fills)."""
    start = max(order["checked"], now - ORDER_MAX_DAYS * 86400)
    t = start
    units = order.get("frac", 0.0)
    while t < now and units < order["qty"]:
        step = min(ORDER_STEP, now - t)
        units += fill_rate(order["side"], order["price"], order["system"], order["item"], t) * step / 3600
        t += step
    filled = min(order["qty"], int(units))
    order["frac"] = min(units - filled, 1.0)
    order["qty"] -= filled
    order["checked"] = now
    paid = filled * order["price"] * (1 - tax) if order["side"] == "sell" else 0.0
    return filled, paid


def station_of(order: dict) -> dict:
    return STATIONS[order["station"]]
