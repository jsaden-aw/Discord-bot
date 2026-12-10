"""Wormhole space: 30 unmapped systems (J-space) joined to each other and to the Reach by wormholes that open and
collapse on their own, the same for every pilot.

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

J_COUNT = 30
STATIC_HOURS = 20  # a static lives this long; its replacement opens as it dies
WANDER_SLOT = 4 * 3600  # wandering wormholes open in every slot
WANDER_PER_SLOT = 6
WANDER_HOURS = (16, 24)
EOL_HOURS = 3  # in its last hours a wormhole shows as "end of life"
KSPACE_WANDER = 0.4  # share of wandering wormholes that reach into known space
PROBE = "probes"
PROBE_ODDS = 0.5  # chance per scan to resolve each signature, at scan strength 1.0
PROBE_ODDS_MAX = 0.95
GASES = {"1": ["hollow_gas"], "2": ["hollow_gas", "ember_haze"], "3": ["ember_haze", "veil_mist"]}
MOON_MATS = {"1": [("lunar_silicates", 4), ("cobaltine", 1)],
             "2": [("lunar_silicates", 2), ("cobaltine", 2), ("moon_ichor", 1)],
             "3": [("cobaltine", 2), ("moon_ichor", 2)]}
STATIC_KINDS = {"1": [("hi", 2), ("lo", 2), ("c1", 1)], "2": [("lo", 2), ("null", 1), ("c1", 1), ("c2", 1)],
                "3": [("null", 2), ("c2", 1), ("c3", 2)]}
SIZE_NAMES = {1: "frigates and T1 industrials", 2: "battlecruisers", 3: "battleships and freighters",
              4: "marauders", 5: "titans"}
MAX_SIZE = {"1": 2, "2": 3, "3": 4}  # the biggest hull a wormhole into a system of this class lets through


def max_size(system_id: str) -> int:
    """Wormholes cap ship size by the smaller end's class; known space has no limit but titans never fit."""
    return MAX_SIZE[JSYS[system_id]["cls"]] if system_id in JSYS else 4


KIND_LABEL = {"hi": "highsec", "lo": "lowsec", "null": "nullsec", "c1": "Class 1", "c2": "Class 2", "c3": "Class 3"}


# ---------------------------------------------------------------- the systems
def _make(i: int) -> dict:
    rng = random.Random(f"jspace:{i}")
    cls = str(1 + (i - 1) * 3 // J_COUNT)  # 10 of each class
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
    return {"id": f"wh-j{i:02d}", "name": f"J{rng.randint(100000, 999999)}", "cls": cls, "static": static,
            "level": WORMHOLE["classes"][cls]["level"], "gases": GASES[cls], "moons": moons, "sites": sites}


JSYS: dict[str, dict] = {s["id"]: s for s in (_make(i) for i in range(1, J_COUNT + 1))}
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
    js = sorted(JSYS)
    ks, kw = zip(*sorted(KSPACE_ENDS.items()))
    for k in range(WANDER_PER_SLOT):
        a = rng.choice(js)
        b = rng.choices(ks, kw)[0] if rng.random() < KSPACE_WANDER else rng.choice([x for x in js if x != a])
        start = slot * WANDER_SLOT + rng.uniform(0, WANDER_SLOT)
        out.append({"id": f"w{slot}-{k}", "a": a, "b": b, "start": start,
                    "end": start + rng.uniform(*WANDER_HOURS) * 3600, "static": False})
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
