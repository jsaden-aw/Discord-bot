"""Expeditions on foot: derelict ships, abandoned stations and planetary distress calls.

Derelicts (known space): there are always 2 small, 2 medium and 2 large derelict ships drifting in highsec, in
lowsec and in nullsec, each in a random system of that security band. They move every DERELICT_HOURS.
Abandoned stations (wormhole space): every J-system has one, rotating every STATION_HOURS; the higher the class, the
likelier it's a large one. Stations are like derelicts but bigger, richer and more dangerous.

Inside you explore on foot, room by room: each room shows 2-3 doors with what you can make out behind them (the
hints are usually right). Behind a door: loot, a hazard (gas explosions, arcing power lines, hull breaches),
pirates already stripping the place (a fight on foot), survivors (help them out and they may reward you when you
escape, or only thank you; or rob them), or nothing. Your HP carries over from room to room; 🧪 supplies heal
between rooms. Leave whenever you like and keep what you found. The last room is the vault: a hard fight and the
best haul. If you die you wake in your clone and lose what you were carrying out. Your ship is flown back to your clone.
Each pilot can explore each wreck once.

Planetary distress calls: settlements on planets across known space send out calls for help that last
DISTRESS_HOURS. Fly to the system, warp to the planet and go down: 3-5 stages of defending the settlement, where you
choose how to fight each one (hold the line, flank through the ruins, or evacuate civilians). Win the last stage
and the settlement pays (more for every group of civilians you got out). Leave early and you only keep the loot.

Everything here is a function of time, the character and a random.Random, so it can be tested without Discord.
"""
import random

from . import jspace as J
from . import universe as U
from .combat import Fighter, event_sp, pick_enemies, rewards_for, run_battle
from .character import MAX_SUPPLY
from .data import COMMODITIES, ITEMS, STATIONS, SYSTEMS, WORMHOLE
from .professions import earn_pp

DERELICT_HOURS = 6
STATION_HOURS = 12
DISTRESS_HOURS = 4
DISTRESS_PER_SLOT = 5
SIZES = ["small", "small", "medium", "medium", "large", "large"]
BAND_LEVEL = {"high": 3, "low": 20, "null": 30}
SIZE_PLUS = {"small": 0, "medium": 3, "large": 6}  # levels above the band's base, by size
SIZE_FIGHT = {"small": 0.85, "medium": 1.0, "large": 1.3}  # and bigger wrecks field bigger groups
ROOMS = {(False, "small"): 4, (False, "medium"): 6, (False, "large"): 8,  # derelict ships
         (True, "small"): 6, (True, "medium"): 9, (True, "large"): 12}  # abandoned stations
STATION_ODDS = {"1": (70, 25, 5), "2": (55, 35, 10), "3": (40, 40, 20), "4": (25, 45, 30), "5": (15, 40, 45),
                "6": (10, 30, 60)}  # small / medium / large, by wormhole class
BAND_PAY = {"high": 1.0, "low": 2.0, "null": 3.0}
SIZE_PAY = {"small": 1.0, "medium": 1.3, "large": 1.7}
SHIP_NAMES = {"small": ["Derelict Hauler", "Gutted Shuttle", "Drifting Courier"],
              "medium": ["Abandoned Frigate", "Silent Cruiser", "Scuttled Freighter"],
              "large": ["Dead Battleship", "Broken Carrier", "Ghost Dreadnought"]}
STATION_NAMES = {"small": ["Abandoned Outpost", "Dark Relay Post"], "medium": ["Derelict Research Station",
                                                                              "Silent Refinery Platform"],
                 "large": ["Dead Orbital Citadel", "Forsaken Sleeper Spire"]}
LOOT = {"high": [("salvaged_parts", 4, 12), ("data_cores", 1, 2)],
        "low": [("salvaged_parts", 6, 16), ("reaver_tags", 2, 5), ("data_cores", 1, 3), ("plundered_alloys", 4, 12),
                ("contraband_isotopes", 1, 3)],
        "null": [("reaver_tags", 3, 8), ("data_cores", 2, 4), ("neural_lattice", 1, 2), ("capital_wreckage", 3, 8),
                 ("black_box_cores", 1, 2)],
        "j": [("sleeper_relics", 1, 3), ("neural_lattice", 1, 3), ("data_cores", 2, 5)]}
SUPPLY_FIND = ["med_gel", "med_gel", "trauma_kit", "purge_shot"]

# ---------------------------------------------------------------- what's behind a door
EVENTS = {"loot": 30, "hazard": 20, "pirates": 25, "survivor": 10, "empty": 15}
STATION_EVENTS = {"loot": 30, "hazard": 18, "pirates": 30, "survivor": 12, "empty": 10}
HINTS = {"loot": ["📦 crates stacked against the hatch", "🔒 a sealed cargo bulkhead", "💰 a ransacked locker room"],
         "hazard": ["🔥 it smells of leaking gas", "⚡ sparks dance across the frame", "🌬️ a hiss of escaping air"],
         "pirates": ["🔊 voices and the clank of tools", "👣 fresh bootprints in the dust", "🔦 torchlight moving"],
         "survivor": ["📡 a weak distress beacon", "🩸 a trail of blood", "🚪 someone barricaded this door"],
         "empty": ["🌑 a dark, silent corridor", "🧊 frost on the walls", "🪦 nothing but old debris"]}
HINT_TRUE = 0.7  # how often a door's look matches what's behind it
HAZARDS = [("💥 A gas pocket ignites as you step in!", 0.08, 0.18),
           ("⚡ A live power line arcs through you.", 0.05, 0.12),
           ("🌬️ A hull breach blows open: you claw your way through the vacuum.", 0.08, 0.16)]
# fight strength, as a share of a normal fight on foot (guild job stages are about 0.45: HP carries over here too)
FIGHT = {"pirates": 0.42, "vault": 0.7, "rob": 0.25, "hold": 0.45, "flank": 0.32, "evac": 0.28, "boss": 0.7}
STATION_FIGHT = 1.15  # abandoned stations hit harder
SURVIVOR_NAMES = ["a wounded engineer", "two frightened deckhands", "a stranded pilot", "a scavenger with a broken leg",
                  "a family of salvagers", "a ship's medic"]
HELP_REWARD = 0.45  # chance a rescued survivor pays you when you escape
ROB_FIGHT = 0.25  # chance a robbed survivor pulls a gun


def band(system_id: str) -> str:
    sec = SYSTEMS[system_id]["sec"]
    return "high" if sec >= 0.5 else "low" if sec > 0 else "null"


def _rng(*key) -> random.Random:
    return random.Random(":".join(map(str, key)))


# ---------------------------------------------------------------- where they are
def derelicts(now: float) -> list[dict]:
    """Every derelict ship and abandoned station there is right now."""
    out = []
    slot = int(now // (DERELICT_HOURS * 3600))
    for b in ("high", "low", "null"):
        pool = sorted(k for k in SYSTEMS if band(k) == b)
        rng = _rng("derelict", b, slot)
        names = {s: rng.sample(SHIP_NAMES[s], 2) for s in SHIP_NAMES}  # no two alike in a band
        for k, size in enumerate(SIZES):
            out.append({"id": f"dk-{b}-{slot}-{k}", "system": rng.choice(pool), "size": size, "station": False,
                        "band": b, "name": names[size].pop(),
                        "level": BAND_LEVEL[b] + SIZE_PLUS[size], "until": (slot + 1) * DERELICT_HOURS * 3600})
    jslot = int(now // (STATION_HOURS * 3600))
    for j, s in J.JSYS.items():
        rng = _rng("abandoned", j, jslot)
        size = rng.choices(["small", "medium", "large"], STATION_ODDS[s["cls"]])[0]
        out.append({"id": f"dj-{j}-{jslot}", "system": j, "size": size, "station": True, "band": "j",
                    "name": rng.choice(STATION_NAMES[size]), "cls": s["cls"],
                    "level": 40 + 2 * int(s["cls"]) + SIZE_PLUS[size],
                    "until": (jslot + 1) * STATION_HOURS * 3600})
    return out


SETTLEMENTS = ["Harrow's Rest", "New Calder", "Brightfield", "Cinder Hollow", "Saltreach", "Port Ione", "Gallowmere",
               "Tessel Farms", "Redwater", "Hightower Camp", "Lowmarch", "Quietstone", "Emberfall", "Vashti's Landing"]
THREATS = {"pirates": "Pirates are raiding", "drones": "Rogue drones are swarming", "xeno": "Something from the deep "
           "caves is hunting", "reavers": "Reavers have landed at"}
THREAT_NAMES = {"pirates": "pirate raid", "drones": "rogue drone swarm", "xeno": "cave predators",
                "reavers": "Reaver landing"}
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]


def distress_calls(now: float) -> list[dict]:
    """The planetary distress calls out right now, across known space."""
    slot = int(now // (DISTRESS_HOURS * 3600))
    rng = _rng("distress", slot)
    systems = sorted(SYSTEMS)
    out = []
    for k in range(DISTRESS_PER_SLOT):
        sys_id = rng.choice(systems)
        b = band(sys_id)
        threat = rng.choice(sorted(THREATS))
        place = rng.choice(SETTLEMENTS)
        planet = f"{SYSTEMS[sys_id]['name']} {rng.choice(ROMAN)}"
        out.append({"id": f"pd-{slot}-{k}", "system": sys_id, "band": b, "planet": planet, "settlement": place,
                    "threat_name": THREAT_NAMES[threat],
                    "threat": threat, "stages": rng.randint(3, 5), "level": BAND_LEVEL[b] + rng.randint(0, 3),
                    "name": f"{place} on {planet}", "until": (slot + 1) * DISTRESS_HOURS * 3600})
    return out


def sites_here(c, now: float) -> list[dict]:
    """Derelicts and distress calls in your system, as warp targets."""
    out = []
    for d in derelicts(now):
        if d["system"] == c.location:
            icon = "🏚️" if d["station"] else "🛰️"
            out.append({"id": f"der:{d['id']}", "kind": "derelict", "name": f"{icon} {d['name']} ({d['size']})",
                        "derelict": d})
    if c.location in SYSTEMS:
        for p in distress_calls(now):
            if p["system"] == c.location:
                out.append({"id": f"pd:{p['id']}", "kind": "planet", "name": f"🪐 {p['planet']}: {p['settlement']}",
                            "call": p})
    return out


def nearby(c, now: float) -> tuple[list[tuple[dict, str | None, int]], list[tuple[dict, str | None, int]]]:
    """(distress calls, known-space derelicts), each with the gate to take from here and how many jumps.
    Only what you haven't done yet; derelicts within 4 jumps."""
    def way(sys_id):
        if sys_id == c.location:
            return None, 0
        path = U.route(c.location, sys_id) if c.location in SYSTEMS else None
        return (path[0], len(path)) if path else (None, -1)
    calls = [(p, *way(p["system"])) for p in distress_calls(now) if not done(c, p["id"])]
    wrecks = [(d, *way(d["system"])) for d in derelicts(now) if not d["station"] and not done(c, d["id"])]
    wrecks = [x for x in wrecks if 0 <= x[2] <= 4]
    return calls, sorted(wrecks, key=lambda x: x[2])


def done(c, eid: str) -> bool:
    return eid in c.flags.get("exp_done", [])


def _mark(c, eid: str) -> None:
    d = c.flags.setdefault("exp_done", [])
    d.append(eid)
    del d[:-80]


# ---------------------------------------------------------------- a run
def run(c) -> dict | None:
    return c.flags.get("exp")


def strand_check(c) -> str | None:
    """A run you can't get back to (you're no longer at it: an old bug let you jump away while on foot) ends now,
    as if you'd walked out: you keep what you were carrying. Returns a note, or None."""
    e = run(c)
    if not e:
        return None
    at = c.location == e.get("system") and not c.docked and (c.site == e["site"] if e.get("site") else True)
    if at and e.get("site", "").startswith("der:"):  # derelicts drift off on a schedule: is it still out there?
        import time
        at = any(f"der:{d['id']}" == e["site"] for d in derelicts(time.time()))
    if at:
        return None
    if e.get("over") == "dead":
        died(c)
        return f"🚪 Your expedition in **{e['name']}** is over."
    ok, msg = leave(c)
    if not ok:
        c.flags.pop("exp", None)
        return f"🚪 Your expedition in **{e['name']}** is over."
    return f"🚪 You'd left **{e['name']}** behind, so it's over: you keep what you carried out.\n{msg}"


def _pay(e: dict) -> float:
    mult = BAND_PAY.get(e["band"], 3.0 + 0.25 * int(e.get("cls") or 1)) * SIZE_PAY.get(e.get("size"), 1.3)
    return mult * (1.5 if e.get("station") else 1.0)


LEVEL_CAP = 6  # enemies scale up to your level, but never past the site's own level + this


def _level(c, e: dict) -> int:
    """Enemy level aboard: the band's base scaled up toward your level (at most LEVEL_CAP above it), then the size
    step on top, so a large wreck is always tougher than a small one in the same place, at any level."""
    plus = SIZE_PLUS.get(e.get("size"), 0)
    base = e["level"] - plus
    return min(max(c.level, base), base + LEVEL_CAP) + plus


enemy_level = _level  # for the warp list


def _fighter(c) -> Fighter:
    return Fighter.from_character(c)


def start(c, site: dict, now: float) -> tuple[bool, str]:
    """Go aboard a derelict or down to a planet."""
    if run(c):
        return False, "You're already on an expedition."
    if c.docked or c.site != site["id"]:
        return False, "Warp to it first."
    busy = U.busy_reason(c)
    if busy:
        return False, busy
    d = site.get("derelict") or site.get("call")
    if done(c, d["id"]):
        return False, "You've already been through this one."
    f = _fighter(c)
    e = {"kind": site["kind"], "id": d["id"], "site": site["id"], "name": d["name"], "band": d["band"],
         "size": d.get("size"), "station": d.get("station", False), "cls": d.get("cls"), "level": d["level"],
         "system": d["system"], "hp": f.max_hp, "max": f.max_hp, "room": 0, "haul": {}, "cr": 0, "sp": 0,
         "rescued": [], "log": [], "seed": f"{d['id']}:{c.user_id}", "fights": 0}
    if site["kind"] == "planet":
        e.update(rooms=d["stages"], threat=d["threat"], settlement=d["settlement"], planet=d["planet"], saved=0)
        intro = (f"🪐 You set down outside **{d['settlement']}** on {d['planet']}. {THREATS[d['threat']]} the "
                 f"settlement. {d['stages']} stages to hold it; the settlement pays when it's safe.")
    else:
        e["rooms"] = ROOMS[(e["station"], e["size"])]
        intro = (f"🔦 You cycle the airlock of the **{d['name']}**. {e['rooms']} sections to the "
                 f"{'core' if e['station'] else 'vault'}. Leave whenever you like and keep what you carry out.")
    _mark(c, d["id"])
    e["doors"] = _doors(e)
    e["log"] = [intro]
    c.flags["exp"] = e
    return True, intro


def _doors(e: dict) -> list[dict]:
    rng = _rng(e["seed"], "room", e["room"])
    last = e["room"] >= e["rooms"] - 1
    if e["kind"] == "planet":
        if last:
            return [{"event": "boss", "label": "⚔️ Break the attack", "hint": "Their leader is at the gates."}]
        opts = [{"event": "hold", "label": "⚔️ Hold the line", "hint": "A straight fight at the barricades."},
                {"event": "flank", "label": "🧭 Flank through the ruins", "hint": "Fewer of them, but the ruins are "
                                                                                 "unstable."},
                {"event": "evac", "label": "🚑 Evacuate civilians", "hint": "Get a group out under fire. A light "
                                                                            "fight, a bigger reward."}]
        return rng.sample(opts, 2)
    if last:
        return [{"event": "vault", "label": "🔓 Force the core" if e["station"] else "🔓 Force the vault",
                 "hint": "The best haul, and whatever's guarding it."}]
    weights = STATION_EVENTS if e["station"] else EVENTS
    n = 3 if e["station"] or e["size"] != "small" else 2
    out = []
    for i in range(n):
        ev = rng.choices(list(weights), list(weights.values()))[0]
        look = ev if rng.random() < HINT_TRUE else rng.choice(list(HINTS))
        out.append({"event": ev, "label": f"Door {i + 1}", "hint": rng.choice(HINTS[look])})
    return out


def _loot(e: dict, rng: random.Random, mult: float = 1.0) -> list[str]:
    lines = []
    cr = round((40 + 12 * e["level"]) * _pay(e) * mult * rng.uniform(0.7, 1.3))
    e["cr"] += cr
    lines.append(f"💰 {cr:,} Cr")
    item, lo, hi = rng.choice(LOOT[e["band"]])
    n = max(1, round(rng.randint(lo, hi) * mult))
    e["haul"][item] = e["haul"].get(item, 0) + n
    lines.append(f"{n} {COMMODITIES[item]['name']}")
    if rng.random() < 0.25:
        s = rng.choice(SUPPLY_FIND)
        e["haul"]["sup:" + s] = e["haul"].get("sup:" + s, 0) + 1
        lines.append(f"🧪 a {ITEMS[s]['name']}")
    return lines


def _pool(e: dict) -> list[str]:
    if e["band"] == "j":
        return WORMHOLE["enemies"]
    return SYSTEMS[e["system"]]["enemies"]


def _fight(c, e: dict, rng: random.Random, scale: float, what: str) -> tuple[bool, list[str]]:
    """A fight on foot with the HP you have now. Returns (won, lines). Lost: e["over"] = "dead"."""
    f = _fighter(c)
    f.hp = max(1, min(f.max_hp, e["hp"]))
    lvl = _level(c, e)
    scale *= STATION_FIGHT if e.get("station") else 1.0
    scale *= SIZE_FIGHT.get(e.get("size"), 1.0)
    from . import crew as CREW  # 🧑‍🤝‍🧑 your sidekick comes along (fresh each fight), and the hostiles get a bit tougher
    crew = CREW.fill([c], 1)
    enemies = pick_enemies(lvl, 1, rng, [lvl], pool_ids=_pool(e), budget_scale=scale,
                           toughness=CREW.boost(crew, lvl))
    res = run_battle([f] + crew, enemies, seed=rng.randrange(10 ** 9))
    idx = next(i for i, x in enumerate(res.fighters) if x.user_id == c.user_id)
    hp = res.hp_after_round[-1][idx] if res.hp_after_round else f.hp
    names = ", ".join(x.name for x in enemies)
    lost = e["hp"] - hp
    e["fights"] += 1
    if res.winner != "players":
        e["hp"] = 0
        e["over"] = "dead"
        return False, [f"⚔️ {what}: **{names}**. You go down after {res.rounds} rounds."]
    e["hp"] = max(1, hp)
    sp = event_sp(lvl, 1, U.band_pay(U.system(c)))  # a one-time event: pays more than a guild job's fights
    e["sp"] += sp
    c.gain_sp(sp)
    _, gold = rewards_for(enemies)
    e["cr"] += gold
    drops = U.roll_loot([x.enemy_id for x in enemies], rng)
    for k, n in drops.items():
        e["haul"][k] = e["haul"].get(k, 0) + n
    loot = ", ".join(f"{n} {COMMODITIES[k]['name']}" for k, n in drops.items() if k in COMMODITIES)
    from . import wardrobe as WARDROBE  # 👕 a rare piece of clothing, or its blueprint
    found = WARDROBE.roll(c, lvl, rng)
    return True, [f"⚔️ {what}: **{names}**. Won in {res.rounds} rounds, -{max(0, lost):,} HP. "
                  f"+{sp} SP, +{gold} Cr" + (f", {loot}" if loot else "") + "."] + ([found] if found else [])


def choose(c, door: int, rng: random.Random | None = None) -> tuple[bool, str]:
    """Go through a door (derelicts) or pick how to fight a stage (planets)."""
    e = run(c)
    if not e or e.get("over"):
        return False, "You're not on an expedition."
    if e.get("survivor"):
        return False, "Deal with the survivors first."
    if not 0 <= door < len(e["doors"]):
        return False, "No such way forward."
    rng = rng or random.Random()
    d = e["doors"][door]
    ev = d["event"]
    lines = []
    if ev == "loot":
        lines.append("📦 You find a stash: " + ", ".join(_loot(e, rng)) + ".")
    elif ev == "empty":
        lines.append("🌑 Nothing here but dust and old scorch marks.")
        if rng.random() < 0.3:
            lines.append("…though a locker in the corner gives up " + ", ".join(_loot(e, rng, 0.5)) + ".")
    elif ev == "hazard":
        text, lo, hi = rng.choice(HAZARDS)
        dmg = round(e["max"] * rng.uniform(lo, hi))
        e["hp"] = max(1, e["hp"] - dmg)
        lines.append(f"{text} **-{dmg:,} HP**.")
    elif ev == "pirates":
        ok, out = _fight(c, e, rng, FIGHT["pirates"], "Pirates stripping the place")
        lines += out
        if ok:
            lines.append("They had already bagged some of it: " + ", ".join(_loot(e, rng, 0.6)) + ".")
    elif ev == "survivor":
        who = rng.choice(SURVIVOR_NAMES)
        e["survivor"] = who
        lines.append(f"🧍 You find **{who}**, hiding behind a barricade. They beg you to get them out.")
    elif ev == "vault":
        ok, out = _fight(c, e, rng, FIGHT["vault"], "Guarding the " + ("core" if e["station"] else "vault"))
        lines += out
        if ok:
            lines.append("🔓 Inside: " + ", ".join(_loot(e, rng, 3.0)) + ".")
            found = U.roll_blueprint(_level(c, e), rng, {"small": 0.05, "medium": 0.12, "large": 0.25}[e["size"]]
                                     * (1.5 if e["station"] else 1))
            if found:
                e["bp"] = list(found)
                lines.append("📜 …and a blueprint in a sealed case.")
            e["over"] = "cleared"
    # planets
    elif ev in ("hold", "flank", "evac", "boss"):
        scale = FIGHT[ev]
        if ev == "flank" and rng.random() < 0.5:
            text, lo, hi = rng.choice(HAZARDS[:1] + [("🪨 The ruins collapse around you.", 0.06, 0.15)])
            dmg = round(e["max"] * rng.uniform(lo, hi))
            e["hp"] = max(1, e["hp"] - dmg)
            lines.append(f"{text} **-{dmg:,} HP**.")
        what = {"hold": "At the barricades", "flank": "Through the ruins", "evac": "Covering the evacuation",
                "boss": "Their warband"}[ev]
        ok, out = _fight(c, e, rng, scale, what)
        lines += out
        if ok and ev == "evac":
            e["saved"] += 1
            lines.append("🚑 You get a group of civilians to the shelters.")
        if ok and ev == "hold":
            lines.append("They paid you in kind: " + ", ".join(_loot(e, rng, 0.5)) + ".")
        if ok and ev == "boss":
            e["over"] = "cleared"
    if not e.get("over"):
        e["room"] += 1
        if e["room"] >= e["rooms"]:
            e["over"] = "cleared"
        else:
            e["doors"] = _doors(e)
    e["log"] = lines
    return True, "\n".join(lines)


def survivor(c, how: str, rng: random.Random | None = None) -> tuple[bool, str]:
    """help / rob / leave the survivors you found."""
    e = run(c)
    if not e or not e.get("survivor"):
        return False, "There's nobody here."
    rng = rng or random.Random()
    who = e.pop("survivor")
    lines = []
    if how == "help":
        e["rescued"].append(who)
        lines.append(f"🤝 You patch up {who} and they follow you. Get them out alive.")
    elif how == "rob":
        cr = round((60 + 15 * e["level"]) * _pay(e) * rng.uniform(0.6, 1.2))
        e["cr"] += cr
        lines.append(f"🔫 You take what {who} had: **{cr:,} Cr**.")
        if rng.random() < ROB_FIGHT:
            ok, out = _fight(c, e, rng, FIGHT["rob"], f"{who.capitalize()} fight back")
            lines += out
    else:
        lines.append(f"🚶 You leave {who} where they are.")
    e["log"] = lines
    return True, "\n".join(lines)


def use_supply(c, item: str) -> tuple[bool, str]:
    e = run(c)
    if not e or e.get("over"):
        return False, "You're not on an expedition."
    use = ITEMS.get(item, {}).get("use", {})
    if not use.get("heal_pct"):
        return False, "That doesn't heal."
    if e["hp"] >= e["max"]:
        return False, "You're already at full health."
    if not c.take_supply(item):
        return False, f"You have no {ITEMS[item]['name']}."
    amt = min(e["max"] - e["hp"], max(1, round(e["max"] * use["heal_pct"])))
    e["hp"] += amt
    return True, f"🧪 {ITEMS[item]['name']}: +{amt:,} HP."


def leave(c, rng: random.Random | None = None) -> tuple[bool, str]:
    """Walk out with what you carry: credits, goods into your hold, supplies into your kit, and rescued survivors'
    thanks. A cleared planet pays the settlement's reward."""
    e = run(c)
    if not e:
        return False, "You're not on an expedition."
    if e.get("over") == "dead":
        return False, "You're dead."
    rng = rng or random.Random()
    lines = []
    if e["kind"] == "planet" and e.get("over") == "cleared":
        pay = round((300 + 60 * e["level"]) * BAND_PAY[e["band"]] * (1 + 0.3 * e["rooms"]) * (1 + 0.35 * e["saved"]))
        e["cr"] += pay
        lines.append(f"🏆 **{e['settlement']} is safe.** The settlement pays **{pay:,} Cr**"
                     + (f" (+{e['saved']} group{'s' if e['saved'] != 1 else ''} of civilians saved)." if e["saved"]
                        else "."))
        owners = [STATIONS[s]["owner"] for s in STATIONS if STATIONS[s].get("system") == e["system"]
                  and STATIONS[s].get("owner")]
        owner = max(set(owners), key=owners.count) if owners else None
        if owner:
            lines += U.work_for(c, owner, 0.05)
    for who in e["rescued"]:
        if rng.random() < HELP_REWARD:
            cr = round((150 + 30 * e["level"]) * _pay(e) * rng.uniform(0.8, 1.6))
            e["cr"] += cr
            if rng.random() < 0.15:
                found = U.roll_blueprint(_level(c, e), rng, 1.0)
                if found:
                    lines.append(f"🤝 {who.capitalize()} press a blueprint into your hands: "
                                 + U.grant_blueprint(c, found))
                    continue
            lines.append(f"🤝 {who.capitalize()} insist on paying you: **{cr:,} Cr**.")
        else:
            lines.append(f"🤝 {who.capitalize()} thank you, over and over. That's all they have.")
    from . import crew as CREW  # 👥 one survivor may ask to sign on with you
    for who in e["rescued"]:
        if rng.random() < CREW.DERELICT_JOIN:
            role = CREW.SURVIVOR_ROLES.get(who, "")
            why = f" ({who.replace('a ', 'the ', 1) if who.startswith('a ') else 'one of ' + who} you carried out)"
            ok, msg = (CREW.recruit_sidekick(c, role.split(":")[1], rng=rng, why=why) if role.startswith("sidekick:")
                       else CREW.recruit_crew(c, role or None, rng=rng, why=why))
            if ok:
                lines.append(msg)
            break
    if e["kind"] == "planet" and e.get("over") == "cleared" and e["saved"]:
        joined = CREW.maybe(c, CREW.PLANET_JOIN, "sidekick", rng, why=f", a {e['settlement']} militia volunteer")
        if joined:
            lines.append(joined)
    c.gold += e["cr"]
    left = []
    for k, n in e["haul"].items():
        if k.startswith("sup:"):
            item = k[4:]
            got = max(0, min(n, MAX_SUPPLY - c.supplies.get(item, 0)))
            if got:
                c.supplies[item] = c.supplies.get(item, 0) + got
            if got < n:
                c.gold += ITEMS[item]["price"] * (n - got) // 2
            continue
        fit = U.add_cargo(c, k, n) if U.active_ship(c) else 0
        if fit < n:
            left.append(f"{n - fit} {COMMODITIES[k]['name']}")
    if e.get("bp"):
        lines.append(U.grant_blueprint(c, tuple(e["bp"])))
    pp = "" if e["kind"] == "derelict" else earn_pp(c, "diplomacy", 1 + e["fights"] * 0.5)  # a call for help: a chore
    got = [f"**{e['cr']:,} Cr**"] + [f"{n} {COMMODITIES[k]['name']}" for k, n in e["haul"].items()
                                       if not k.startswith("sup:") and k in COMMODITIES]
    lines.insert(0, ("🚪 You make it out with " if e.get("over") != "cleared" or e["kind"] == "derelict"
                     else "🚪 You lift off with ") + ", ".join(got) + ".")
    if e["sp"]:
        lines.append(f"🧠 +{e['sp']:,} SP from the fights inside.")
    if left:
        lines.append("📦 No room in your hold for " + ", ".join(left) + ": you leave it behind.")
    if pp:
        lines.append(pp.strip())
    c.flags.pop("exp", None)
    return True, "\n".join(lines)


def died(c) -> None:
    """You fell inside: what you were carrying is gone (the caller handles the death itself)."""
    c.flags.pop("exp", None)
