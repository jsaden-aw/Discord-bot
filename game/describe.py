"""Plain-language descriptions of abilities and skill board nodes, built from the data files.

Used by the Combat priority screen (what each of your abilities does) and the skill board's node details.
"""
from .art import STAT_LABELS, stat_str
from .data import ABILITIES, STATUSES
from .skilltree import THIRD_LICENSE_SP, TREE

KIND_ICON = {"damage": "💥", "heal": "💚", "buff": "🛡️", "debuff": "☠️"}
STAT_NAME = {"str": "ATK", "mag": "TECH"}


def _stat(ab: dict) -> str:
    return STAT_NAME.get(ab.get("stat"), "attack stat")


def target_text(ab: dict) -> str:
    kind, target = ab["kind"], ab["target"]
    if target == "self":
        return "yourself"
    friendly = kind in ("heal", "buff")
    if target == "all":
        return "your whole squad" if friendly else "every enemy"
    return "one ally (the one who needs it most)" if friendly else "one enemy"


def status_text(sid: str, stacks: int = 1) -> str:
    st = STATUSES[sid]
    many = f" ×{stacks}" if stacks > 1 else ""
    turns = f"{st['rounds']} turn{'s' if st['rounds'] != 1 else ''}"
    return f"{st['emoji']} **{st['name']}{many}** ({st['desc'].rstrip('.')}; {turns})"


def _applies(specs: list[dict], ab: dict, default_on: str) -> list[str]:
    out = []
    for spec in specs:
        on = "on you" if spec.get("to") == "self" else default_on
        chance = f"{spec['chance']}% chance of " if spec.get("chance", 100) < 100 else ""
        strength = f", strength {round(spec['amount'] * 100)}% of your {_stat(ab)}" if spec.get("amount") else ""
        out.append(f"{chance}{status_text(spec['status'], spec.get('stacks', 1))} {on}{strength}")
    return out


def ability_text(a: str) -> str:
    """A few lines on what an ability does: who it hits, how hard, what it applies, combos, cooldown."""
    ab = ABILITIES[a]
    kind = ab["kind"]
    who = target_text(ab)
    lines = []
    power = ab.get("power")
    if kind == "damage" or (kind == "debuff" and power):
        lines.append(f"Hits {who} for **{round(power * 100)}%** of your {_stat(ab)}.")
    elif kind == "heal":
        lines.append(f"Heals {who} for **{round(power * 100)}%** of your {_stat(ab)}.")
    else:
        lines.append(f"Targets {who}.")
    if ab.get("pierce"):
        lines.append(f"Ignores {round(ab['pierce'] * 100)}% of the target's DEF.")
    if ab.get("cleanse"):
        lines.append(f"Removes up to {ab['cleanse']} debuff{'s' if ab['cleanse'] > 1 else ''}.")
    default_on = "on them" if ab["target"] != "self" else "on you"
    for line in _applies(ab.get("apply", []), ab, default_on):
        lines.append(f"Applies {line}.")
    for sid, spec in ab.get("vs", {}).items():
        what = "each debuff stack" if sid == "debuffs" else f"{STATUSES[sid]['emoji']} {STATUSES[sid]['name']}"
        if spec.get("per_stack"):
            bonus = f"+{round(spec['per_stack'] * 100)}% damage per stack of {what}" if sid != "debuffs" else \
                f"+{round(spec['per_stack'] * 100)}% damage for {what} on the target"
        else:
            bonus = f"×{spec.get('mult', 1):g} damage against {what}"
        extra = []
        if spec.get("consume"):
            extra.append("uses them up")
        if spec.get("stun_at"):
            extra.append(f"stuns at {spec['stun_at']}+ stacks")
        extra += [f"then applies {x}" for x in _applies(spec.get("apply", []), ab, "on them")]
        lines.append(f"**Combo:** {bonus}" + (f" ({'; '.join(extra)})" if extra else "") + ".")
    cd = ab.get("cooldown", 0)
    lines.append(f"Cooldown: **{cd}** of your turns." if cd else "No cooldown.")
    return " ".join(lines)


def ability_block(a: str) -> str:
    ab = ABILITIES[a]
    return f"{KIND_ICON.get(ab['kind'], '✨')} **{ab['name']}** · {ab['kind']}\n{ability_text(a)}"


NODE_KIND = {"stat": "Stat node", "ability": "Ability node", "passive": "Passive node", "keystone": "🏅 Class license"}


def node_text(node_id: str, unlocked: set[str] | None = None, price: int | None = None, note: str = "") -> str:
    """Everything a skill board node gives: stats, abilities in full, its passive, and (given what you own)
    which nodes it opens up next."""
    node = TREE.nodes[node_id]
    lines = [f"{NODE_KIND.get(node['kind'], node['kind'])} · {TREE.region_label(node_id)} · "
             f"**{(TREE.cost(node_id) if price is None else price):,} SP**"
             + (f" ({note}: your third class license costs {THIRD_LICENSE_SP:,} SP extra. Your 2nd license, "
                "and the nodes, only grow +20% per step from your class's start)" if note
                else f" (+20% per step from your class's start, +{THIRD_LICENSE_SP:,} for a third class license)"
                if node["kind"] == "keystone" and price and price >= THIRD_LICENSE_SP
                else " (+20% per step from your class's start)" if price and price > TREE.cost(node_id) else "")]
    if node.get("stats"):
        lines.append("📈 " + ", ".join(stat_str(k, v) for k, v in node["stats"].items()))
    if node.get("passive"):
        lines.append(f"✨ Passive: {node.get('desc', ', '.join(node['passive']))}")
    for a in TREE.node_abilities(node_id):
        lines.append("\n" + ability_block(a))
    if unlocked is not None and node_id not in unlocked:
        opens = [n for n in TREE.available(unlocked | {node_id}) if n not in TREE.available(unlocked)]
        if opens:
            names = ", ".join(f"{TREE.nodes[n]['name']} ({TREE.describe(n)})" for n in opens[:6])
            lines.append(f"\n🔓 **Opens next:** {names}" + (f" and {len(opens) - 6} more" if len(opens) > 6 else ""))
    return "\n".join(lines)


__all__ = ["ability_text", "ability_block", "node_text", "status_text", "STAT_LABELS", "KIND_ICON"]
