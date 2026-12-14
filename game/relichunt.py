"""Relic hunts: exploration contracts.

Every station has a board of collectors paying explorers to recover a relic. Accept one and you're told the system
it's in, nothing more: the relic's signal is faint and only you know to look for it, so it isn't in anyone's warp
list (no pirate follows you there, and nobody ambushes you at it). In that system, each 📡 probe you launch firms
up the fix on the signal; how much depends on your scan strength (a scanning ship, a survey scanner, and the
Exploration board). Fainter signals (higher tiers) need a minimum scan strength just to pick up.

Once it's pinned down, warp to it and dig the relic out: a careful extraction where nobody can hurt you, but you can
destroy the relic. Each turn you brush (slow and gentle), chisel (fast and rough) or brace the chamber; tremors
shake the site between turns and you can see roughly how bad the next one will be. Get it out before the chamber's
integrity gives way. Then carry it back to the station that posted the job: if your ship is destroyed on the way,
the relic goes with it.
"""
import random

from . import universe as U
from .data import STATIONS, SYSTEMS
from .professions import earn_pp, perk

BOARD_HOURS = 6
OFFERS = 4
MAX_ACTIVE = 2
DEADLINE_HOURS = 48
TIERS = {1: {"name": "Faint", "min_scan": 0.0, "hard": 1.0, "pay": 2500, "target": 6, "jumps": 2},
         2: {"name": "Very faint", "min_scan": 1.2, "hard": 1.6, "pay": 7000, "target": 8, "jumps": 3},
         3: {"name": "Ghost", "min_scan": 2.0, "hard": 2.4, "pay": 16000, "target": 10, "jumps": 5}}
RES_PER_SCAN = 22  # % of a fix each probe gives at scan strength 1.0 on a tier 1 signal
COLLECTORS = ["the Archivist of Aurel", "a Quietus data broker", "Professor Imre Vasko", "the Lantern Line museum",
              "an anonymous collector", "the Pilgrims' Reliquary", "a Halvorsen-Teague archaeologist"]
RELICS = ["Precursor star chart", "Sleeper memory lattice", "Jovian seed vault key", "Talocan prayer drum",
          "first-colony flight recorder", "Takmahl astrolabe", "drowned admiral's sabre", "crystal data codex"]

# extraction
ACTIONS = {"brush": {"gain": 1, "dmg": (2, 6)}, "chisel": {"gain": 2, "dmg": (8, 15)}, "brace": {"gain": 0, "dmg": (0, 0)}}
TREMORS = {"calm": (1, 4), "tremor": (7, 12), "quake": (15, 24)}
TREMOR_ODDS = {1: (55, 35, 10), 2: (45, 38, 17), 3: (35, 40, 25)}
FORECAST_TRUE = 0.7  # how often the reading of the next tremor is right (better with the Exploration board)
CHISEL_IN_QUAKE = 2  # chiselling while the ground shakes hurts double


def _rng(*key) -> random.Random:
    return random.Random(":".join(map(str, key)))


def offers(station_id: str, now: float) -> list[dict]:
    slot = int(now // (BOARD_HOURS * 3600))
    rng = _rng("relic", station_id, slot)
    home = STATIONS[station_id]["system"]
    out = []
    for i in range(OFFERS):
        tier = (1, 1, 2, 3)[i] if i < 4 else rng.choice((1, 2, 3))
        reach = [k for k in SYSTEMS if k != home and (lambda p: p is not None and len(p) <= TIERS[tier]["jumps"])(
            U.route(home, k))]
        if tier >= 2:  # faint signals hide out in the lawless edges
            edge = [k for k in reach if SYSTEMS[k]["sec"] < 0.5]
            reach = edge or reach
        target = rng.choice(sorted(reach) or [home])
        pay = int(round(TIERS[tier]["pay"] * rng.uniform(0.85, 1.2), -1))
        out.append({"id": f"r{slot % 10000}{station_id[:4]}{i}", "station": station_id, "system": target,
                    "tier": tier, "relic": rng.choice(RELICS), "who": rng.choice(COLLECTORS), "pay": pay})
    return out


def active(c) -> list[dict]:
    return c.flags.setdefault("relics", [])


def find(c, hunt_id: str) -> dict | None:
    return next((h for h in active(c) if h["id"] == hunt_id), None)


def describe(h: dict) -> str:
    t = TIERS[h["tier"]]
    st = STATIONS[h["station"]]["name"]
    if h.get("has"):
        state = f"📦 **recovered**: bring it to **{st}**"
    elif h.get("fix", 0) >= 100:
        state = f"📍 signal pinned down in **{SYSTEMS[h['system']]['name']}**: warp to it"
    else:
        state = f"📡 signal {h.get('fix', 0)}% resolved in **{SYSTEMS[h['system']]['name']}**"
    need = f" (needs scan strength {t['min_scan']:.1f}+)" if t["min_scan"] else ""
    return f"🧭 **{h['relic'].capitalize()}** for {h['who']} · {t['name']} signal{need} · 💰 {h['pay']:,} Cr · {state}"


def expire(c, now: float) -> list[str]:
    gone = [h for h in active(c) if h["deadline"] < now]
    c.flags["relics"] = [h for h in active(c) if h["deadline"] >= now]
    return [f"⌛ Relic hunt **{h['relic']}** ran out of time." for h in gone]


def accept(c, hunt_id: str, now: float) -> tuple[bool, str]:
    if not c.docked:
        return False, "Dock at a station to take a hunt."
    h = next((x for x in offers(c.docked, now) if x["id"] == hunt_id), None)
    if not h:
        return False, "That contract is gone."
    if find(c, hunt_id) or hunt_id in c.flags.get("relics_done", []):
        return False, "You've already taken that one."
    if len(active(c)) >= MAX_ACTIVE:
        return False, f"You can hold {MAX_ACTIVE} relic hunts at a time."
    active(c).append(dict(h, fix=0, deadline=now + DEADLINE_HOURS * 3600))
    done = c.flags.setdefault("relics_done", [])
    done.append(hunt_id)
    del done[:-40]
    t = TIERS[h["tier"]]
    return True, (f"🧭 You take the job: find the **{h['relic']}** for {h['who']}. Its signal is somewhere in "
                  f"**{SYSTEMS[h['system']]['name']}**. Undock there and launch 📡 probes to pin it down"
                  + (f" (a {t['name'].lower()} signal: you need scan strength {t['min_scan']:.1f}+ to pick it up)"
                     if t["min_scan"] else "") + ".")


def abandon(c, hunt_id: str) -> tuple[bool, str]:
    h = find(c, hunt_id)
    if not h:
        return False, "You don't have that hunt."
    c.flags["relics"] = [x for x in active(c) if x["id"] != hunt_id]
    return True, f"🗑️ You drop the hunt for the **{h['relic']}**."


def probe(c, rng: random.Random) -> list[str]:
    """Called on each probe launch: firm up the fix on any relic signal in this system."""
    out = []
    strength = U.scan_strength(c)
    for h in active(c):
        if h["system"] != c.location or h.get("fix", 0) >= 100 or h.get("has"):
            continue
        t = TIERS[h["tier"]]
        if strength < t["min_scan"]:
            out.append(f"🧭 Your probes brush something faint (the **{h['relic']}**?) but can't hold it: you need "
                       f"scan strength **{t['min_scan']:.1f}+** (yours is {strength:.2f}).")
            continue
        gain = max(4, round(RES_PER_SCAN * strength / t["hard"] * rng.uniform(0.6, 1.3)))
        h["fix"] = min(100, h.get("fix", 0) + gain)
        if h["fix"] >= 100:
            out.append(f"🧭 **Signal locked:** the **{h['relic']}** is here. Warp to it.")
        else:
            out.append(f"🧭 Relic signal **{h['fix']}%** resolved (+{gain}%).")
    return out


def sites_here(c) -> list[dict]:
    return [{"id": f"relic:{h['id']}", "kind": "relic_hunt", "name": f"🧭 {h['relic'].capitalize()} (your hunt)",
             "hunt": h["id"]} for h in active(c)
            if h["system"] == c.location and h.get("fix", 0) >= 100 and not h.get("has")]


# ---------------------------------------------------------------- extraction
def _forecast(c, real: str, rng: random.Random) -> str:
    odds = min(0.95, FORECAST_TRUE + perk(c, "scan_strength") * 0.3)
    return real if rng.random() < odds else rng.choice([k for k in TREMORS if k != real])


def _next_tremor(c, h: dict, rng: random.Random) -> None:
    real = rng.choices(list(TREMORS), TREMOR_ODDS[h["tier"]])[0]
    h["dig"]["next"] = real
    h["dig"]["reading"] = _forecast(c, real, rng)


def start_dig(c, hunt_id: str, rng: random.Random | None = None) -> tuple[bool, str]:
    h = find(c, hunt_id)
    if not h or h.get("has"):
        return False, "No relic to dig for."
    if c.site != f"relic:{hunt_id}":
        return False, "Warp to the relic first."
    rng = rng or random.Random()
    if not h.get("dig"):
        h["dig"] = {"progress": 0, "target": TIERS[h["tier"]]["target"], "integrity": 100, "braced": False,
                    "log": []}
        _next_tremor(c, h, rng)
    return True, ""


def dig(c, hunt_id: str, how: str, rng: random.Random | None = None) -> tuple[bool, str]:
    """One turn of the extraction. Returns (ok, what happened)."""
    h = find(c, hunt_id)
    if not h or not h.get("dig") or how not in ACTIONS:
        return False, "You're not digging."
    rng = rng or random.Random()
    d = h["dig"]
    a = ACTIONS[how]
    lines = []
    dmg = rng.randint(*a["dmg"])
    if how == "chisel" and d["next"] == "quake":
        dmg *= CHISEL_IN_QUAKE
    d["progress"] += a["gain"]
    if how == "brush":
        lines.append(f"🖌️ You brush the deposit away (-{dmg} integrity).")
    elif how == "chisel":
        lines.append(f"⛏️ You chisel hard (-{dmg} integrity" + (", the quake doubles it" if d["next"] == "quake"
                                                               else "") + ").")
    else:
        heal = rng.randint(8, 14)
        d["integrity"] = min(100, d["integrity"] + heal)
        d["braced"] = True
        lines.append(f"🪵 You brace the chamber (+{heal} integrity, the next tremor is softened).")
    d["integrity"] -= dmg
    if d["progress"] >= d["target"] and d["integrity"] > 0:
        h["has"] = True
        h.pop("dig")
        return True, "\n".join(lines + [f"🏺 **The {h['relic']} comes free!** Carry it back to "
                                        f"**{STATIONS[h['station']]['name']}**. If your ship is destroyed on the way, "
                                        "you lose it."])
    lo, hi = TREMORS[d["next"]]
    shake = rng.randint(lo, hi)
    if d.pop("braced", False):
        shake //= 2
    if shake:
        d["integrity"] -= shake
        lines.append({"calm": "The chamber settles", "tremor": "🌋 A tremor runs through the chamber",
                      "quake": "🌋 **The chamber quakes!**"}[d["next"]] + f" (-{shake} integrity).")
    if d["integrity"] <= 0:
        c.flags["relics"] = [x for x in active(c) if x["id"] != hunt_id]
        return True, "\n".join(lines + [f"💥 **The chamber collapses.** The {h['relic']} is crushed: the hunt is over."])
    _next_tremor(c, h, rng)
    d["log"] = lines
    return True, "\n".join(lines)


# 🏺 Relic Marks: collectors also pay in marks, good at any relic board's Collector's Exchange for Tech II blueprint
# copies (the only way to buy one: otherwise they come from invention or rare drops).
MARKS = {1: 2, 2: 5, 3: 10}  # per relic delivered, by signal tier
MARK_PRICE = 20  # marks for one Tech II blueprint copy
MARK_RUNS = 2  # × the runs an invented copy has (modules and charges: 4 runs, rigs: 2)


def marks(c) -> int:
    return c.flags.get("relic_marks", 0)


def exchange_plans() -> list[str]:
    """Tech II blueprints the Collector's Exchange sells, by name."""
    from .data import BLUEPRINTS
    from . import universe as U
    return sorted((b for b, v in BLUEPRINTS.items() if v.get("invented_from")), key=lambda b: U.product_name(b))


def buy_plan(c, bp_id: str) -> tuple[bool, str]:
    """Trade MARK_PRICE Relic Marks for a Tech II blueprint copy."""
    from .data import invent_runs
    if not c.docked:
        return False, "Dock at a station to use the Collector's Exchange."
    if bp_id not in exchange_plans():
        return False, "The collectors don't trade that."
    if marks(c) < MARK_PRICE:
        return False, f"That takes **{MARK_PRICE} Relic Marks** (you have {marks(c)}). Deliver relics to earn more."
    c.flags["relic_marks"] = marks(c) - MARK_PRICE
    line = U.grant_blueprint(c, (bp_id, "bpc", invent_runs(bp_id) * MARK_RUNS), shout=False)
    return True, f"🏺 **-{MARK_PRICE} Relic Marks** ({marks(c)} left).\n{line}"


def deliver(c) -> list[str]:
    """Hand in recovered relics at this station."""
    out = []
    for h in [x for x in active(c) if x.get("has") and x["station"] == c.docked]:
        c.gold += h["pay"]
        mk = MARKS[h["tier"]]
        c.flags["relic_marks"] = marks(c) + mk
        c.flags["relics"] = [x for x in active(c) if x["id"] != h["id"]]
        out.append(f"🏺 You hand the **{h['relic']}** to {h['who']}: **+{h['pay']:,} Cr** and **+{mk} Relic Marks** "
                   f"({marks(c)}: spend them at the 🏺 Collector's Exchange on the relic board)."
                   + earn_pp(c, "exploration", 2.0 * h["tier"]))
    return out


def lose_carried(c) -> list[str]:
    """Your ship died: relics in its hold are gone."""
    lost = [h for h in active(c) if h.get("has")]
    c.flags["relics"] = [x for x in active(c) if not x.get("has")]
    return [f"💔 The **{h['relic']}** went down with your ship." for h in lost]
