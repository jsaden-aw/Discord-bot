"""The 📘 Stats & statuses help screen: what every stat, status effect and combo does."""
import discord

from game.art import PCT_STATS, STAT_LABELS
from game.data import STARTER_CLASSES, STATUSES

STATS_TEXT = (
    "**HP** Health. At 0 you're down for the fight.\n"
    "**ATK** Power of basic attacks (most classes) and weapon abilities: shots, slams, blades.\n"
    "**TECH** Power of tech abilities, heals, damage over time, shields, turrets and bombs.\n"
    "**DEF** Every hit you take is cut by half your DEF (a hit always does at least 10%).\n"
    "**SPD** Who acts first each round. Be 2+ faster than the other side's average and you build ⚡ tempo toward an "
    "extra turn at the end of the round: 6 faster gets one every other round, 11 faster one every round.\n"
    "**CRIT** Chance to land a critical hit (base 5%). **CRIT DMG** How hard crits hit (base 150%).\n"
    "**ACC / EVA** Chance to hit = **90%** + attacker ACC − target EVA (between 20% and 100%). "
    "Stunned and frozen targets can't dodge.\n"
    "**RES** Chance to shrug off a debuff (at most 75%). Steady blocks crowd control completely.\n\n"
    "**Levels** come from SP spent on the skill board, and each one grows your stats. Each class grows its own way:\n"
)

COMBOS_TEXT = (
    "Set up a **primer**, then cash it in with a **finisher**: yours, or better, a teammate's.\n"
    "⚡ **Static** (Corrode, Static Field, EMP, Tesla Coil) → **Overload**: +18% damage per stack, "
    "Stun at 5+ stacks.\n"
    "🛢️ **Fuel-Soaked** (Fuel Spray) → fire (Incendiary Round, Flamethrower): ×1.6 damage and 4 Burn.\n"
    "🥶 **Chill** (Cryo Round, Cryokinesis) at 5 stacks → **Frozen** (loses a turn, can't dodge) → "
    "**Psionic Shatter**: ×2.5.\n"
    "🩸 **Bleed** (Garrote, Hemorrhage) → **Eviscerate**: +12% damage per stack.\n"
    "🦵 **Prone** (Leg Sweep, Seismic Slam) → **Pile Driver**: ×1.8 and a 50% Stun; Eviscerate ×1.3.\n"
    "❌ **Marked** (Paint Target) → the next hit from *anyone* is a guaranteed crit.\n"
    "🎯 **Exposed** → +4% damage from everyone per stack.\n"
    "🔮 **Psychic Rupture** eats *every* debuff stack on the target: +6% damage per stack.\n"
    "💣 **Sticky Charge** → blows up on the next hit, damaging the whole enemy side.\n"
    "👤 **Stealth** (Shade, Vanish, Smoke Bomb) → the next hit is a crit with +50% damage."
)


def _growth(info: dict) -> str:
    parts = []
    for k, v in info.get("growth", {}).items():
        v = int(v) if v == int(v) else v
        parts.append(f"+{v}{'%' if k in PCT_STATS else ''} {STAT_LABELS[k]}")
    return f"{info['emoji']} {info['name']}: " + ", ".join(parts)


def _status_lines(good: bool) -> str:
    lines = []
    for s in STATUSES.values():
        if s["good"] == good:
            cap = f" (max {s['max']})" if s["max"] > 1 else ""
            lines.append(f"{s['emoji']} **{s['name']}**{cap}: {s['desc']}")
    return "\n".join(lines)


def guide_embeds() -> list[discord.Embed]:
    stats = STATS_TEXT + "\n".join(_growth(i) for i in STARTER_CLASSES.values())
    embeds = [
        discord.Embed(title="📘 Stats", description=stats, color=discord.Color.blurple()),
        discord.Embed(title="🔽 Debuffs (stack up!)", description=_status_lines(False)[:4096],
                      color=discord.Color.from_rgb(215, 110, 255)),
        discord.Embed(title="🔼 Buffs", description=_status_lines(True)[:4096],
                      color=discord.Color.from_rgb(90, 210, 255)),
        discord.Embed(title="💥 Combos", description=COMBOS_TEXT, color=discord.Color.gold()),
    ]
    return embeds
