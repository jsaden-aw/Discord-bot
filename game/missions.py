"""Corp jobs: independent industrial corporations hire pilots. They pay credits and PP (profession points).

Mining, hacking, manufacturing, trading, scanning and salvaging themselves pay only in what they produce (ore,
loot, goods, credits). PP is the reward for chores somebody hired you for, and most of it comes from these jobs:

- ⛏️ Ferrocline (Mining): deliver ore or minerals here.
- 🏭 Halvorsen-Teague (Industry): manufacture something from a blueprint and deliver it here.
  (Research): a research commission: deliver a blueprint copy researched to a given level.
- 📦 Lantern Line (Trade): procure trade goods and deliver them here.
  (Navigation): [retired: hauling moved to the 🚚 Freight board] courier sealed crates (collateral,
  refunded on delivery).
- 🔐 Quietus (Hacking): recover data cores, neural lattice and Sleeper relics.
  (Salvaging): recover salvaged parts and reaver tags.

Each station with a corp office posts a few new jobs every BOARD_HOURS hours, the same for every pilot. You can
hold MAX_ACTIVE jobs at once. Everything works on a Character and the time, so it can be tested without Discord.
"""
import math
import random

from . import universe as U
from .data import BLUEPRINTS, COMMODITIES, ITEMS, PARTS, STATIONS, SYSTEMS, _load, _strip
from .professions import PP_PER_UNIT, PROF_INFO, earn_pp

CORPS: dict = _strip(_load("corps.json"))
BOARD_HOURS = 8
OFFERS = 3  # jobs per station per board
MAX_ACTIVE = 3
DEADLINE_HOURS = 48
COURIER_HOURS = 24
CRATES = "sealed_crates"
SALVAGE_ITEMS = ("salvaged_parts", "reaver_tags")  # Quietus jobs for these pay Salvaging PP, the rest Hacking
RESEARCH_SHARE = 0.35  # share of Halvorsen-Teague jobs that are research commissions (Research PP)
T2_SHARE = 0.12  # share of their build orders that want a Tech II module (invention first)


def _plans(t2: bool) -> list[str]:
    """Plans a build order can ask for: Tech I plans the industry offices sell (no structures, hulls, Xeno items or Tech III),
    or Tech II plans, which come only from invention."""
    out = []
    for b, bp in BLUEPRINTS.items():
        kind, pid, _ = bp["makes"]
        if (kind == "hull" or bp.get("drop_only") or (kind == "goods" and COMMODITIES[pid]["cat"] == "structure")
                or pid.startswith(("xeno_", "hive_"))):  # nor Xeno beacons and coordinates: they're endgame
            continue
        if bool(bp.get("invented_from")) == t2:
            out.append(b)
    return sorted(out)


T1_PLANS, T2_PLANS = _plans(False), _plans(True)


def corps_at(station_id: str) -> list[str]:
    return [cid for cid, corp in CORPS.items() if station_id in corp["stations"]]


def board_slot(now: float) -> int:
    return int(now // (BOARD_HOURS * 3600))


def _round(x: float, step: int = 10) -> int:
    return max(step, int(round(x / step)) * step)


def _value(mats: dict) -> float:
    return sum(COMMODITIES[m]["price"] * n for m, n in mats.items())


def product(bp_id: str) -> tuple[str, str, str]:
    """(kind, id, name) of what a blueprint makes."""
    kind, pid, _ = BLUEPRINTS[bp_id]["makes"]
    name = (COMMODITIES if kind == "goods" else PARTS if kind == "part" else ITEMS)[pid]["name"]
    return kind, pid, name


def _make(corp_id: str, station_id: str, rng: random.Random, oid: str) -> dict:
    corp = CORPS[corp_id]
    st = STATIONS[station_id]
    sys = SYSTEMS[st["system"]]
    job = {"id": oid, "corp": corp_id, "prof": corp["prof"], "station": station_id, "to": station_id}
    if corp["prof"] == "mining":
        nearby = set(sys["belts"])
        for g in sys["gates"]:
            nearby |= set(SYSTEMS[g]["belts"])
        ores = sorted(nearby) or ["veldite"]
        if rng.random() < 0.4:  # minerals instead of raw ore
            item = rng.choice(["tritan", "pyron", "mexal", "isogen"])
        else:
            item = rng.choice(ores)
        value = rng.uniform(1200, 4500)
        qty = _round(value / COMMODITIES[item]["price"], 10 if COMMODITIES[item]["price"] >= 1 else 50)
        value = qty * COMMODITIES[item]["price"]
        job.update(kind="deliver", item=item, qty=qty, reward=_round(value * rng.uniform(1.35, 1.6) + 100),
                   pp=2 + (value > 3000) + (COMMODITIES[item]["price"] >= 30),
                   title=f"Deliver {qty:,} {COMMODITIES[item]['name']}")
    elif corp["prof"] == "industry" and rng.random() < RESEARCH_SHARE:  # research commission
        bp = rng.choice(T1_PLANS)
        lvl = rng.choice([1, 1, 2, 2, 3])
        name = product(bp)[2]
        job.update(kind="bpc", prof="research", bp=bp, item=bp, lvl=lvl, qty=1,
                   reward=_round(BLUEPRINTS[bp]["price"] * (0.35 + 0.2 * lvl) + 400 * lvl), pp=1 + lvl,
                   title=f"Research commission: {name} plans, level {lvl}+")
    elif corp["prof"] == "industry":
        tech2 = rng.random() < T2_SHARE
        bp = rng.choice(T2_PLANS if tech2 else T1_PLANS)
        kind, pid, name = product(bp)
        made = BLUEPRINTS[bp]["makes"][2]
        qty = 1 if kind == "item" and ITEMS[pid]["slot"] != "supply" else min(4, made * rng.randint(1, 2)) if kind == "item" \
            else 1 if tech2 else made * rng.randint(1, 2)
        runs = math.ceil(qty / made)
        cost = (_value(BLUEPRINTS[bp]["mats"]) + BLUEPRINTS[bp]["fee"]) * runs
        job.update(kind="build", bp=bp, item=pid, made=kind, qty=qty, tech2=tech2,
                   reward=_round(cost * rng.uniform(1.5, 1.8) + 200 + BLUEPRINTS[bp]["minutes"] * 4
                                 + (1500 if tech2 else 0)),
                   pp=(4 if tech2 else 2 + bool(BLUEPRINTS[bp].get("needs"))),
                   title=f"Manufacture {qty} {name}" + (" (Tech II)" if tech2 else ""))
    elif corp["prof"] == "trade":
        if False:  # courier jobs moved to the 🚚 Freight board (kept so held courier jobs still finish)
            dests = [sid for sid, s2 in STATIONS.items() if s2["system"] != st["system"]
                     and 1 <= len(U.route(st["system"], s2["system"]) or []) <= 4]
            dest = rng.choice(sorted(dests))
            jumps = len(U.route(st["system"], STATIONS[dest]["system"]))
            vol = rng.choice([40, 60, 80, 120, 160])
            risk = 1 + (1 - min(1.0, SYSTEMS[STATIONS[dest]["system"]]["sec"])) * 1.5
            job.update(kind="courier", prof="navigation", item=CRATES, qty=vol, to=dest, collateral=_round(vol * 25),
                       reward=_round((150 + 110 * jumps + vol * 2) * risk), pp=1 + (jumps >= 3) + (risk > 1.8),
                       hours=COURIER_HOURS,
                       title=f"Courier {vol} m³ of sealed crates to {STATIONS[dest]['name']} ({jumps} jump{'s' if jumps > 1 else ''})")
        else:  # procurement: buy (or find) goods and bring them here
            goods = [i for i, info in COMMODITIES.items() if info["cat"] == "trade" and not info.get("colony") and i not in sys["exports"]]
            item = rng.choice(sorted(goods))
            qty = _round(rng.uniform(1500, 5000) / COMMODITIES[item]["price"], 5)
            value = qty * COMMODITIES[item]["price"]
            job.update(kind="deliver", item=item, qty=qty, reward=_round(value * rng.uniform(1.25, 1.45) + 100),
                       pp=2 + (value > 3500), title=f"Procure {qty:,} {COMMODITIES[item]['name']}")
    else:  # hacking: salvage, data cores and relics
        item = rng.choice(["salvaged_parts", "reaver_tags", "data_cores", "data_cores", "neural_lattice", "sleeper_relics"])
        qty = max(1, _round(rng.uniform(600, 2200) / COMMODITIES[item]["price"], 1))
        value = qty * COMMODITIES[item]["price"]
        job.update(kind="deliver", item=item, qty=qty, reward=_round(value * rng.uniform(1.5, 1.8) + 120),
                   prof="salvaging" if item in SALVAGE_ITEMS else "hacking",
                   pp=1 + (item in ("neural_lattice", "sleeper_relics") + SALVAGE_ITEMS) + (value > 1500),
                   title=f"Recover {qty:,} {COMMODITIES[item]['name']}")
    return job


def offers(station_id: str, now: float) -> list[dict]:
    """The jobs posted at a station right now (the same for everyone until the board refreshes)."""
    corps = corps_at(station_id)
    if not corps:
        return []
    slot = board_slot(now)
    rng = random.Random(f"corp-jobs:{station_id}:{slot}")
    out = []
    for i in range(OFFERS):
        corp_id = corps[i % len(corps)] if i < len(corps) else rng.choice(corps)
        out.append(_make(corp_id, station_id, rng, f"{station_id}-{slot}-{i}"))
    return out


def taken(c, job_id: str) -> bool:
    return job_id in c.done or any(m["id"] == job_id for m in c.missions)


# ---------------------------------------------------------------- accepting, delivering, giving up
def accept(c, job_id: str, now: float) -> tuple[bool, str]:
    if not c.docked:
        return False, "Dock at the station that posted the job."
    job = next((j for j in offers(c.docked, now) if j["id"] == job_id), None)
    if not job:
        return False, "That job has been taken off the board."
    if taken(c, job_id):
        return False, "You've already taken that job."
    if len(c.missions) >= MAX_ACTIVE:
        return False, f"You can hold {MAX_ACTIVE} corp jobs at once."
    if job["kind"] == "courier":
        if not U.active_ship(c):
            return False, "You need a ship to haul crates."
        if U.cargo_free(c) < job["qty"] * COMMODITIES[CRATES]["vol"]:
            return False, f"You need {job['qty']} m³ of free cargo space."
        if c.gold < job["collateral"]:
            return False, f"Lantern Line wants {job['collateral']:,} Cr collateral, refunded on delivery."
        c.gold -= job["collateral"]
        U.add_cargo(c, CRATES, job["qty"])
    job = dict(job, accepted=now, expires=now + job.get("hours", DEADLINE_HOURS) * 3600)
    c.missions.append(job)
    c.done[job_id] = U.day_of(now) + 3  # keeps it off your board until long after it's gone
    corp = CORPS[job["corp"]]
    where = "" if job["to"] == c.docked else f" Deliver to **{STATIONS[job['to']]['name']}**."
    return True, f"{corp['emoji']} Accepted for {corp['short']}: **{job['title']}**.{where} Due <t:{int(job['expires'])}:R>."


def _copies(c, job: dict) -> list[dict]:
    """Your blueprint copies that satisfy a research commission (not busy in a job)."""
    return [b for b in c.bps if b["kind"] == "bpc" and b["bp"] == job["bp"]
            and b.get("lvl", 0) >= job["lvl"] and not U.bp_busy(c, b["uid"])]


def have(c, job: dict) -> int:
    """How much of the job's goods you have on hand (here, for delivery)."""
    if job["kind"] == "bpc":
        return min(1, len(_copies(c, job)))
    if job["kind"] in ("deliver", "courier") or job.get("made") == "goods":
        return c.cargo.get(job["item"], 0)
    if job.get("made") == "part":
        return U.stored(c, c.docked, job["item"])
    if ITEMS[job["item"]]["slot"] == "supply":
        return c.supplies.get(job["item"], 0)
    return 1 if job["item"] in c.gear and job["item"] not in c.equipped.values() else 0


def _take(c, job: dict) -> None:
    n = job["qty"]
    if job["kind"] == "bpc":
        c.bps.remove(max(_copies(c, job), key=lambda b: -b.get("lvl", 0)))  # hand over the least-researched one that fits
        return
    if job["kind"] in ("deliver", "courier") or job.get("made") == "goods":
        U.take_cargo(c, job["item"], n)
    elif job.get("made") == "part":
        U.store_take(c, c.docked, job["item"], n)
    elif ITEMS[job["item"]]["slot"] == "supply":
        c.supplies[job["item"]] -= n
        if not c.supplies[job["item"]]:
            del c.supplies[job["item"]]
    else:
        c.gear.remove(job["item"])


def deliver(c, job_id: str, now: float) -> tuple[bool, str]:
    job = next((m for m in c.missions if m["id"] == job_id), None)
    if not job:
        return False, "You don't have that job."
    if job["expires"] <= now:
        return False, "That job is past its deadline."
    if c.docked != job["to"]:
        return False, f"Deliver it at **{STATIONS[job['to']]['name']}**."
    if have(c, job) < job["qty"]:
        return False, f"You need {job['qty']:,}; you have {have(c, job):,} here."
    _take(c, job)
    c.missions.remove(job)
    c.gold += job["reward"] + job.get("collateral", 0)
    corp = CORPS[job["corp"]]
    back = f" (+{job['collateral']:,} Cr collateral back)" if job.get("collateral") else ""
    return True, (f"{corp['emoji']} **{corp['short']} job done:** {job['title']}. **+{job['reward']:,} Cr**{back}"
                  + earn_pp(c, job["prof"], job["pp"]))


def abandon(c, job_id: str) -> tuple[bool, str]:
    job = next((m for m in c.missions if m["id"] == job_id), None)
    if not job:
        return False, "You don't have that job."
    c.missions.remove(job)
    note = ""
    if job["kind"] == "courier":
        U.take_cargo(c, CRATES, min(job["qty"], c.cargo.get(CRATES, 0)))
        note = f" Lantern Line keeps your {job['collateral']:,} Cr collateral."
    return True, f"Dropped **{job['title']}**.{note}"


def expire(c, now: float) -> list[str]:
    """Jobs past their deadline are cancelled (couriers lose their collateral and the crates are recalled)."""
    notes = []
    for job in [m for m in c.missions if m["expires"] <= now]:
        abandon(c, job["id"])
        lost = f" and your {job['collateral']:,} Cr collateral" if job.get("collateral") else ""
        notes.append(f"⌛ **{job['title']}** ran out of time. You lost the job{lost}.")
    return notes


def describe(job: dict, c=None) -> str:
    corp = CORPS[job["corp"]]
    prof = PROF_INFO[job["prof"]]
    parts = [f"💰 **{job['reward']:,} Cr** · 🛠️ **+{round(job['pp'] * PP_PER_UNIT):,} PP** · {prof['emoji']} "
             f"{prof['name']} rank practice"]
    if job.get("collateral"):
        parts.append(f"🔒 {job['collateral']:,} Cr collateral (refunded on delivery; lost if you die or run late)")
    if job["kind"] == "build":
        bp = BLUEPRINTS[job["bp"]]
        mats = ", ".join(f"{n} {COMMODITIES[m]['name']}" for m, n in bp["mats"].items())
        name = job['bp'].removeprefix('bp_').replace('_', ' ').title()
        where = (f"Tech II: no office sells these plans. Invent them from the Tech I plans "
                 f"({BLUEPRINTS[bp['invented_from']]['price']:,} Cr) in 🏭 Industry" if job.get("tech2")
                 else f"{bp['price']:,} Cr at an industry station")
        parts.append(f"🏭 Blueprint: {name} ({where}) · per run: {mats}")
    elif job["kind"] == "bpc":
        parts.append(f"🔬 Buy the original ({BLUEPRINTS[job['bp']]['price']:,} Cr at an industry office), research it to "
                     f"**level {job['lvl']}**, then copy it and hand in one copy here. The copy keeps its level.")
    elif job["kind"] == "courier":
        parts.append(f"📦 {job['qty']} m³ of sealed crates to **{STATIONS[job['to']]['name']}** "
                     f"({SYSTEMS[STATIONS[job['to']]['system']]['name']}) within {job.get('hours', DEADLINE_HOURS)} h")
    if c is not None and job["kind"] != "courier":
        parts.append(f"You have **{have(c, job):,}/{job['qty']:,}** on hand.")
    return f"{corp['emoji']} **{corp['short']}** · " + "\n".join(parts)
