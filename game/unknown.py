"""❔ Unknown signatures: hidden one-off events you probe down anywhere in space.

Every system holds 0-2 of them at a time; a new set appears every SLOT_HOURS. Each pilot has to scan a signature down
themselves (only they see it once it's locked), then warp to it and pick what to do. The rarer events need a stronger
scan (Wayfinder hull, Survey Scanner, Exploration board), pay more, and get better in more dangerous space.
Each pilot plays each signature once."""

from __future__ import annotations

import random
import time

from . import universe as U
from . import professions as P
from .data import COMMODITIES, SYSTEMS

SLOT_HOURS = 4
COUNT_ODDS = (35, 45, 20)  # chance of 0, 1 or 2 signatures in a system each slot
TIERS = {1: {"min_scan": 0.0, "hard": 1.0, "value": 900, "weight": 6, "label": "faint"},
         2: {"min_scan": 1.2, "hard": 1.5, "value": 2400, "weight": 3, "label": "weak"},
         3: {"min_scan": 2.0, "hard": 2.2, "value": 6000, "weight": 1, "label": "ghost"}}
FIX_PER_PROBE = 34  # % of a fix each probe gives a tier 1 signature at scan strength 1.0
BAND_PAY = {"high": 1.0, "low": 2.0, "null": 3.0, "wh": 3.5}
MAX_HULL_LOSS = 0.95  # an event's hazards never finish your ship off: the worst leaves it at 5%

# key: (title, tier, where it appears, the scene, [(choice, button label, emoji)])
EVENTS = {
    "flare": ("☀️ Solar flare", 1, "any",
              "The star is throwing off a flare. The radiation front is full of rare isotopes, and it's eating "
              "through shields as it comes.",
              [("ride", "Ride it out and skim isotopes", "☢️"), ("leave", "Pull back", "↩️")]),
    "crate": ("📦 Drifting supply crate", 1, "any",
              "A cargo crate tumbles end over end, its beacon still blinking. No ship in sight.",
              [("scoop", "Scoop it up", "📦"), ("scan", "Scan it first (costs a probe)", "📡")]),
    "salvage": ("⚙️ Salvage field", 1, "any",
                "Shattered hulls from an old skirmish, picked over but not picked clean.",
                [("salvage", "Salvage what you can", "⚙️"), ("leave", "Leave it", "↩️")]),
    "ghost": ("👻 Ghost signal", 1, "any",
              "A looping transmission in a dead language. Collectors pay for recordings like this.",
              [("record", "Record it", "🎙️"), ("trace", "Trace it to its source", "🔭")]),
    "courier": ("📮 Stranded courier", 1, "known",
                "A courier with a dead warp drive, hauling sealed freight. The pilot is begging for a tow.",
                [("tow", "Tow them to safety", "🤝"), ("loot", "Take their cargo", "💰")]),
    "beacon": ("🚨 Distress beacon", 1, "known",
               "A distress call on an open channel: \"Hull breach, crew trapped, please...\" It might be real.",
               [("answer", "Answer it", "🚨"), ("hail", "Hail them first", "📻"), ("leave", "Ignore it", "↩️")]),
    "pod": ("🧍 Frozen escape pod", 1, "any",
            "An escape pod, iced over. Life signs: one, faint.",
            [("rescue", "Thaw and rescue them", "🤝"), ("sell", "Sell the pod to a body broker", "💰")]),
    "comet": ("🧊 Passing comet", 1, "any",
              "A comet is passing through, shedding ice rich in frozen gas. It won't be here long.",
              [("mine", "Mine its tail", "⛏️"), ("leave", "Let it pass", "↩️")]),
    "stash": ("🕳️ Smuggler stash", 2, "any",
              "A hollowed-out asteroid with a locked hatch. Whoever owns it will want it back.",
              [("crack", "Crack the lock (Hacking)", "🔐"), ("blast", "Blow it open", "💥")]),
    "vault": ("💾 Encrypted data vault", 2, "any",
              "A drifting data vault, still powered. Its defense drones are asleep.",
              [("hack", "Hack it (Hacking)", "🔐"), ("leave", "Leave it", "↩️")]),
    "nest": ("🛸 Rogue drone nest", 2, "any",
             "A rogue drone hive, humming. Its drones carry salvage and bounties are paid on their chips.",
             [("attack", "Attack the nest", "⚔️"), ("leave", "Leave it", "↩️")]),
    "trader": ("🛒 Black-market trader", 2, "known",
               "A trader with no transponder and a hold full of things that fell off other ships.",
               [("buy", "See what's for sale", "🛒"), ("leave", "Move on", "↩️")]),
    "radiation": ("☢️ Radiation cloud", 2, "any",
                  "A cloud of hot gas from a dead reactor. The gas is valuable; the radiation isn't kind.",
                  [("sample", "Fly in and sample it", "☢️"), ("skirt", "Skim the edges", "🛡️")]),
    "gravity": ("🌀 Gravity well", 2, "any",
                "A collapsed core bending space. Exotic ore orbits close to it.",
                [("dive", "Dive for the ore (Navigation)", "🌀"), ("edge", "Work the outer orbit", "⛏️")]),
    "scout": ("🥷 Cloaked scout", 2, "known",
              "A cloaked scout ship flickers on your scanner, then vanishes. It's carrying stolen intel.",
              [("chase", "Chase it (Navigation)", "🚀"), ("leave", "Let it go", "↩️")]),
    "duel": ("🤺 Mercenary challenge", 2, "known",
             "A lone merc hails you: \"Heard you're good. Prove it. Winner takes the purse.\"",
             [("accept", "Accept the duel", "⚔️"), ("leave", "Decline", "↩️")]),
    "gate": ("🏛️ Ancient gate fragment", 3, "any",
             "A shard of a gate older than any empire, still faintly warm. It's covered in plans.",
             [("study", "Study it (Exploration)", "🔭"), ("strip", "Strip it for parts", "⚙️")]),
    "sleeper": ("🔷 Dormant Sleeper probe", 3, "deep",
                "A Sleeper probe, powered down. Its core alone is worth a fortune, if it doesn't wake up.",
                [("hack", "Hack its core (Hacking)", "🔐"), ("shell", "Salvage the shell", "⚙️")]),
    "graveyard": ("💀 Battle graveyard", 3, "any",
                  "Hundreds of wrecks from a fleet battle nobody remembers. Scavengers have been here.",
                  [("salvage", "Salvage the big wrecks", "⚙️"), ("careful", "Salvage the edges quietly", "🤫")]),
    "spores": ("🦠 Xeno spore cloud", 3, "deep",
               "A drifting cloud of spores that aren't from anywhere in the Reach. Something laid them. Labs pay "
               "very well for samples.",
               [("collect", "Collect samples", "🧪"), ("burn", "Burn it", "🔥")]),
}
TRADER_STOCK = ["neural_lattice", "sleeper_relics", "voidglass", "data_cores", "zydrine", "moon_ichor"]


# ---------------------------------------------------------------- where they are
def band(system_id: str) -> str:
    from . import jspace as J
    if system_id in J.JSYS:
        return "wh"
    sec = SYSTEMS[system_id]["sec"]
    return "high" if sec >= 0.5 else "low" if sec > 0 else "null"


def slot_of(now: float) -> int:
    return int(now // (SLOT_HOURS * 3600))


def _fits(where: str, b: str) -> bool:
    return (where == "any" or (where == "known" and b != "wh")
            or (where == "deep" and b in ("low", "null", "wh")))


def in_system(system_id: str, now: float) -> list[dict]:
    """This system's unknown signatures right now (the same for every pilot)."""
    slot = slot_of(now)
    rng = random.Random(f"unk:{system_id}:{slot}")
    b = band(system_id)
    n = rng.choices((0, 1, 2), COUNT_ODDS)[0]
    pool = [k for k, e in EVENTS.items() if _fits(e[2], b) and not (b == "high" and e[1] == 3)]
    out = []
    for i in range(n):
        key = rng.choices(pool, [TIERS[EVENTS[k][1]]["weight"] for k in pool])[0]
        out.append({"id": f"u{slot}-{system_id}-{i}", "event": key, "tier": EVENTS[key][1], "system": system_id,
                    "band": b, "ends": (slot + 1) * SLOT_HOURS * 3600})
    return out


def _state(c) -> dict:
    """{"fix": {sig id: %}, "done": [sig ids]}, trimmed to signatures that still exist."""
    st = c.flags.setdefault("unk", {"fix": {}, "done": []})
    now = slot_of(time.time())
    keep, prev = f"u{now}-", f"u{now - 1}-"
    st["fix"] = {k: v for k, v in st["fix"].items() if k.startswith((keep, prev))}
    st["done"] = [k for k in st["done"] if k.startswith((keep, prev))]
    return st


def unresolved(c, now: float) -> list[dict]:
    st = _state(c)
    return [s for s in in_system(c.location, now) if st["fix"].get(s["id"], 0) < 100 and s["id"] not in st["done"]]


def sites_here(c, now: float) -> list[dict]:
    """The unknown signatures here you've locked and not yet played."""
    st = _state(c)
    return [{"id": f"unk:{s['id']}", "kind": "unknown", "name": EVENTS[s["event"]][0], "unk": s}
            for s in in_system(c.location, now) if st["fix"].get(s["id"], 0) >= 100 and s["id"] not in st["done"]]


def probe(c, now: float, rng: random.Random) -> list[str]:
    """Called on each probe launch: firm up every unknown signature here."""
    out = []
    st = _state(c)
    strength = U.scan_strength(c)
    for s in unresolved(c, now):
        t = TIERS[s["tier"]]
        if strength < t["min_scan"]:
            out.append(f"❔ Your probes brush a **{t['label']}** unknown signature but can't hold it: you need "
                       f"scan strength **{t['min_scan']:.1f}+** (yours is {strength:.2f}).")
            continue
        gain = max(5, round(FIX_PER_PROBE * strength / t["hard"] * rng.uniform(0.6, 1.3)))
        st["fix"][s["id"]] = min(100, st["fix"].get(s["id"], 0) + gain)
        if st["fix"][s["id"]] >= 100:
            out.append(f"❔ **Unknown signature locked:** {EVENTS[s['event']][0]}. Warp to it to see what's there.")
        else:
            out.append(f"❔ Unknown signature **{st['fix'][s['id']]}%** resolved (+{gain}%).")
    return out


# ---------------------------------------------------------------- playing one
def find_here(c, sig_id: str, now: float) -> dict | None:
    return next((x["unk"] for x in sites_here(c, now) if x["unk"]["id"] == sig_id), None)


def _value(s: dict, rng: random.Random) -> int:
    return round(TIERS[s["tier"]]["value"] * BAND_PAY[s["band"]] * rng.uniform(0.8, 1.2))


def _level(c, s: dict) -> int:
    sysd = U.system(c)
    if s["band"] == "wh":
        return sysd.get("level", U.BAND_FLOOR["wh"])
    return max(U.space_danger(sysd.get("sec", 1.0)), sysd.get("level", 0))


def _skill(c, pid: str) -> int:
    return P.prof(c, pid)["level"]


def _odds(c, pid: str, base: float) -> float:
    return min(0.92, base + 0.06 * (_skill(c, pid) - 1))


def _give(c, item: str, value: int) -> str:
    qty = max(1, round(value / COMMODITIES[item]["price"]))
    got = U.add_cargo(c, item, qty)
    name = COMMODITIES[item]["name"]
    if got <= 0:
        return f"📦 No room in your hold for the {name}: you leave it behind."
    return f"📦 **+{got:,} {name}**" + (f" (no room for {qty - got:,} more)" if got < qty else "")


def _cash(c, amount: int, why: str) -> str:
    c.gold += amount
    return f"💰 **+{amount:,} Cr** {why}"


def _hurt(c, lo: float, hi: float, rng: random.Random) -> str:
    ship = U.active_ship(c)
    frac = rng.uniform(lo, hi)
    frac = max(0.0, min(frac, MAX_HULL_LOSS - ship.get("dmg", 0.0)))
    if frac <= 0:
        return "🔧 Your hull is too battered to take more: you back off in time."
    U.damage_hull(c, frac)
    return f"🔧 Hull **−{frac:.0%}** (now {U.hull_integrity(ship):.0%}; repair at a station)."


def _fight(c, s: dict, name: str, plus: int, pay: float, trap: bool) -> str:
    c.ambush = dict(U.ambush_site(c, "ambush"), name=name, level=_level(c, s) + plus, pay=pay, ambush=trap)
    return f"⚔️ **{name}!**"


def _bp(c, s: dict, chance: float, rng: random.Random) -> list[str]:
    drop = U.roll_blueprint(_level(c, s) + 4 * s["tier"], rng, chance)
    return [U.grant_blueprint(c, drop)] if drop else []


def play(c, sig_id: str, choice: str, now: float, rng: random.Random | None = None) -> tuple[bool, list[str]]:
    """Make your choice at an unknown signature. Returns (ok, lines). May set c.ambush (a fight)."""
    rng = rng or random.Random()
    if not U.active_ship(c):
        return False, ["You need a ship."]
    if c.site != f"unk:{sig_id}":
        return False, ["Warp to the signature first."]
    s = find_here(c, sig_id, now)
    if not s:
        return False, ["The signature has faded."]
    ev = EVENTS[s["event"]]
    if choice not in [k for k, _, _ in ev[4]]:
        return False, ["You can't do that here."]
    v = _value(s, rng)
    out = OUTCOMES[s["event"]](c, s, choice, v, rng)
    if isinstance(out, str):  # the choice didn't happen (e.g. not enough credits): the signature stays
        return False, ["❌ " + out]
    _state(c)["done"].append(sig_id)
    c.site = None  # the signature is spent
    return True, out


def _o_flare(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ You pull back before the front hits. Nothing gained, nothing lost."]
    return [_hurt(c, 0.08, 0.22, rng), _give(c, "stellar_isotopes", v)]


def _o_crate(c, s, ch, v, rng):
    from . import jspace as J
    if ch == "scan":
        if J.probes(c) < 1:
            return "You have no probes to spare."
        U.take_cargo(c, J.PROBE, 1)
        if rng.random() < 0.2:
            return ["📡 The scan shows a charge wired to the lid. You cut it loose and take what's inside.",
                    _give(c, rng.choice(["medical_supplies", "spirits", "consumer_goods"]), v)]
        return ["📡 Clean. You haul it in.", _give(c, rng.choice(["medical_supplies", "spirits", "consumer_goods"]), v)]
    if rng.random() < 0.2:
        return ["💥 The crate was rigged! It blows as your tractor beam locks on.", _hurt(c, 0.08, 0.18, rng)]
    return [_give(c, rng.choice(["medical_supplies", "spirits", "consumer_goods"]), v)]


def _o_salvage(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ You leave the wrecks to the scavengers."]
    lvl = _skill(c, "salvaging")
    return [f"⚙️ Your salvage drones get to work (Salvaging rank {lvl}).",
            _give(c, "salvaged_parts", round(v * (1 + 0.1 * (lvl - 1)))),
            *([_give(c, "reaver_tags", v // 3)] if s["band"] != "high" else [])]


def _o_ghost(c, s, ch, v, rng):
    if ch == "record":
        return ["🎙️ You record the loop. A collector will pay for this.", _give(c, "data_cores", v)]
    if rng.random() < _odds(c, "exploration", 0.45):
        return ["🔭 You trace the signal to a buried relay. Inside: an old cache.",
                _give(c, "data_cores", v), *_bp(c, s, 0.35, rng)]
    return ["🔭 The trail goes cold in an asteroid field. The signal stops. Whatever it was, it's gone."]


def _o_courier(c, s, ch, v, rng):
    if ch == "tow":
        return ["🤝 You tow the courier to a safe spot. They wire you a fee and promise to remember you.",
                _cash(c, v, "towing fee")]
    lines = ["💰 You crack their hold while they curse you on open comms.",
             _give(c, rng.choice(["consumer_goods", "spirits", "reactor_coolant"]), round(v * 1.6))]
    if rng.random() < 0.35:
        lines.append(_fight(c, s, "Courier's escort", 1, 1.3, True))
    return lines


def _o_beacon(c, s, ch, v, rng):
    real = rng.random() < 0.45
    if ch == "leave":
        return ["↩️ You leave the beacon calling. " + ("Later, the channel goes quiet." if real
                                                       else "A pirate gang drifts out of cover, disappointed.")]
    if ch == "hail":
        if real:
            return ["📻 A terrified voice answers. You talk them through patching the breach, then pull the crew out.",
                    _cash(c, round(v * 0.8), "from the grateful crew")]
        if rng.random() < _odds(c, "diplomacy", 0.4):
            bribe = min(c.gold, round(v * 0.15))
            c.gold -= bribe
            return ["📻 Pirates answer. You talk your way out of it: they let you leave for a token bribe.",
                    f"💸 **−{bribe:,} Cr** bribe paid"]
        return ["📻 Pirates answer, and they don't feel like talking.", _fight(c, s, "Beacon trap", 1, 1.2, True)]
    if real:
        return ["🚨 It's real. You cut the crew out of the wreck before the air runs out.",
                _cash(c, v, "reward from the crew's corp")]
    return ["🚨 It's a trap!", _fight(c, s, "Beacon trap", 1, 1.2, True)]


def _o_pod(c, s, ch, v, rng):
    if ch == "sell":
        return ["💰 A body broker pays cash and asks no questions. You try not to think about it.",
                _cash(c, round(v * 0.7), "from the broker")]
    if rng.random() < 0.45:
        return ["🤝 The pilot wakes, shaking. Back home, they send a generous thank-you.",
                _cash(c, round(v * 1.5), "from the rescued pilot")]
    return ["🤝 The pilot wakes, shaking, and thanks you over and over. They have nothing else to give."]


def _o_comet(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ The comet slides away into the dark."]
    gas = {"high": "hollow_gas", "low": "ember_haze", "null": "veil_mist", "wh": "veil_mist"}[s["band"]]
    return [f"⛏️ Your lasers carve frozen gas out of the tail (mining ×{U.mining_power(c):.2f}).",
            _give(c, gas, round(v * min(2.0, 0.6 + 0.4 * U.mining_power(c))))]


def _o_stash(c, s, ch, v, rng):
    loot = rng.choice(["spirits", "data_cores", "medical_supplies"])
    if ch == "blast":
        return ["💥 You blow the hatch. Half of what was inside goes up with it.", _give(c, loot, round(v * 0.6))]
    if rng.random() < _odds(c, "hacking", 0.5):
        return [f"🔐 The lock clicks open (Hacking rank {_skill(c, 'hacking')}).", _give(c, loot, round(v * 1.2)),
                _cash(c, round(v * 0.4), "in a strongbox")]
    return ["🔐 The lock trips an alarm. The smugglers are on their way back.",
            _fight(c, s, "Smugglers", 1, 1.3, True)]


def _o_vault(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ You leave the vault to someone braver."]
    if rng.random() < _odds(c, "hacking", 0.5):
        return [f"🔐 You slip past the encryption (Hacking rank {_skill(c, 'hacking')}).",
                _give(c, "data_cores", v), *_bp(c, s, 0.4, rng)]
    return ["🔐 The vault's defense drones wake up.", _fight(c, s, "Vault defense drones", 1, 1.3, True)]


def _o_nest(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ You leave the hive humming."]
    return ["⚔️ You open fire on the hive. The drones pour out.", _fight(c, s, "Rogue drone nest", 2, 1.6, False)]


def _o_trader(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ The trader shrugs and cuts the channel."]
    item = rng.choice(TRADER_STOCK)
    qty = max(1, round(v * 2 / COMMODITIES[item]["price"]))
    price = round(qty * COMMODITIES[item]["price"] * 0.7)
    if c.gold < price:
        return (f"The trader wants **{price:,} Cr** for {qty} {COMMODITIES[item]['name']}; you have "
                f"{c.gold:,}. Come back with more.")
    room = U.cargo_capacity(c) - U.cargo_volume(c)
    if room < qty * COMMODITIES[item]["vol"]:
        return (f"The trader has {qty} {COMMODITIES[item]['name']}: you need "
                f"{qty * COMMODITIES[item]['vol']:,.0f} m³ free.")
    c.gold -= price
    return [f"🛒 Cash changes hands, no names given. **{price:,} Cr**, about 30% under market.",
            _give(c, item, qty * COMMODITIES[item]["price"])]


def _o_radiation(c, s, ch, v, rng):
    if ch == "skirt":
        return ["🛡️ You sample the edges, out of the worst of it.", _give(c, "ember_haze", round(v * 0.5))]
    return ["☢️ You push into the heart of the cloud.", _hurt(c, 0.1, 0.25, rng), _give(c, "ember_haze", round(v * 1.4))]


def _o_gravity(c, s, ch, v, rng):
    ore = "aetherite" if s["band"] in ("null", "wh") else "korvium"
    if ch == "edge":
        return ["⛏️ You work the outer orbit, safe and slow.", _give(c, ore, round(v * 0.6))]
    if rng.random() < _odds(c, "navigation", 0.45):
        return [f"🌀 You thread the well (Navigation rank {_skill(c, 'navigation')}) and pull out the richest ore.",
                _give(c, ore, round(v * 1.6))]
    return ["🌀 The well grabs you. You claw free, but it costs you.", _hurt(c, 0.15, 0.35, rng),
            _give(c, ore, round(v * 0.5))]


def _o_scout(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ The scout slips away."]
    if rng.random() < _odds(c, "navigation", 0.4):
        return ["🚀 You run the scout down. It dumps its stolen data to save itself.", _give(c, "data_cores", v),
                _cash(c, round(v * 0.5), "bounty on the scout")]
    return ["🚀 The scout jumps out before you can lock on. Gone."]


def _o_duel(c, s, ch, v, rng):
    if ch == "leave":
        return ["↩️ \"Coward,\" the merc says, and cuts the channel."]
    return ["🤺 \"Good. Don't die.\"", _fight(c, s, "Mercenary duel", 2, 2.0, False)]


def _o_gate(c, s, ch, v, rng):
    if ch == "strip":
        return ["⚙️ You cut the fragment apart for its alloys.", _give(c, "salvaged_parts", v),
                _give(c, "sleeper_relics", v // 3)]
    if rng.random() < _odds(c, "exploration", 0.5):
        return [f"🔭 You read the plans etched into the stone (Exploration rank {_skill(c, 'exploration')}).",
                _give(c, "sleeper_relics", v // 2), *(_bp(c, s, 0.9, rng) or ["The plans are too worn to copy."])]
    return ["🔭 The etchings mean nothing to you. You take a few relics.", _give(c, "sleeper_relics", v // 3)]


def _o_sleeper(c, s, ch, v, rng):
    if ch == "shell":
        return ["⚙️ You strip the shell and leave the core alone.", _give(c, "neural_lattice", v),
                _give(c, "sleeper_relics", v // 2)]
    if rng.random() < _odds(c, "hacking", 0.35):
        return [f"🔐 The core goes dark in your hands (Hacking rank {_skill(c, 'hacking')}).",
                _give(c, "sleeper_core", max(6000, v)), *_bp(c, s, 0.3, rng)]
    return ["🔷 The probe wakes, and calls for help.", _fight(c, s, "Sleeper response fleet", 3, 1.8, True)]


def _o_graveyard(c, s, ch, v, rng):
    if ch == "careful":
        return ["🤫 You work the edges, quiet and quick.", _give(c, "salvaged_parts", v),
                *_bp(c, s, 0.15, rng)]
    lines = ["⚙️ You cut into the biggest wrecks.", _give(c, "salvaged_parts", round(v * 1.4)),
             _give(c, "reaver_tags", v // 2), *_bp(c, s, 0.4, rng)]
    if rng.random() < 0.3:
        lines.append(_fight(c, s, "Scavenger gang", 2, 1.5, True))
    return lines


def _o_spores(c, s, ch, v, rng):
    if ch == "burn":
        return ["🔥 You burn the cloud. Something out there will notice. Concord pays a bounty for every one destroyed.",
                _cash(c, round(v * 0.6), "Concord bounty")]
    return ["🧪 You seal the samples in a cold hold. They're warm when you check them later.", _hurt(c, 0.05, 0.15, rng),
            _give(c, "xeno_tissue", v)]


OUTCOMES = {"flare": _o_flare, "crate": _o_crate, "salvage": _o_salvage, "ghost": _o_ghost, "courier": _o_courier,
            "beacon": _o_beacon, "pod": _o_pod, "comet": _o_comet, "stash": _o_stash, "vault": _o_vault,
            "nest": _o_nest, "trader": _o_trader, "radiation": _o_radiation, "gravity": _o_gravity,
            "scout": _o_scout, "duel": _o_duel, "gate": _o_gate, "sleeper": _o_sleeper, "graveyard": _o_graveyard,
            "spores": _o_spores}
