"""Security missions: ship fights for the factions, offered at their stations.

Each faction station posts a few missions every BOARD_HOURS hours, the same for every pilot. A mission has a level:
high-sec stations post levels 1-3, low and null-sec stations levels 3-4. Accepting one puts a personal combat site
(your "mission pocket") in that system or a neighbouring one. Warp there and engage it like any combat site:
squadmates in the system can join the fight. Win, and the faction pays credits and LP on top of the fight's own pay,
and your standing with them goes up (and down with their enemy, see universe.work_for).

Level 1 is for any armed ship (the Rustwing included), level 2 for a frigate, level 3 for a battlecruiser or a squad
of frigates, level 4 for a battleship. Everything here works on a Character and the time, so it can be tested
without Discord.
"""
import random

from . import universe as U
from .data import FACTIONS, STATIONS, SYSTEMS

BOARD_HOURS = 4
OFFERS = 5
MAX_ACTIVE = 2
DEADLINE_HOURS = 48
ENEMY_LEVEL = {1: 3, 2: 9, 3: 15, 4: 21}  # enemy ship level for each mission level
RECOMMENDED = {1: "any armed ship (a Rustwing will do)", 2: "a frigate", 3: "a battlecruiser, or frigates in a squad",
               4: "a battleship, or a squad"}
CREDITS = {1: 900, 2: 3500, 3: 11000, 4: 28000}
BONUS_LP = {1: 15, 2: 35, 3: 70, 4: 120}
STANDING = {1: 0.08, 2: 0.15, 3: 0.25, 4: 0.4}
NAMES = {
    "pirate": ["Reaver Spotters", "Smuggler Interception", "Pirate Nest", "Stolen Freighter", "Raider Staging Post",
               "Blockade Runner", "Reaver Hideaway"],
    "drone": ["Rogue Drone Infestation", "Drone Hive Purge", "Feral Swarm", "Corrupted Sentries"],
}


def office(station_id: str) -> str | None:
    """The faction that posts security missions at this station (its owner), or None."""
    st = STATIONS.get(station_id)
    return st["owner"] if st and st.get("owner") in FACTIONS else None


def levels_at(station_id: str) -> list[int]:
    sec = SYSTEMS[STATIONS[station_id]["system"]]["sec"]
    return [1, 1, 2, 2, 3] if sec >= 0.5 else [3, 3, 4, 4, 4]


def board_slot(now: float) -> int:
    return int(now // (BOARD_HOURS * 3600))


def offers(station_id: str, now: float) -> list[dict]:
    """This station's missions right now (the same for everyone until the board turns over)."""
    fac = office(station_id)
    if not fac:
        return []
    slot = board_slot(now)
    rng = random.Random(f"sec:{station_id}:{slot}")
    home = STATIONS[station_id]["system"]
    near = [home] + [g for g in SYSTEMS[home]["gates"] if (SYSTEMS[g]["sec"] >= 0.5) == (SYSTEMS[home]["sec"] >= 0.5)]
    lv = levels_at(station_id)
    out = []
    for i in range(OFFERS):
        level = lv[i % len(lv)] if i < len(lv) else rng.choice(lv)
        theme = rng.choice(["pirate", "pirate", "drone"])
        out.append({"id": f"s{slot % 10000}{station_id[:4]}{i}", "faction": fac, "station": station_id,
                    "system": rng.choice(near), "level": level, "theme": theme, "name": rng.choice(NAMES[theme]),
                    "credits": int(round(CREDITS[level] * rng.uniform(0.85, 1.15), -1)), "lp": BONUS_LP[level]})
    return sorted(out, key=lambda m: m["level"])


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
    return True, (f"🎯 Accepted **{m['name']}** (level {m['level']}). The site is in **{where}**: undock, "
                  f"warp to it and engage. Bring {RECOMMENDED[m['level']]}.")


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
    return {"id": f"mission:{m['id']}", "kind": "combat", "name": f"🎯 {m['name']}", "level": ENEMY_LEVEL[m["level"]],
            "pay": 1.0, "mission": m["id"], "enemies": foot, "mission_level": m["level"]}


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
    c.gold += m["credits"]
    c.ap += m["lp"]
    lines = U.work_for(c, m["faction"], STANDING[m["level"]])
    return (f"🎯 **Mission complete: {m['name']}.** The {FACTIONS[m['faction']]['short']} pay **{m['credits']:,} Cr** "
            f"and **{m['lp']} LP**.\n" + " · ".join(lines))


def describe(m: dict, c=None) -> str:
    f = FACTIONS[m["faction"]]
    where = SYSTEMS[m["system"]]["name"]
    line = (f"{f['emoji']} **L{m['level']} · {m['name']}** in {where} · {m['credits']:,} Cr + {m['lp']} LP · "
            f"bring {RECOMMENDED[m['level']]}")
    if c is not None and U.active_ship(c):
        dot, word = U.fight_odds(c, ENEMY_LEVEL[m["level"]])
        line += f" · {dot} {word} for your {U.active_ship(c)['name']}"
    if "deadline" in m:
        line += f" · due <t:{m['deadline']}:R>"
    return line
