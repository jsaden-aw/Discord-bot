"""👕 The wardrobe: rare clothing (head, hands, feet) found by winning fights on foot.

Every pilot in a won fight on foot rolls once: BP_CHANCE for a blueprint copy (build the piece in 🏭 Industry,
as often as its runs allow) and, rarer, PIECE_CHANCE for the piece itself. Better pieces need tougher enemies:
a piece's tier is the enemy level it can drop from (TIER_LEVEL). The pieces and their blueprints are written by
tools/gen_wardrobe.py into data/wardrobe.json."""
import random

from .data import BLUEPRINTS, ITEMS

BP_CHANCE = 0.01  # per pilot per won fight on foot
PIECE_CHANCE = 0.004  # the piece itself: rarer still
TIER_LEVEL = {1: 1, 2: 10, 3: 20, 4: 30}  # tier -> lowest enemy level it drops from
BP_RUNS = (2, 5)


def pool(level: float) -> list[str]:
    """Rare pieces that can drop at this enemy level, best tier weighted highest."""
    return [i for i, it in ITEMS.items() if it.get("wardrobe") and TIER_LEVEL[it["wardrobe"]] <= level]


def _pick(level: float, rng: random.Random) -> str | None:
    found = pool(level)
    if not found:
        return None
    return rng.choices(found, weights=[ITEMS[i]["wardrobe"] for i in found])[0]


def roll(c, level: float, rng: random.Random) -> str:
    """One won fight on foot: maybe a blueprint, maybe a piece. Returns a line for the player ("" for nothing)."""
    from . import universe as U
    out = []
    if rng.random() < BP_CHANCE:
        piece = _pick(level, rng)
        if piece:
            out.append("👕 " + U.grant_blueprint(c, (f"bp_{piece}", "bpc", rng.randint(*BP_RUNS))))
    if rng.random() < PIECE_CHANCE:
        piece = _pick(level, rng)
        if piece:
            out.append(give(c, piece))
    return "\n".join(out)


def give(c, piece: str) -> str:
    """A dropped piece: into your gear, or a spare into this station's storage (sell it on the 🏪 Exchange)."""
    from . import universe as U
    it = ITEMS[piece]
    from .brag import brag
    brag(c, f"found rare gear on a body: **{it['name']}** ({it['slot']})")
    if piece not in c.gear:
        c.gear.append(piece)
        return (f"👕🌟 **Rare find: {it['name']}!** It's in 🎒 **My Gear**: equip it on your {it['slot']} "
                "(Outfitter → My Gear).")
    if c.docked:
        U.store_add(c, c.docked, piece, 1)
        return (f"👕🌟 **Rare find: another {it['name']}!** You already have one: the spare is stored here, ready to "
                "sell on the 🏪 Exchange.")
    c.gold += it.get("base_price") or it["price"]
    return f"👕🌟 **Rare find: another {it['name']}!** You already have one, so you sold it for {it['price']:,} Cr."


def check() -> list[str]:
    """Broken references (the tests want none)."""
    bad = []
    for i, it in ITEMS.items():
        if it.get("wardrobe") and f"bp_{i}" not in BLUEPRINTS:
            bad.append(f"{i}: no blueprint")
    return bad
