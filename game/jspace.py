"""Wormhole space: 45 unmapped systems (J-space) joined to each other and to the Reach by wormholes that open and
collapse on their own, the same for every pilot.

- Classes 1-3 (ten each) connect to known space. Classes 4-6 (five each) are **deep space**: their wormholes only
  lead to Class 3 and deeper, they hold Sleeper Strongholds (and, in Classes 5-6, Sleeper Citadel Cores, the boss
  sites that drop structure plans), and the only moons and gas with Voidglass, Neutronium, Dusk Plasma and Aether
  Vapor.

- Every J-system has one **static** wormhole: it always leads to the same kind of space (highsec, lowsec,
  nullsec or a class of J-space), and when it dies a new one opens somewhere else of that kind.
- **Wandering** wormholes open at random every few hours between any two J-systems, or J-space and the
  lowest-security corners of the Reach (systems with ◌ on the map). They last 16-24 hours.
- Nobody sees a wormhole until they **scan it down** with probes (cargo items, used up). What you scanned is
  your bookmark. When a wormhole collapses you stay where you are: find another way out.
- No probes and no known exit means you're **stranded**: call for help (another pilot can fly in and share
  their bookmarks and spare probes), or self-destruct and wake in your clone in known space.

J-space has gas clouds (Hollow Gas, Ember Haze, Veil Mist) and moons whose materials only a control tower can
mine (game/pos.py). None of it exists anywhere else. Everything is pure functions of time, so it can be tested
without Discord.
"""
import functools
import random

from .data import COMMODITIES, SYSTEMS, WORMHOLE

J_COUNT = 30  # Classes 1-3, ten each (their ids, names and wormholes never change)
DEEP_COUNT = 5  # of each deep class (4, 5, 6): reached only from Class 3 and deeper, never from known space
DEEP_WANDER_PER_SLOT = 2  # wandering wormholes among Classes 3-6
STATIC_HOURS = 20  # a static lives this long; its replacement opens as it dies
WANDER_SLOT = 4 * 3600  # wandering wormholes open in every slot
WANDER_PER_SLOT = 6
WANDER_HOURS = (16, 24)
EOL_HOURS = 3  # in its last hours a wormhole shows as "end of life"
KSPACE_WANDER = 0.4  # share of wandering wormholes that reach into known space
PROBE = "probes"
PROBE_ODDS = 0.5  # chance per scan to resolve each signature, at scan strength 1.0
PROBE_ODDS_MAX = 0.95
GASES = {"1": ["hollow_gas"], "2": ["hollow_gas", "ember_haze"], "3": ["ember_haze", "veil_mist"],
         "4": ["veil_mist", "dusk_plasma"], "5": ["ember_haze", "dusk_plasma"], "6": ["dusk_plasma", "aether_vapor"]}
MOON_MATS = {"1": [("lunar_silicates", 4), ("cobaltine", 1)],
             "2": [("lunar_silicates", 2), ("cobaltine", 2), ("moon_ichor", 1)],
             "3": [("cobaltine", 2), ("moon_ichor", 2)],
             "4": [("moon_ichor", 2), ("voidglass", 2)],
             "5": [("voidglass", 2), ("neutronium", 1)],
             "6": [("voidglass", 1), ("neutronium", 2)]}
STATIC_KINDS = {"1": [("hi", 2), ("lo", 2), ("c1", 1)], "2": [("lo", 2), ("null", 1), ("c1", 1), ("c2", 1)],
                "3": [("null", 2), ("c2", 1), ("c3", 2)],
                "4": [("c3", 2), ("c4", 1), ("c5", 1)], "5": [("c4", 2), ("c5", 1), ("c6", 1)],
                "6": [("c5", 2), ("c6", 2)]}
SIZE_NAMES = {1: "frigates and T1 industrials", 2: "battlecruisers", 3: "battleships and freighters",
              4: "marauders", 5: "titans"}
MAX_SIZE = {"1": 2, "2": 3, "3": 4, "4": 4, "5": 4, "6": 4}  # the biggest hull a wormhole into a system of this class lets through


def max_size(system_id: str) -> int:
    """Wormholes cap ship size by the smaller end's class; known space has no limit but titans never fit."""
    return MAX_SIZE[JSYS[system_id]["cls"]] if system_id in JSYS else 4


KIND_LABEL = {"hi": "highsec", "lo": "lowsec", "null": "nullsec", "c1": "Class 1", "c2": "Class 2", "c3": "Class 3",
              "c4": "Class 4", "c5": "Class 5", "c6": "Class 6"}
# Deep sites: (id, name, kind, levels above the class, pay, daily, from class)
STRONGHOLD = {"id": "stronghold", "kind": "combat", "name": "Sleeper Stronghold", "plus": 3, "pay": 2.2, "daily": True,
              "loot": [["sleeper_relics", 1.0, 3, 6], ["neural_lattice", 0.6, 2, 4], ["sleeper_core", 0.25, 1, 1]]}
CORE = {"id": "core", "kind": "combat", "name": "Sleeper Citadel Core", "plus": 6, "pay": 4.0, "daily": True, "boss": True,
        "loot": [["sleeper_core", 1.0, 1, 3], ["sleeper_relics", 1.0, 5, 10], ["neural_lattice", 1.0, 3, 6]],
        "plans": 0.35}
BOSS_POOL = ["sleeper_archon", "sleeper_hierophant"]


# ---------------------------------------------------------------- the systems
def _make(i: int) -> dict:
    rng = random.Random(f"jspace:{i}")
    cls = str(1 + (i - 1) * 3 // J_COUNT) if i <= J_COUNT else str(4 + (i - J_COUNT - 1) // DEEP_COUNT)
    moons = []
    for m in range(rng.randint(1, 2) + int(cls) // 2):
        mats, weights = zip(*MOON_MATS[cls])
        moons.append(rng.choices(mats, weights)[0])
    static = rng.choices(*zip(*STATIC_KINDS[cls]))[0]
    sites = [{"id": "enclave", "kind": "combat", "name": "Sleeper Enclave", "enemies": WORMHOLE["enemies"],
              "level": WORMHOLE["classes"][cls]["level"], "pay": 1.5}]
    if cls != "1" or rng.random() < 0.5:
        sites.append({"id": "vault", "kind": "relic", "name": rng.choice(["Sleeper Data Vault", "Forgotten Archive",
                                                                       "Ancient Relay Core"]), "sleeper": True})
    level = WORMHOLE["classes"][cls]["level"]
    if int(cls) >= 4:  # deep space: a stronghold everywhere, the Sleepers' citadel cores in Classes 5 and 6
        for d in [STRONGHOLD] + ([CORE] if int(cls) >= 5 else []):
            site = {k: v for k, v in d.items() if k != "plus"}
            site.update(level=level + d["plus"], enemies=WORMHOLE["enemies"])
            if d.get("boss"):
                site["ship_pool"] = BOSS_POOL
            sites.append(site)
    return {"id": f"wh-j{i:02d}", "name": f"J{rng.randint(100000, 999999)}", "cls": cls, "static": static,
            "level": WORMHOLE["classes"][cls]["level"], "gases": GASES[cls], "moons": moons, "sites": sites}


JSYS: dict[str, dict] = {s["id"]: s for s in (_make(i) for i in range(1, J_COUNT + 3 * DEEP_COUNT + 1))}
SHALLOW = sorted(j for j in JSYS if int(JSYS[j]["cls"]) <= 3)  # the original 30: their wandering wormholes never change
DEEP_WANDER = sorted(j for j in JSYS if int(JSYS[j]["cls"]) >= 3)
KSPACE_ENDS = {k: s["wormholes"] for k, s in SYSTEMS.items() if s.get("wormholes")}  # where wormholes reach the Reach


def is_j(system_id: str) -> bool:
    return system_id in JSYS


def kind_of(system_id: str) -> str:
    if is_j(system_id):
        return "c" + JSYS[system_id]["cls"]
    sec = SYSTEMS[system_id]["sec"]
    return "hi" if sec >= 0.5 else "lo" if sec > 0 else "null"


def label(system_id: str) -> str:
    """What a wormhole shows about where it leads (not the name: you find out when you jump)."""
    k = kind_of(system_id)
    return f"{KIND_LABEL[k]} wormhole space" if k.startswith("c") else f"known space ({KIND_LABEL[k]})"


def _pool(kind: str) -> list[str]:
    if kind.startswith("c"):
        return [j for j, s in JSYS.items() if s["cls"] == kind[1]]
    return [k for k in KSPACE_ENDS if kind_of(k) == kind] or [k for k in KSPACE_ENDS]


# ---------------------------------------------------------------- connections
def _static(j: str, gen: int) -> dict:
    s = JSYS[j]
    rng = random.Random(f"static:{j}:{gen}")
    phase = (int(j[-2:]) * 7919 % 100) / 100 * STATIC_HOURS * 3600
    start = gen * STATIC_HOURS * 3600 - phase
    dest = rng.choice([d for d in _pool(s["static"]) if d != j])
    return {"id": f"s{j[-2:]}-{gen}", "a": j, "b": dest, "start": start, "end": start + STATIC_HOURS * 3600,
            "static": True}


@functools.lru_cache(maxsize=256)
def _wanderers(slot: int) -> tuple:
    rng = random.Random(f"wander:{slot}")
    out = []
    js = SHALLOW
    ks, kw = zip(*sorted(KSPACE_ENDS.items()))
    for k in range(WANDER_PER_SLOT):
        a = rng.choice(js)
        b = rng.choices(ks, kw)[0] if rng.random() < KSPACE_WANDER else rng.choice([x for x in js if x != a])
        start = slot * WANDER_SLOT + rng.uniform(0, WANDER_SLOT)
        out.append({"id": f"w{slot}-{k}", "a": a, "b": b, "start": start,
                    "end": start + rng.uniform(*WANDER_HOURS) * 3600, "static": False})
    deep = random.Random(f"deepwander:{slot}")
    for k in range(DEEP_WANDER_PER_SLOT):  # deep space: wormholes among Classes 3-6, never to known space
        a = deep.choice(DEEP_WANDER)
        b = deep.choice([x for x in DEEP_WANDER if x != a and (int(JSYS[a]["cls"]) >= 4 or int(JSYS[x]["cls"]) >= 4)])
        start = slot * WANDER_SLOT + deep.uniform(0, WANDER_SLOT)
        out.append({"id": f"d{slot}-{k}", "a": a, "b": b, "start": start,
                    "end": start + deep.uniform(*WANDER_HOURS) * 3600, "static": False})
    return tuple(out)


GENERATED: dict[str, dict] = {}  # wormholes opened by players' Wormhole Generators (registered from structures)


def connections(t: float) -> list[dict]:
    """Every wormhole open at time t."""
    out = [w for w in GENERATED.values() if w["start"] <= t < w["end"]]
    for j in JSYS:
        phase = (int(j[-2:]) * 7919 % 100) / 100 * STATIC_HOURS * 3600
        out.append(_static(j, int((t + phase) // (STATIC_HOURS * 3600))))
    last = int(t // WANDER_SLOT)
    for slot in range(last - WANDER_HOURS[1] * 3600 // WANDER_SLOT - 1, last + 1):
        out += [w for w in _wanderers(slot) if w["start"] <= t < w["end"]]
    return out


def at(system_id: str, t: float) -> list[dict]:
    """Wormholes open in this system: each with "to" set to the far side."""
    return [dict(w, to=w["b"] if w["a"] == system_id else w["a"]) for w in connections(t)
            if system_id in (w["a"], w["b"])]


def find(conn_id: str, t: float) -> dict | None:
    return next((w for w in connections(t) if w["id"] == conn_id), None)


def eol(w: dict, t: float) -> bool:
    return w["end"] - t < EOL_HOURS * 3600


# ---------------------------------------------------------------- what a pilot knows
def known(c, t: float) -> list[dict]:
    """Wormholes in your system that you have scanned down (or came through)."""
    return [w for w in at(c.location, t) if w["id"] in c.bookmarks
            or (w.get("generated") and w["a"] == c.location)]  # a generator's end has a beacon: no scan needed


def prune(c, t: float) -> None:
    live = {w["id"] for w in connections(t)}
    c.bookmarks = [b for b in c.bookmarks if b in live]


def probes(c) -> int:
    return c.cargo.get(PROBE, 0)


def stranded(c, t: float) -> bool:
    return is_j(c.location) and not known(c, t) and not probes(c)


def scan_odds(strength: float) -> float:
    return min(PROBE_ODDS_MAX, PROBE_ODDS * strength)


def gas_name(gas: str) -> str:
    return f"{COMMODITIES[gas]['name']} Cloud"
