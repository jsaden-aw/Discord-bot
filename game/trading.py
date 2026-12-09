"""🤝 Direct trades between two pilots docked at the same station.

A pilot offers one thing from this station's storage (parts, gear, supplies, a blueprint, a parked ship) or some
credits to another pilot docked here, at a price they type (0 = a gift). The offered thing is held while the offer
stands, so it can't be sold twice. The other pilot accepts (pays the price, and the thing goes into their storage
here) or declines. Both have to be docked at the station when the offer is made and when it's accepted. Offers
lapse after TRADE_HOURS; whatever was held goes back to the offering pilot's storage there. No fees, no tax.
"""
from . import exchange as X
from .data import STATIONS

TRADE_HOURS = 24
MAX_OFFERS = 5


def pilots_here(db, c) -> list:
    """Other pilots docked at your station."""
    if not c.docked:
        return []
    return [p for p in db.pilots_in(c.location, exclude=c.user_id) if p.docked == c.docked]


def thing_text(t: dict) -> str:
    if t["kind"] == "cr":
        return f"💰 {t['qty']:,} Cr"
    name = X.thing_name(t["kind"], t["item"], t["data"])
    return f"{t['qty']:,}× {name}" if t["qty"] > 1 else name


def offer_text(t: dict) -> str:
    return thing_text(t) + (f" for **{t['price']:,} Cr**" if t["price"] else " as a **gift**")


def make_offer(db, c, code: str, to_id: int, qty: int, price: int, now: float) -> tuple[bool, str]:
    if not c.docked:
        return False, "Dock at a station to trade."
    other = db.get(to_id)
    if not other or other.user_id == c.user_id or other.docked != c.docked:
        return False, "That pilot isn't docked at this station any more."
    if len([t for t in db.trades_of(c.user_id) if t["from_id"] == c.user_id]) >= MAX_OFFERS:
        return False, f"You can have {MAX_OFFERS} open offers. Cancel one first."
    if price < 0 or qty < 1:
        return False, "Quantity has to be at least 1 and the price 0 or more."
    if code == "cr":
        if c.gold < qty:
            return False, f"You only have {c.gold:,} Cr."
        c.gold -= qty
        kind, item, data, price = "cr", "credits", None, 0
    else:
        got = X.take_thing(c, code, qty)
        if not got:
            return False, "That isn't in this station's storage any more."
        kind, item, data, qty = got
    t = db.add_trade({"from_id": c.user_id, "from_name": c.name, "to_id": other.user_id, "to_name": other.name,
                      "station": c.docked, "kind": kind, "item": item, "data": data, "qty": qty, "price": int(price),
                      "created": now, "expires": now + TRADE_HOURS * 3600})
    return True, (f"🤝 Offered {offer_text(t)} to **{other.name}**. They'll see it on their 🤝 Trade screen while "
                  f"they're docked here (it lapses in {TRADE_HOURS} h).")


def _give(c, t: dict) -> None:
    """Hands a trade's thing to c, at the trade's station."""
    if t["kind"] == "cr":
        c.gold += t["qty"]
    else:
        X.deliver(c, dict(t, station=t["station"]), t["qty"])


def _return(db, c, t: dict) -> None:
    """Gives the held thing back to the offering pilot (c, if that's who's acting)."""
    owner = c if c.user_id == t["from_id"] else db.get(t["from_id"])
    if owner:
        _give(owner, t)
        if owner is not c:
            db.save(owner)
    db.delete_trade(t["id"])


def expire(db, c, now: float) -> list[str]:
    notes = []
    for t in db.trades_of(c.user_id):
        if t["expires"] <= now:
            _return(db, c, t)
            if t["from_id"] == c.user_id:
                notes.append(f"⌛ Your offer to {t['to_name']} lapsed: {thing_text(t)} went back to your storage at "
                              f"{STATIONS[t['station']]['name']}.")
    return notes


def accept(db, c, trade_id, now: float) -> tuple[bool, str]:
    t = db.trade(trade_id)
    if not t or t["to_id"] != c.user_id:
        return False, "That offer isn't there any more."
    if t["expires"] <= now:
        _return(db, c, t)
        return False, "That offer lapsed."
    if c.docked != t["station"]:
        return False, f"Dock at **{STATIONS[t['station']]['name']}** to accept it."
    seller = db.get(t["from_id"])
    if not seller or seller.docked != t["station"]:
        return False, f"**{t['from_name']}** has to be docked here too. Wait for them, or decline."
    if c.gold < t["price"]:
        return False, f"That costs **{t['price']:,} Cr**; you have {c.gold:,}."
    c.gold -= t["price"]
    seller.gold += t["price"]
    seller.flags["notice"] = (f"🤝 **{c.name}** accepted your offer: {offer_text(t)}."
                              + (f" +{t['price']:,} Cr." if t["price"] else ""))
    db.save(seller)
    _give(c, t)
    db.delete_trade(t["id"])
    return True, f"🤝 Deal: you got {thing_text(t)} from **{t['from_name']}**" + (
        f" for {t['price']:,} Cr." if t["price"] else ".") + (" It's in your storage here." if t["kind"] != "cr" else "")


def decline(db, c, trade_id) -> tuple[bool, str]:
    """The receiver declines, or the offering pilot cancels: the thing goes back to the offering pilot."""
    t = db.trade(trade_id)
    if not t or c.user_id not in (t["from_id"], t["to_id"]):
        return False, "That offer isn't there any more."
    _return(db, c, t)
    if c.user_id == t["from_id"]:
        return True, f"Cancelled your offer to {t['to_name']}: {thing_text(t)} is back in your storage."
    return True, f"Declined {t['from_name']}'s offer."
