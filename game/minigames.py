"""Hacking and mining mini-games, played on a 4×5 grid of buttons.

Hacking (relic sites, once a day): your virus starts on one node and can only probe nodes next to ones it has
already opened. Empty nodes show how many steps away the core is, so you can home in on it. Firewalls cost
coherence (your virus's HP), restoration nodes give some back, data caches pay a little, and the core pays big
and ends the hack. Run out of coherence and the cache locks you out.

Mining (belts and ore anomalies): ore runs in veins, so rich rocks sit next to rich rocks. Each laser cycle
mines one rock and shows how rich it was. Volatile gas pockets burn extra cycles; mining next to one makes the
rock hiss. You get a fixed number of cycles.

Every action raises the local threat (faster in low security; not at all in 1.0 space). Each action, pirates
show up with a chance equal to the threat so far: the game ends, you keep what you got, and c.ambush is set to
the fight. Warp off any time to keep what you have.

Everything works on a Character and a random.Random, so it can be tested without Discord.
"""
import random
import time

from . import universe as U
from .data import COMMODITIES
from .professions import perk, practice

ROWS, COLS = 4, 5
CELLS = ROWS * COLS
MINE_UNIT = 12  # ore per richness point per laser cycle, at mining power 1.0
MINE_CYCLES = 8
FIREWALL_DMG = (22, 40)
RESTORE = 30
HACK_TABLE = [("data_cores", 2, 5), ("neural_lattice", 1, 3)]


def _rc(i: int) -> tuple[int, int]:
    return divmod(i, COLS)


def dist(a: int, b: int) -> int:
    (r1, c1), (r2, c2) = _rc(a), _rc(b)
    return abs(r1 - r2) + abs(c1 - c2)


def neighbours(i: int) -> list[int]:
    r, c = _rc(i)
    out = []
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        if 0 <= r + dr < ROWS and 0 <= c + dc < COLS:
            out.append((r + dr) * COLS + c + dc)
    return out


def _sec(c) -> float:
    return max(0.0, min(1.0, U.system(c).get("sec", 0.0)))


def hack_danger(c) -> float:
    """Loot multiplier for hacking: riskier space keeps richer caches."""
    if U.in_wormhole(c):
        return 3.0
    sec = U.system(c).get("sec", 1.0)
    return 1.0 if sec >= 0.5 else 1.6 if sec > 0.0 else 2.2


def _threat(c, game: dict, rng: random.Random) -> bool:
    """One action's worth of threat. True if pirates arrived (the game is over and c.ambush is set)."""
    quiet = min(0.6, perk(c, "hack_quiet")) if game["type"] == "hack" else 0
    game["threat"] = round(game["threat"] + U.threat_step(c) * (1 - quiet), 4)
    if game["threat"] > 0 and rng.random() < game["threat"]:
        c.game = None
        c.ambush = U.ambush_site(c, "ambush")
        return True
    return False


AMBUSHED = "\n🚨 **Pirates warp in on top of you!** You're tackled: fight your way out."


# ---------------------------------------------------------------- hacking
def start_hack(c, site: dict, now: float, rng: random.Random) -> tuple[bool, str]:
    if site.get("kind") != "relic":
        return False, "There's nothing to hack here."
    if c.transit or (c.mining and c.mining.get("afk")):
        return False, U.busy_reason(c)
    if not U.active_ship(c):
        return False, "You need a ship with a data analyzer."
    if U.site_done(c, site["anomaly"], now):
        return False, "You've already stripped this site today."
    U.mark_done(c, site["anomaly"], now)
    start = rng.choice([i for i in range(CELLS) if _rc(i)[0] in (0, ROWS - 1) or _rc(i)[1] in (0, COLS - 1)])
    core = rng.choice([i for i in range(CELLS) if dist(i, start) >= 4])
    free = [i for i in range(CELLS) if i not in (start, core)]
    rng.shuffle(free)
    sec = _sec(c)
    walls = 3 + (sec < 0.5) + (sec < 0.2)
    cells = ["empty"] * CELLS
    cells[start], cells[core] = "start", "core"
    for i in free[:walls]:
        cells[i] = "firewall"
    for i in free[walls:walls + 3]:
        cells[i] = "cache"
    cells[free[walls + 3]] = "restore"
    hp = round(60 + 40 * min(2.0, U.scan_strength(c)) + perk(c, "hack_hp"))
    c.game = {"type": "hack", "site": c.site, "name": site["name"], "cells": cells, "open": [start], "hp": hp,
              "max": hp, "threat": 0.0, "loot": {}, "log": "Your virus is in. Find the core."}
    return True, f"🔐 Analyzer linked to **{site['name']}**. Coherence {hp}."


def hack_clickable(game: dict) -> set[int]:
    opened = set(game["open"])
    return {n for i in opened for n in neighbours(i) if n not in opened}


def hack(c, i: int, rng: random.Random) -> tuple[bool, str]:
    """Probe node i. Returns (game over, message)."""
    g = c.game
    if not g or g["type"] != "hack":
        return True, "You're not hacking anything."
    if i not in hack_clickable(g):
        return False, "Your virus can only reach nodes next to ones it has opened."
    g["open"].append(i)
    kind = g["cells"][i]
    msg, over = "", False
    if kind == "firewall":
        dmg = round(rng.randint(*FIREWALL_DMG) * (1 - min(0.6, perk(c, "firewall_resist"))))
        if perk(c, "hack_shield") and not g.get("shielded"):
            g["shielded"], dmg = True, 0
        g["hp"] -= dmg
        msg = (f"🔥 Firewall! It burned **{dmg}** coherence" if dmg else "🛡️ Firewall! Your bypass slips past it")
        msg += " and purged your virus." if g["hp"] <= 0 else ", but it's down."
        if g["hp"] <= 0:
            over = True
            msg += " The cache locks you out."
    elif kind == "restore":
        g["hp"] = min(g["max"], g["hp"] + RESTORE)
        msg = f"➕ Restoration node: +{RESTORE} coherence."
    elif kind == "cache":
        item, lo, hi = rng.choice(HACK_TABLE)
        n = rng.randint(1, max(1, hi // 2))
        g["loot"][item] = g["loot"].get(item, 0) + n
        msg = f"💾 Data cache: {n} {COMMODITIES[item]['name']}."
    elif kind == "core":
        table = HACK_TABLE + ([("sleeper_relics", 1, 3)] if _sec(c) < 0.3 else [])
        for _ in range(2 + (perk(c, "hack_core") > 0)):
            item, lo, hi = rng.choice(table)
            g["loot"][item] = g["loot"].get(item, 0) + rng.randint(lo, hi)
        msg = "💠 **Core cracked!** The vault spills open."
        g["cracked"] = over = True
    else:
        core = g["cells"].index("core")
        msg = f"Empty node. The core is **{dist(i, core)}** step{'s' if dist(i, core) != 1 else ''} away."
    g["log"] = msg
    if over:
        return True, msg + finish(c, rng=None)
    if _threat(c, g, rng):
        return True, msg + AMBUSHED + _payout(c, g, "hack")
    return False, msg


# ---------------------------------------------------------------- mining
def start_mine(c, site: dict, rng: random.Random) -> tuple[bool, str]:
    if site.get("kind") not in ("belt", "ore"):
        return False, "Warp to an asteroid belt first."
    if c.transit or (c.mining and c.mining.get("afk")):
        return False, U.busy_reason(c)
    if not U.active_ship(c):
        return False, "You need a ship to mine."
    if not U.miner_power(U.active_ship(c)):
        return False, "No mining laser fitted. Dock and fit one (a Civilian Miner or Miner I) in the 🚀 Hangar."
    ore = site["ore"]
    if not U.licensed(c, ore):
        return False, f"You need a Mining license node to mine {COMMODITIES[ore]['name']}."
    if U.mining_power(c, ore) <= 0:
        return False, f"The {U.HULLS[U.active_ship(c)['hull']]['name']} can't mine: it has no mining hardpoints."
    if U.cargo_free(c) < COMMODITIES[ore]["vol"]:
        return False, "Your cargo hold is full."
    belt = site["kind"] == "belt"
    if belt and not U.belt_left(c.location, ore, time.time()):
        return False, (f"This belt is mined out for today: it regrows <t:{U.belt_regrows(time.time())}:R>. "
                       "Try another system.")
    centres = rng.sample(range(CELLS), 3 if site["kind"] == "ore" else 2)
    rich = []
    for i in range(CELLS):
        r = max(3 - dist(i, k) for k in centres)
        if r > 0 and rng.random() < 0.2:
            r -= 1
        rich.append(max(0, r))
    sec = _sec(c)
    gas = 1 + (sec < 0.5) + (sec < 0.2)
    lean = [i for i in range(CELLS) if rich[i] <= 1]
    rng.shuffle(lean)
    volatile = lean[:gas]
    mult = U.ORE_POCKET if site["kind"] == "ore" else 1.0
    unit = max(1, round(MINE_UNIT * U.mining_power(c, ore) * mult))
    cycles = MINE_CYCLES + int(perk(c, "mining_minutes") // 10)  # Extended Shifts: +1 laser cycle per node
    c.game = {"type": "mine", "site": c.site, "name": site["name"], "ore": ore, "rich": rich, "volatile": volatile,
              "mined": [], "cycles": cycles, "unit": unit, "threat": 0.0, "got": 0, "belt": belt,
              "log": "Lasers warm. Ore runs in veins: rich rock sits next to rich rock."}
    hull = U.hull_integrity(U.active_ship(c))
    warn = f" ⚠️ Your hull is at **{hull:.0%}**: a gas pocket could finish it." if hull < 0.4 else ""
    return True, f"⛏️ Lasers on **{site['name']}**: {cycles} cycles.{warn}"


def start_afk(c, site: dict, now: float, rng: random.Random) -> tuple[bool, str]:
    """Leave the lasers running: slower than playing (one game's worth per U.AFK_GAME_MINUTES), banked when you
    stop or warp off, for up to U.AFK_MAX_HOURS. Pirates can still find you in low security."""
    if c.mining and c.mining.get("afk"):
        return False, "Your lasers are already on auto-mine."
    ok, msg = start_mine(c, site, rng)  # same checks and the same laser strength as playing
    if not ok:
        return False, msg
    gank = U.gank_at(c, now, rng)  # outside high-sec, when gankers will find the rig (None: they won't)
    g, c.game = c.game, None
    c.mining = {"afk": True, "site": g["site"], "system": c.location, "ore": g["ore"], "start": now,
                "unit": g["unit"], "cycles": g["cycles"], "belt": g["belt"], "gank_at": gank}
    rate = round(60 / U.AFK_GAME_MINUTES * U.AFK_GAME_POINTS * g["cycles"] / 8 * g["unit"])
    return True, (f"🤖 Lasers on auto-mine at **{g['name']}**: about **{rate:,} {COMMODITIES[g['ore']]['name']}** an hour "
                  f"(playing the mining game is several times faster). They run up to {U.AFK_MAX_HOURS} hours; stop "
                  "them or warp off to bank the ore." + (
                      " ⚠️ **Gankers hunt unattended rigs out here.** If they find you, the lasers stop, you're "
                      "tackled, and you'll get a message: come back and fight them." if gank or U.sec_band(U.system(c)) != "high"
                      else " ⚠️ Pirates can find an unattended rig out here." if U.threat_step(c) > 0 else ""))


def mine(c, i: int, rng: random.Random) -> tuple[bool, str]:
    """Fire a laser cycle at rock i. Returns (game over, message)."""
    g = c.game
    if not g or g["type"] != "mine":
        return True, "You're not mining."
    if not 0 <= i < CELLS or i in g["mined"]:
        return False, "That rock is already mined out."
    g["mined"].append(i)
    g["cycles"] -= 1
    ore = COMMODITIES[g["ore"]]["name"]
    if i in g["volatile"]:
        g["cycles"] -= 2
        hit = U.gas_damage(c, rng)
        if U.damage_hull(c, hit):
            c.game = None
            lost, _ = U.die(c, time.time(), rng)
            return True, ("💥 **Gas pocket!** The flare rips through what was left of your hull and the ship breaks "
                          "apart. The blast scatters your cargo.\n" + U.death_note(c, lost))
        msg = (f"💥 **Gas pocket!** It flares across your hull (**-{hit:.0%}**, now "
               f"{U.hull_integrity(U.active_ship(c)):.0%}) and fries your lasers: 2 extra cycles lost.")
    else:
        r = g["rich"][i]
        want = r * g["unit"]
        now = time.time()
        stock = U.belt_left(c.location, g["ore"], now) if g.get("belt") else want
        got = U.add_cargo(c, g["ore"], min(want, stock)) if r else 0
        if g.get("belt") and got:
            U.belt_take(c.location, g["ore"], got, now)
        g["got"] += got
        msg = (["⬛ Barren rock.", f"🟫 Thin seam: **{got} {ore}**.", f"🟧 Good seam: **{got} {ore}**.",
                f"💎 **Rich vein: {got} {ore}!**"][r])
        if any(n in g["volatile"] for n in neighbours(i)):
            msg += " The rock hisses: there's gas nearby."
        if g.get("belt") and not U.belt_left(c.location, g["ore"], now):
            g["log"] = msg + " 🪨 That was the last of it: **the belt is mined out** for today."
            return True, g["log"] + finish(c)
        if r and got < want:
            g["log"] = msg + " Your hold is full."
            return True, g["log"] + finish(c)
    g["log"] = msg
    if g["cycles"] <= 0:
        return True, msg + "\nOut of laser cycles." + finish(c)
    if _threat(c, g, rng):
        return True, msg + AMBUSHED + _payout(c, g, "mine")
    return False, msg


# ---------------------------------------------------------------- ending
MINING_PRACTICE_CR = 20_000  # Mining rank: a point of practice per this much ore mined (at most 3 a run)


HACK_CR = (5_000, 10_000)  # credits found in a cracked core, in high-sec...
HACK_JACKPOT = (0.05, 50_000)  # ...or, this often, a jackpot. Both × the system's band pay (low ×2, null and wormholes ×3)


def hack_credits(c, rng: random.Random) -> str:
    """Credits from a cracked core. Returns a line for the player."""
    mult = U.band_pay(U.system(c))
    jackpot = rng.random() < HACK_JACKPOT[0]
    cr = round((HACK_JACKPOT[1] if jackpot else rng.randint(*HACK_CR)) * mult, -2)
    c.gold += cr
    if jackpot:
        from .brag import brag
        brag(c, f"hit a hacking **JACKPOT**: **{cr:,} Cr** from a cracked core in {U.system(c)['name']}")
    return (f"🎰💰 **JACKPOT!** The core held a dormant corporate account: **{cr:,} Cr** transferred."
            if jackpot else f"💰 The core held account codes: **{cr:,} Cr** transferred.")


def _payout(c, g: dict, kind: str) -> str:
    """Bank what the game earned (hack loot into the hold; mined ore is already there) and profession XP."""
    if kind == "hack":
        more = perk(c, "hack_loot")
        loot = {k: max(1, round(n * (1 + more) * hack_danger(c))) for k, n in g["loot"].items()}
        text = U.take_loot(c, loot) if loot else "Nothing recovered."
        found = U.roll_blueprint(U.area_level(c), random.Random(), U.BP_DROP_HACK[bool(g.get("cracked"))])
        plans = "\n" + U.grant_blueprint(c, found) if found else ""
        if g.get("cracked"):  # 💰 a cracked core spills its account codes
            plans += "\n" + hack_credits(c, random.Random())
        rank = practice(c, "hacking", 2.0 if g.get("cracked") else 0.5)  # rank, never PP
        return "\n" + text + plans + rank
    ore = COMMODITIES[g["ore"]]
    value = g["got"] * ore["price"]
    rank = practice(c, "mining", min(3.0, value / MINING_PRACTICE_CR)) if g["got"] else ""
    return f"\n⛏️ Mined **{g['got']:,} {ore['name']}** in all." + rank


def finish(c, rng=None) -> str:
    """Stop playing (warp off, out of cycles, core cracked): bank the haul. Returns a note."""
    g = c.game
    if not g:
        return ""
    c.game = None
    return _payout(c, g, g["type"])
