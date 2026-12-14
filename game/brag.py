"""📣 Rare-drop shout-outs: when someone finds something special (a Tech II, Tech III or exotic blueprint, a
marauder or titan plan, a blueprint original of a good tier, a Tech II module, a rare piece of gear, a hacking
jackpot), a line goes into PENDING. cogs/brag.py posts them to the server's loot channel (/set_loot_channel)."""
PENDING: list[tuple[int, str, str]] = []  # (user id, pilot name, what they found)


def brag(c, text: str) -> None:
    PENDING.append((c.user_id, c.name, text))


def drain() -> list[tuple[int, str, str]]:
    out = PENDING[:]
    PENDING.clear()
    return out


def cool_blueprint(bp_id: str, kind: str) -> bool:
    """Worth telling everyone about: Tech II and up, exotic and rare-gear plans, capital ships, good originals."""
    from .data import BLUEPRINTS
    from . import universe as U
    bp = BLUEPRINTS[bp_id]
    tier = U.bp_tier(bp_id)
    return bool(bp.get("invented_from") or bp.get("drop_only") or tier >= 4 or (kind == "bpo" and tier >= 3))
