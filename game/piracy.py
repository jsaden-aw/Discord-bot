"""🏴‍☠️ Piracy contacts: NPC haulers and miners you meet in space. Help them, shake them down, rob them, or let them be.

Every known-space system below 1.0 security has 0-2 contacts each SLOT_HOURS (the same for everyone; no probing
needed). Each pilot deals with each contact once, and it's gone from your warp list after.

- Help: a small fee and a little standing with whoever holds the system. Sometimes pirates turn up to threaten the
  ship you're helping: fight them off for a bigger reward.
- Shake down (Diplomacy): talk them into paying a toll. Fail and they fight back.
- Rob: they hand over cargo, run, or fight. A friend of theirs may come to protect them.
- In high-sec, any shakedown or robbery costs standing with the faction holding the system, and its police
  may jump you. Low-sec and null-sec have no police and nobody cares.
"""

from __future__ import annotations

import random
import time

from . import universe as U
from . import unknown as UK
from .data import FACTIONS, SYSTEMS

SLOT_HOURS = 4
COUNT_ODDS = (40, 45, 15)  # chance of 0, 1 or 2 contacts in a system each slot
VALUE = {"hauler": 1800, "miner": 1100}  # base credits a contact is worth, before band pay
BAND_PAY = {"high": 1.0, "low": 2.0, "null": 3.0}
HELP_STANDING = 0.05  # standing with the system's holder for helping one of its traders
CRIME_STANDING = 0.25  # standing lost with a high-sec system's holder for robbing there (shakedowns: half)
POLICE_ODDS = 0.6  # high-sec: chance police jump you after a robbery (shakedowns: half)
POLICE_PLUS = 3  # police fly at your level (or the system's, if higher) plus this...
POLICE_TOUGHNESS = 1.3  # ...and hit this much harder than pirates
PROTECT_ODDS = 0.3  # low/null: chance a friend of the victim turns up to protect them
THREAT_ODDS = 0.35  # chance pirates show up while you're helping

HAULERS = ["Bulk freighter *Old Margin*", "Courier *Dawn Ledger*", "Ore barge *Patient Hand*",
           "Freighter *Second Thought*", "Hauler *Long Haul Lucy*", "Supply tender *Kettle*",
           "Transport *Fair Weather*", "Freighter *Quiet Profit*"]
MINERS = ["Mining barge *Grit*", "Prospector *Lucky Seam*", "Mining crew *Deep Pockets*",
          "Barge *Slow Burn*", "Prospector *Stone Soup*", "Mining crew *Hard Rock Hollis*"]
HAUL_GOODS = ["consumer_goods", "spirits", "reactor_coolant"]
ORES = ["veldite", "scordane", "pyroxite", "korvium"]

SCENES = {
    "hauler": ("📦 Lone hauler", "A fat cargo hauler is crawling between gates with no escort. Its captain keeps "
               "glancing at your guns on the scanner."),
    "miner": ("⛏️ Mining crew", "A small mining crew is chewing on a rock, holds half full, drones out. They go quiet "
              "on comms as you warp in."),
}
CHOICES = {  # key: (button label, emoji)
    "help": ("Offer protection", "🤝"),
    "shake": ("Shake them down (Diplomacy)", "🗣️"),
    "rob": ("Rob them", "🏴‍☠️"),
    "ignore": ("Leave them be", "↩️"),
}


# ---------------------------------------------------------------- where they are
def band(system_id: str) -> str:
    return UK.band(system_id)


def slot_of(now: float) -> int:
    return int(now // (SLOT_HOURS * 3600))


def in_system(system_id: str, now: float) -> list[dict]:
    """This system's contacts right now (the same for every pilot). None in wormholes or at 1.0 security."""
    s = SYSTEMS.get(system_id)
    if not s or s.get("sec", 1.0) >= 1.0:
        return []
    slot = slot_of(now)
    rng = random.Random(f"pir:{system_id}:{slot}")
    n = rng.choices((0, 1, 2), COUNT_ODDS)[0]
    out = []
    for i in range(n):
        kind = rng.choice(["hauler", "hauler", "miner"])
        name = rng.choice(HAULERS if kind == "hauler" else MINERS)
        out.append({"id": f"p{slot}-{system_id}-{i}", "kind": kind, "name": name, "system": system_id,
                    "band": band(system_id), "tier": 1, "ends": (slot + 1) * SLOT_HOURS * 3600})
    return out


def _done(c) -> list[str]:
    """Contacts you've already dealt with, trimmed to ones that still exist."""
    now = slot_of(time.time())
    keep = (f"p{now}-", f"p{now - 1}-")
    c.flags["pir"] = [k for k in c.flags.get("pir", []) if k.startswith(keep)]
    return c.flags["pir"]


def sites_here(c, now: float) -> list[dict]:
    if U.in_wormhole(c):
        return []
    done = _done(c)
    return [{"id": f"pir:{x['id']}", "kind": "contact", "name": f"{SCENES[x['kind']][0][:2]} {x['name']}",
             "contact": x} for x in in_system(c.location, now) if x["id"] not in done]


def find_here(c, cid: str, now: float) -> dict | None:
    return next((x["contact"] for x in sites_here(c, now) if x["contact"]["id"] == cid), None)


# ---------------------------------------------------------------- dealing with one
def _value(x: dict, rng: random.Random) -> int:
    return round(VALUE[x["kind"]] * BAND_PAY.get(x["band"], 1.0) * rng.uniform(0.8, 1.2))


def _holder(x: dict) -> str | None:
    return U.control_of(x["system"])


def _standing(c, faction: str | None, d: float) -> list[str]:
    if not faction:
        return []
    old = U.standing(c, faction)
    c.standing[faction] = round(max(-U.STANDING_CAP, min(U.STANDING_CAP, old + d)), 2)
    f = FACTIONS[faction]
    return [f"{'⬆️' if d > 0 else '⬇️'} {f['emoji']} {f['short']} {d:+.2f} (now {c.standing[faction]:+.2f})"]


def _loot(c, x: dict, value: int, rng: random.Random) -> str:
    return UK._give(c, rng.choice(HAUL_GOODS if x["kind"] == "hauler" else ORES), value)


def _crime(c, x: dict, rng: random.Random, scale: float) -> list[str]:
    """High-sec consequences of a robbery (scale 1) or shakedown (scale 0.5). Nothing in low/null."""
    if x["band"] != "high":
        return []
    holder = _holder(x)
    lines = []
    if holder:
        lines.append(f"🚔 **Crime reported** to the {FACTIONS[holder]['name']}.")
        lines += _standing(c, holder, -CRIME_STANDING * scale)
    if rng.random() < POLICE_ODDS * scale:
        name = f"{FACTIONS[holder]['short']} police patrol" if holder else "System police patrol"
        c.ambush = dict(U.ambush_site(c, "ambush"), name=name, level=max(c.level, UK._level(c, x)) + POLICE_PLUS,
                        pay=0.5, ambush=True, toughness=POLICE_TOUGHNESS)
        lines.append(f"⚔️ **{name}!** They want you in a cell.")
    return lines


def play(c, cid: str, choice: str, now: float, rng: random.Random | None = None) -> tuple[bool, list[str]]:
    """Deal with a contact. Returns (ok, lines). May set c.ambush (a fight)."""
    rng = rng or random.Random()
    if not U.active_ship(c):
        return False, ["You need a ship."]
    if c.site != f"pir:{cid}":
        return False, ["Warp to them first."]
    x = find_here(c, cid, now)
    if not x:
        return False, ["They've moved on."]
    if choice not in CHOICES:
        return False, ["You can't do that here."]
    v = _value(x, rng)
    out = _OUTCOMES[choice](c, x, v, rng)
    _done(c).append(cid)
    c.site = None  # they're gone once you've dealt with them
    return True, out


def _help(c, x, v, rng):
    from . import crew as CREW
    who = "hauler" if x["kind"] == "hauler" else "mining crew"
    role = "quartermaster" if x["kind"] != "hauler" else rng.choice(["pilot", "engineer", "quartermaster"])
    joined = CREW.maybe(c, CREW.HAULER_JOIN, "crew", rng, why=f", off the {who} you protected", role=role)
    joined = [joined] if joined else []
    if rng.random() < THREAT_ODDS:
        return joined + [f"🤝 You fall in beside the {who}. Minutes later a pirate gang drops out of warp and starts "
                f"making threats. The captain looks to you.",
                UK._fight(c, x, "Pirates threatening the " + who, 1, 1.5, False),
                UK._cash(c, round(v * 0.4), "up front from the grateful captain")] + _standing(c, _holder(x), HELP_STANDING * 2)
    return joined + [f"🤝 You fly cover for the {who} until they're done. Nobody bothers them.",
            UK._cash(c, round(v * 0.5), "protection fee")] + _standing(c, _holder(x), HELP_STANDING)


def _shake(c, x, v, rng):
    if rng.random() < UK._odds(c, "diplomacy", 0.45):
        toll = round(v * 0.7)
        return ["🗣️ You lay out how this goes. The captain swears, then pays the toll to be left alone.",
                UK._cash(c, toll, "toll"), U.practice(c, "diplomacy", 2).strip()] + _crime(c, x, rng, 0.5)
    return ["🗣️ They don't buy it. Weapons come online.",
            UK._fight(c, x, f"{x['name']} fights back", 0, 1.2, True)] + _crime(c, x, rng, 0.5)


def _rob(c, x, v, rng):
    roll = rng.random()
    if roll < 0.2:
        return ["🏴‍☠️ You open fire, but they light their engines and warp away before you can pin them."] + _crime(c, x, rng, 1)
    if roll < 0.5:
        lines = ["🏴‍☠️ They won't go quietly. Their guns and drones come online.",
                 UK._fight(c, x, f"{x['name']} fights back", 1, 1.6, True)]
        return lines + _crime(c, x, rng, 1)
    lines = ["🏴‍☠️ They cut their engines and dump the hold. You scoop it up.", _loot(c, x, round(v * 1.5), rng)]
    crime = _crime(c, x, rng, 1)
    if not c.ambush and x["band"] != "high" and rng.random() < PROTECT_ODDS:
        crime.append("📡 Their distress call is answered: " + UK._fight(c, x, "A friend of theirs comes to protect them",
                                                                       2, 1.4, True))
    return lines + crime


def _ignore(c, x, v, rng):
    return ["↩️ You leave them to it. The captain flashes a thank-you on comms as you warp off."]


_OUTCOMES = {"help": _help, "shake": _shake, "rob": _rob, "ignore": _ignore}
