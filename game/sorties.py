"""🤖 Sorties: send your ship out on its own while you're docked, and collect what it brings back.

Everything here can also be done by hand (fly to a site and fight, mine, salvage or scan), and doing it yourself
pays more. A sortie is the AFK way: pick a job and a length at any station, walk away, and collect later.

- ⚔️ Patrol: hunts pirates in this system. Credits like FIGHTS_PER_HOUR ship fights an hour, LP like LP_FIGHTS_PER_HOUR.
- ⛏️ Mining: runs the lasers at this system's best belt. Ore goes to this station's hangar.
- 🧲 Salvage: strips wrecks. Salvage goods go to this station's hangar.
- 🔭 Survey: scans for relic sites (uses a Scanner Probe an hour from the hold). Credits, and now and then Relic Marks.

The ship has to be your active ship and you stay docked: you can't undock or switch ships until it's back. Low-sec
and null-sec pay ×2 and ×3, but pirates can catch the ship: it comes back damaged (never destroyed) and early.
"""
import random

from .data import COMMODITIES, STATIONS, SYSTEMS

HOURS = (1, 2, 4, 8)
FIGHTS_PER_HOUR = 0.5  # a patrol pays credits like half a won ship fight an hour (by hand, a pilot does 20+)
LP_FIGHTS_PER_HOUR = 0.4  # ...and LP like 0.4 (harder sites and bigger hulls still pay more): LP is mostly for playing
MINE_SHARE = 0.75  # a mining sortie digs 3/4 of what auto-mining at the belt would (no flying there)
SURVEY_CR = 2500  # credits an hour from a survey in high-sec (×2 low, ×3 null)
MARK_CHANCE = 0.15  # chance an hour a survey also finds a relic worth Relic Marks
AMBUSH = {"high": 0.0, "low": 0.06, "null": 0.10, "wh": 0.12}  # chance an hour pirates catch the ship
MIN_HULL = 0.5  # the ship needs at least half its hull to go out
HAUL_CAP = 2500  # an AFK haul only takes parcels and loads: hold space past this doesn't pay (fly heavy freight yourself)
HAUL_BASE, HAUL_PER_M3 = 300, 1.2  # Cr an hour in high-sec: base + per m³ of hold used (×2 low, ×3 null); by hand a
#                                    Freight contract pays several times this
SALVAGE = {"high": "salvaged_parts", "low": "plundered_alloys", "null": "capital_wreckage", "wh": "sleeper_relics"}

KINDS = {
    "patrol": {"emoji": "⚔️", "name": "Patrol", "what": "hunt pirates in this system (credits and LP)"},
    "mine": {"emoji": "⛏️", "name": "Mining", "what": "mine this system's best belt (ore to this station)"},
    "salvage": {"emoji": "🧲", "name": "Salvage", "what": "strip wrecks (salvage to this station)"},
    "survey": {"emoji": "🔭", "name": "Survey", "what": "scan for relic sites (credits, sometimes Relic Marks)"},
    "haul": {"emoji": "🚚", "name": "Haul freight", "what": "run small freight contracts nearby (credits; slow)"},
}


def current(c) -> dict | None:
    return c.flags.get("sortie")


def away(c) -> str | None:
    """Why you can't fly right now because your ship is out, or None."""
    s = current(c)
    if not s:
        return None
    return (f"Your **{s['ship']}** is out on a {KINDS[s['kind']]['emoji']} {KINDS[s['kind']]['name']} sortie: "
            "collect it (or recall it) from 🤖 Sorties first.")


def _band(station: str) -> str:
    from . import universe as U
    return U.sec_band(SYSTEMS[STATIONS[station]["system"]])


def _ore(c, station: str) -> str | None:
    """The most valuable ore in this system's belts that you're licensed to mine."""
    from . import universe as U
    belts = SYSTEMS[STATIONS[station]["system"]].get("belts", [])
    ok = [o for o in belts if U.licensed(c, o) and U.mining_power(c, o) > 0]
    return max(ok, key=lambda o: COMMODITIES[o]["price"]) if ok else None


def _probes(c) -> int:
    return c.cargo.get("probes", 0)


def plan(c, kind: str) -> tuple[dict | None, str]:
    """What a sortie of this kind would earn an hour from here: (rates, "") or (None, why not)."""
    from . import universe as U
    from .combat import merc_lp
    from .minigames import MINE_CYCLES, MINE_UNIT
    if kind not in KINDS:
        return None, "No such sortie."
    st = c.docked
    ship = U.active_ship(c)
    if not st or not ship:
        return None, "Dock with a ship of your own to send it out."
    band = _band(st)
    sysd = SYSTEMS[STATIONS[st]["system"]]
    pay = U.band_pay(sysd)
    floor = U.danger_floor(sysd)
    lv = U.ship_level(c)
    if kind == "patrol":
        if lv <= 0:
            return None, "Your ship has no weapons to patrol with. Fit some in the 🔧 Hangar."
        if lv < floor - 3:
            return None, (f"Pirates here are level **{floor}+** and your ship rates **{lv}**: it wouldn't survive a "
                          "patrol. Try a safer system or a bigger ship.")
        level = max(floor, min(lv, floor + 8 if floor else lv))
        hp = U.hull_pay(c)
        return {"cr": round(FIGHTS_PER_HOUR * U.ship_bounty(level) * pay * hp),
                "lp": round(LP_FIGHTS_PER_HOUR * merc_lp(1, pay, level) * hp), "level": level}, ""
    if kind == "mine":
        if not U.miner_power(ship):
            return None, "No mining laser fitted. Fit one (a Civilian Miner or Miner I) in the 🔧 Hangar."
        ore = _ore(c, st)
        if not ore:
            return None, "There's no belt here your ship (and your Mining licenses) can mine."
        unit = max(1, round(MINE_UNIT * U.mining_power(c, ore)))
        n = 60 / U.AFK_GAME_MINUTES * U.AFK_GAME_POINTS * MINE_CYCLES / 8 * unit * MINE_SHARE
        return {"ore": ore, "n": max(1, round(n))}, ""
    if kind == "salvage":
        item = SALVAGE[band]
        level = max(floor, min(max(lv, 1), floor + 8 if floor else max(lv, 1)))
        value = 0.5 * U.ship_bounty(level) * pay * U.hull_pay(c)  # about half a fight's bounty an hour, as goods
        return {"item": item, "n": max(1, round(value / COMMODITIES[item]["price"]))}, ""
    if kind == "survey":
        if _probes(c) < 1:
            return None, "A survey uses a Scanner Probe an hour: load some into your hold (📈 Market → Equipment)."
        return {"cr": round(SURVEY_CR * pay), "marks": {"high": 2, "low": 5}.get(band, 10)}, ""
    if kind == "haul":
        if "market" not in STATIONS[st]["services"]:
            return None, "Freight runs from stations with a market."
        if any(c.cargo.values()):
            return None, "Empty your hold first (📦 Cargo): the shippers want all of it."
        hold = min(HAUL_CAP, int(U.cargo_free(c)))
        if hold < 100:
            return None, "Your ship's hold is too small to haul freight."
        return {"cr": round((HAUL_BASE + hold * HAUL_PER_M3) * pay), "hold": hold}, ""
    return None, "No such sortie."


def describe(c, kind: str) -> str:
    """One line on what a sortie of this kind pays an hour from here."""
    rates, why = plan(c, kind)
    k = KINDS[kind]
    if not rates:
        return f"{k['emoji']} **{k['name']}**: ❌ {why}"
    if kind == "patrol":
        pays = f"about **{rates['cr']:,} Cr** and **{rates['lp']:,} LP** an hour (enemy level {rates['level']})"
    elif kind == "mine":
        pays = f"about **{rates['n']:,} {COMMODITIES[rates['ore']]['name']}** an hour"
    elif kind == "salvage":
        pays = f"about **{rates['n']:,} {COMMODITIES[rates['item']]['name']}** an hour"
    elif kind == "haul":
        pays = f"about **{rates['cr']:,} Cr** an hour ({rates['hold']:,} m³ of hold used, up to {HAUL_CAP:,})"
    else:
        pays = (f"about **{rates['cr']:,} Cr** an hour, plus a {MARK_CHANCE:.0%} chance an hour of "
                f"**{rates['marks']} Relic Marks** (1 probe an hour)")
    return f"{k['emoji']} **{k['name']}**: {pays}."


def send(c, kind: str, hours: int, now: float) -> tuple[bool, str]:
    from . import universe as U
    if current(c):
        return False, away(c)
    if hours not in HOURS:
        return False, "Pick 1, 2, 4 or 8 hours."
    if c.flags.get("exp") or c.game or c.transit:
        return False, U.busy_reason(c) or "Finish what you're doing first."
    rates, why = plan(c, kind)
    if not rates:
        return False, why
    ship = U.active_ship(c)
    if U.hull_integrity(ship) < MIN_HULL:
        return False, f"Your hull is at **{U.hull_integrity(ship):.0%}**: repair it (🛠️) before sending it out."
    if kind == "survey" and _probes(c) < hours:
        return False, f"A {hours}-hour survey needs **{hours}** Scanner Probes in your hold; you have {_probes(c)}."
    c.flags["sortie"] = {"kind": kind, "hours": hours, "start": now, "station": c.docked, "ship": ship["name"],
                         "band": _band(c.docked), "rates": rates, "seed": random.randrange(1 << 30)}
    if kind == "survey":
        U.take_cargo(c, "probes", hours)
    risk = AMBUSH[_band(c.docked)]
    warn = (f" ⚠️ Pirates hunt out here: about a {risk:.0%} chance an hour they catch it. It always gets home, but "
            "damaged and early." if risk else "")
    return True, (f"🤖 Your **{ship['name']}** heads out on a **{hours}-hour** {KINDS[kind]['emoji']} "
                  f"{KINDS[kind]['name']} sortie. Back <t:{int(now + hours * 3600)}:R>.{warn}")


def _outcome(s: dict, hours_done: float) -> tuple[float, float]:
    """(hours actually worked, hull damage taken) for a sortie, rolled the same way every time."""
    rng = random.Random(s["seed"])
    risk = AMBUSH.get(s["band"], 0.0)
    for h in range(int(hours_done)):
        if rng.random() < risk:  # caught: limps home after this hour, hurt
            return h + 0.5, rng.uniform(0.2, 0.45)
    return hours_done, 0.0


def finishes(c) -> float | None:
    s = current(c)
    return s["start"] + s["hours"] * 3600 if s else None


def ready(c, now: float) -> bool:
    s = current(c)
    if not s:
        return False
    worked, dmg = _outcome(s, s["hours"])
    return now >= s["start"] + worked * 3600 if dmg else now >= finishes(c)


def status(c, now: float) -> str | None:
    s = current(c)
    if not s:
        return None
    k = KINDS[s["kind"]]
    st = STATIONS[s["station"]]["name"]
    if ready(c, now):
        return f"{k['emoji']} Your **{s['ship']}** is back from its {k['name']} sortie at **{st}**: collect it!"
    return (f"{k['emoji']} Your **{s['ship']}** is out on a {k['name']} sortie from **{st}**, back "
            f"<t:{int(finishes(c))}:R>.")


def collect(c, now: float, recall: bool = False) -> tuple[bool, str]:
    """Bring the ship home and pay out. recall: call it back early (pays only the whole hours it finished)."""
    from . import relichunt as RH
    from . import universe as U
    s = current(c)
    if not s:
        return False, "No ship is out on a sortie."
    if c.docked != s["station"]:
        return False, f"Your ship comes back to **{STATIONS[s['station']]['name']}**: dock there to collect it."
    if not ready(c, now) and not recall:
        return False, f"Your ship is still out: back <t:{int(finishes(c))}:R>. (Or recall it early.)"
    elapsed = min(s["hours"], (now - s["start"]) / 3600)
    worked, dmg = _outcome(s, s["hours"])
    if recall and elapsed < worked:
        worked, dmg = float(int(elapsed)), 0.0  # called back before pirates found it
    r, k = s["rates"], s["kind"]
    lines = []
    if k == "patrol":
        cr, lp = round(r["cr"] * worked), round(r["lp"] * worked)
        c.gold += cr
        c.gain_lp(lp)
        lines.append(f"**{cr:,} Cr** and **{lp:,} LP**")
    elif k in ("mine", "salvage"):
        item = r.get("ore") or r.get("item")
        n = int(r["n"] * worked)
        if n:
            hangar = c.stash.setdefault(s["station"], {})
            hangar[item] = hangar.get(item, 0) + n
        lines.append(f"**{n:,} {COMMODITIES[item]['name']}** (in this station's hangar)")
    elif k == "haul":
        cr = round(r["cr"] * worked)
        c.gold += cr
        lines.append(f"**{cr:,} Cr** from freight runs")
    else:
        cr = round(r["cr"] * worked)
        c.gold += cr
        rng = random.Random(s["seed"] + 1)
        marks = sum(r["marks"] for _ in range(int(worked)) if rng.random() < MARK_CHANCE)
        if marks:
            c.flags["relic_marks"] = RH.marks(c) + marks
        lines.append(f"**{cr:,} Cr**" + (f" and **{marks} Relic Marks**" if marks else ""))
    del c.flags["sortie"]
    ship = U.active_ship(c)
    hurt = ""
    if dmg and ship:
        ship["dmg"] = round(min(0.95, ship.get("dmg", 0.0) + dmg), 4)
        hurt = (f" 🏴‍☠️ Pirates caught it {worked:g} hours in: it limped home with the hull at "
                f"**{U.hull_integrity(ship):.0%}**. Repair it before the next run.")
    head = "📡 Recalled early." if recall and not dmg else "🤖 Sortie complete."
    return True, f"{head} {KINDS[k]['emoji']} {s['ship']} brought back {lines[0]}.{hurt}"
