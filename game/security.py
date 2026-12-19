"""Security missions: ship fights for the factions, offered at their stations.

Each faction station posts a few missions every BOARD_HOURS hours, the same for every pilot. A mission has a level:
high-sec stations post levels 1-3; low-sec stations post levels 4-6 there, and levels 7-9 that send you into a
null-sec system a few jumps away (no faction keeps an office in null-sec). Accepting one puts a personal combat site
(your "mission pocket") in that system or a neighbouring one. Warp there and engage it like any combat site:
squadmates in the system can join the fight.

Level 1 missions are shared by everyone: when a pilot takes one it leaves the board for every pilot, and a fresh
level 1 mission turns up at another high-sec office (see the shared pool below). The pool resets when the boards
turn over. Win, and the faction pays credits and LP on top of the fight's own pay,
and your standing with them goes up (and down with their enemy, see universe.work_for).

Level 1 is for any armed ship (the Rustwing included), level 2 for a frigate, level 3 for a battlecruiser or a squad
of frigates, level 4 for a battleship; levels 5-9 climb from there (8 and 9 want marauders or a party). Everything here works on a Character and the time, so it can be tested
without Discord.
"""
import random

from . import universe as U
from .data import FACTIONS, STATIONS, SYSTEMS

BOARD_HOURS = 4
OFFERS = 6
MAX_ACTIVE = 2
DEADLINE_HOURS = 48
ENEMY_LEVEL = {1: 3, 2: 9, 3: 15, 4: 21, 5: 24, 6: 27, 7: 30, 8: 34, 9: 38}  # enemy ship level for each mission level
TOUGHNESS = {1: 1.04}  # level 1 hostiles hit and soak a little harder than open-space ones (about 3 wins in 4
# for a bare starter ship; their fast Reaver Scouts get ⚡ extra turns)
RECOMMENDED = {1: "any armed ship (a Rustwing will do)", 2: "a frigate", 3: "a battlecruiser, or frigates in a squad",
               4: "a battleship, or a squad", 5: "a battleship, or a squad", 6: "a battleship squad",
               7: "a battleship squad or a marauder", 8: "a marauder, or a battleship squad",
               9: "marauders or titans in a squad"}
CREDITS = {1: 1200, 2: 3500, 3: 11000, 4: 28000, 5: 45000, 6: 65000, 7: 60000, 8: 90000, 9: 135000}  # × band pay
BONUS_LP = {1: 20, 2: 35, 3: 70, 4: 120, 5: 170, 6: 230, 7: 300, 8: 380, 9: 480}
STANDING = {1: 0.08, 2: 0.15, 3: 0.25, 4: 0.4, 5: 0.5, 6: 0.6, 7: 0.7, 8: 0.8, 9: 0.9}
NAMES = {
    "pirate": ["Reaver Spotters", "Smuggler Interception", "Pirate Nest", "Stolen Freighter", "Raider Staging Post",
               "Blockade Runner", "Reaver Hideaway"],
    "drone": ["Rogue Drone Infestation", "Drone Hive Purge", "Feral Swarm", "Corrupted Sentries"],
}


DB = None  # the game database, for the shared level 1 pool (None in tests: kept in memory)
_POOL: dict | None = None


def attach(db) -> None:
    global DB, _POOL
    DB = db
    _POOL = db.world("secm_pool")


def pool(now: float) -> dict:
    """The shared level 1 pool for this board period: {"slot", "taken": [ids], "extra": {station: [missions]}}."""
    global _POOL
    slot = board_slot(now)
    if not _POOL or _POOL.get("slot") != slot:
        _POOL = {"slot": slot, "taken": [], "extra": {}, "n": 0}
    return _POOL


def _save_pool() -> None:
    if DB is not None:
        DB.set_world("secm_pool", _POOL)


def high_offices() -> list[str]:
    return sorted(sid for sid in STATIONS if office(sid) and SYSTEMS[STATIONS[sid]["system"]]["sec"] >= 0.5)


def _near(home: str) -> list[str]:
    return [home] + [g for g in SYSTEMS[home]["gates"] if (SYSTEMS[g]["sec"] >= 0.5) == (SYSTEMS[home]["sec"] >= 0.5)]


def _mission(rng: random.Random, mid: str, station_id: str, level: int) -> dict:
    theme = rng.choice(["pirate", "pirate", "drone"])
    home = STATIONS[station_id]["system"]
    deep = [n for n in sorted(SYSTEMS) if SYSTEMS[n]["sec"] <= 0 and not SYSTEMS[n].get("wh_class")
            and len(U.route(home, n) or [0] * 99) <= DEEP_JUMPS] if level >= DEEP_LEVEL else []
    system = rng.choice(deep or _near(home))
    pay = U.band_pay(SYSTEMS[system])  # low-sec ×2, null-sec ×3
    return {"id": mid, "faction": office(station_id), "station": station_id,
            "system": system, "level": level, "theme": theme, "name": rng.choice(NAMES[theme]),
            "credits": int(round(CREDITS[level] * pay * rng.uniform(0.85, 1.15), -1)), "lp": round(BONUS_LP[level] * pay)}


def fight_level(m: dict) -> int:
    """The enemy level a mission's fight has: its level's, but never below the system's floor (low-sec 20+,
    null-sec 30+)."""
    return max(ENEMY_LEVEL[m["level"]], U.danger_floor(SYSTEMS[m["system"]]))


def respawn(taken: dict, now: float, rng: random.Random | None = None) -> dict:
    """A level 1 mission was taken: post a fresh one at another high-sec office. Returns the new mission."""
    p = pool(now)
    rng = rng or random.Random()
    where = [s for s in high_offices() if s != taken["station"]]
    station = rng.choice(where)
    p["n"] = p.get("n", 0) + 1
    m = _mission(rng, f"r{p['slot'] % 10000}n{p['n']}", station, 1)
    p["extra"].setdefault(station, []).append(m)
    return m


def office(station_id: str) -> str | None:
    """The faction that posts security missions at this station (its owner), or None."""
    st = STATIONS.get(station_id)
    return st["owner"] if st and st.get("owner") in FACTIONS else None


def levels_at(station_id: str) -> list[int]:
    sec = SYSTEMS[STATIONS[station_id]["system"]]["sec"]
    if sec >= 0.5:
        return [1, 1, 1, 2, 2, 3]
    return [4, 5, 6, 7, 8, 9] if sec > 0 else [7, 7, 8, 8, 9]


DEEP_LEVEL = 7  # missions from here up are flown in null-sec
DEEP_JUMPS = 3  # ...in a null-sec system at most this many jumps from the office


def board_slot(now: float) -> int:
    return int(now // (BOARD_HOURS * 3600))


def offers(station_id: str, now: float) -> list[dict]:
    """This station's missions right now (the same for everyone until the board turns over). Level 1 missions
    someone took are gone for everyone; replacements posted here by the shared pool are added."""
    fac = office(station_id)
    if not fac:
        return []
    slot = board_slot(now)
    rng = random.Random(f"sec:{station_id}:{slot}")
    lv = levels_at(station_id)
    out = []
    for i in range(OFFERS):
        level = lv[i % len(lv)]
        out.append(_mission(rng, f"s{slot % 10000}{station_id[:4]}{i}", station_id, level))
    p = pool(now)
    out += p["extra"].get(station_id, [])
    return sorted((m for m in out if m["id"] not in p["taken"]), key=lambda m: m["level"])


def active(c) -> list[dict]:
    return c.flags.setdefault("secm", [])


def expire(c, now: float) -> list[str]:
    gone = [m for m in active(c) if m["deadline"] < now]
    c.flags["secm"] = [m for m in active(c) if m["deadline"] >= now]
    return [f"⌛ Security mission **{m['name']}** expired." for m in gone]


def accept(c, mission_id: str, now: float) -> tuple[bool, str]:
    expire(c, now)
    if not c.docked:
        return False, "Dock at a faction station to take its missions."
    m = next((x for x in offers(c.docked, now) if x["id"] == mission_id), None)
    if not m:
        return False, "That mission isn't on this board any more."
    if any(x["id"] == mission_id for x in active(c)) or mission_id in c.flags.get("secm_done", []):
        return False, "You've already taken that one."
    if len(active(c)) >= MAX_ACTIVE:
        return False, f"You can hold {MAX_ACTIVE} security missions at once. Finish or abandon one first."
    need = -1.0 if m["level"] <= 2 else 0.0 if m["level"] == 3 else 1.0
    if U.standing(c, m["faction"]) < need:
        return False, (f"The {FACTIONS[m['faction']]['short']} only give level {m['level']} missions to pilots at "
                       f"standing {need:+g} or better (you're at {U.standing(c, m['faction']):+.2f}).")
    active(c).append(dict(m, deadline=int(now + DEADLINE_HOURS * 3600)))
    where = SYSTEMS[m["system"]]["name"]
    msg = (f"🎯 Accepted **{m['name']}** (level {m['level']}). The site is in **{where}**: undock, "
           f"warp to it and engage. Bring {RECOMMENDED[m['level']]}.")
    if m["level"] == 1:  # shared: it leaves every board, and a new one turns up elsewhere
        pool(now)["taken"].append(m["id"])
        new = respawn(m, now)
        _save_pool()
        msg += f"\n-# A new level 1 mission was posted at {STATIONS[new['station']]['name']}."
    return True, msg


def abandon(c, mission_id: str) -> tuple[bool, str]:
    m = next((x for x in active(c) if x["id"] == mission_id), None)
    if not m:
        return False, "No such mission."
    c.flags["secm"] = [x for x in active(c) if x["id"] != mission_id]
    f = m["faction"]
    c.standing[f] = round(U.standing(c, f) - STANDING[m["level"]] / 2, 2)  # a small black mark
    return True, f"Abandoned **{m['name']}**. The {FACTIONS[m['faction']]['short']} are a little less impressed."


def site_for(m: dict) -> dict:
    """The combat site for an accepted mission (only its holder sees it in the warp list)."""
    foot = ["scrap_drone", "rogue_ai"] if m["theme"] == "drone" else ["space_pirate"]
    return {"id": f"mission:{m['id']}", "kind": "combat", "name": f"🎯 {m['name']}", "level": fight_level(m),
            "pay": 1.0, "mission": m["id"], "enemies": foot, "mission_level": m["level"],
            "toughness": TOUGHNESS.get(m["level"], 1.0)}


def sites_here(c) -> list[dict]:
    return [site_for(m) for m in active(c) if m["system"] == c.location]


def elsewhere(c) -> list[tuple[dict, str | None, int]]:
    """Your missions in other systems: (mission, the gate to take from here, jumps). Gate None: no route from here
    (e.g. in a wormhole)."""
    out = []
    for m in active(c):
        if m["system"] == c.location:
            continue
        path = U.route(c.location, m["system"]) if c.location in SYSTEMS else None
        out.append((m, path[0] if path else None, len(path) if path else 0))
    return out


def complete(c, mission_id: str) -> str:
    """Pay out a won mission to its holder. Returns a note ("" if they don't hold it)."""
    m = next((x for x in active(c) if x["id"] == mission_id), None)
    if not m:
        return ""
    c.flags["secm"] = [x for x in active(c) if x["id"] != mission_id]
    done = c.flags.setdefault("secm_done", [])
    done.append(mission_id)
    del done[:-20]
    from . import quests as Q
    Q.note(c, "secm")
    c.gold += m["credits"]
    c.gain_lp(m["lp"])
    lines = U.work_for(c, m["faction"], STANDING[m["level"]])
    return (f"🎯 **Mission complete: {m['name']}.** The {FACTIONS[m['faction']]['short']} pay **{m['credits']:,} Cr** "
            f"and **{m['lp']} LP**.\n" + " · ".join(lines))


def describe(m: dict, c=None) -> str:
    f = FACTIONS[m["faction"]]
    where = SYSTEMS[m["system"]]["name"]
    line = (f"{f['emoji']} **L{m['level']} · {m['name']}** in {where} · {m['credits']:,} Cr + {m['lp']} LP · "
            f"bring {RECOMMENDED[m['level']]}")
    if c is not None and U.active_ship(c):
        dot, word = U.fight_odds(c, fight_level(m))
        line += f" · {dot} {word} for your {U.active_ship(c)['name']}"
    if "deadline" in m:
        line += f" · due <t:{m['deadline']}:R>"
    return line
