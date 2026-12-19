"""👥 Crew: a sidekick who fights beside you on foot, and specialists who serve aboard your ships.

- Crew XP: whenever you earn SP, LP or PP, XP_SHARE of it *extra* goes into one crew XP pool (it never comes out of
  your own points). Spend it on your sidekicks' skill boards and your ship crew's ranks.
- 🧑‍🤝‍🧑 Sidekicks: combat allies on foot. Each one has a class and the same 🧠 Skill board you do, but can only
  unlock nodes in that class's region, and gets HALF of every stat (class growth with your level, and node stats).
  They get the real abilities, so a Medic sidekick heals and a Vanguard tanks. Keep a few and bring ONE: they take
  an empty party slot (real players always come first).
- 🛸 Ship crew: specialists (pilot, gunner, shield tech, ...) assigned to a ship. Each hull has crew slots by size
  (a frigate 1, a titan 10). Their role gives License-board-style perks per rank (1-10), only while that ship is
  your active one; two of the same role on one ship stack with diminishing returns.
- Crew never die and are never lost: a destroyed ship's crew walk off the escape pods and wait to be reassigned.
- You don't hire crew for credits: they join from events (survivors you carry out of derelicts, settlements you
  save, haulers you defend, Xeno colonies you clear) and from stories.

Saved in c.flags["crew"]: {"xp", "next", "v": 2, "sidekicks": [sk], "active": sidekick id | None,
"ship": [member]}. A sidekick is {"id", "name", "look", "cls", "nodes": [skill board node ids]}; a ship crew member
is {"id", "name", "look", "role", "rank", "ship": ship crew-id | None}.
"""
import random

XP_SHARE = 0.2  # crew XP earned on top of every SP, LP and PP you earn
THREAT = 0.25  # a sidekick in a fight on foot makes the hostiles this much tougher (not more of them)...
THREAT_FADE = (12, 25)  # ...fading out between these levels: a half-strength sidekick is worth less up there

# 🧑‍🤝‍🧑 sidekicks
MAX_SIDEKICKS = 4  # you keep this many and bring one
HALF = 0.5  # sidekicks get this share of a pilot's body stats (and of every node's % stats)
BODY = ("hp", "str", "mag", "def", "spd")
NODE_COST = 1.0  # crew XP per SP of a node's normal price

# 🛸 ship crew
MAX_SHIP_CREW = 24
MAX_RANK = 10
RANK_COST = 150  # rank n -> n+1 costs RANK_COST * n crew XP
STACK = (1.0, 0.6, 0.35, 0.2)  # the 1st, 2nd, 3rd, 4th+ crew of the same role on one ship
SLOTS_BY_SIZE = {1: 1, 2: 3, 3: 4, 4: 6, 5: 10}
ROLES = {  # role -> (name, emoji, perks per rank, what it's for)
    "pilot": ("Pilot", "🧭", {"ship_eva": 1, "camp_dodge": 0.02, "warp_speed": 0.02}, "evasion, gate-camp dodging, warp speed"),
    "gunner": ("Gunner", "🔫", {"weapon_dmg": 0.02}, "weapon damage"),
    "shield_tech": ("Shield tech", "🛡️", {"shield_pct": 0.025}, "shield HP"),
    "armor_mech": ("Armor mech", "🔩", {"armor_pct": 0.025}, "armor HP"),
    "engineer": ("Engineer", "⚡", {"ship_cap": 4}, "capacitor"),
    "tactical": ("Tactical officer", "🎯", {"ship_acc": 1, "ship_crit": 1}, "accuracy and crits"),
    "scanner": ("Scanner", "📡", {"scan_strength": 0.03}, "scan strength (signatures, relics)"),
    "quartermaster": ("Quartermaster", "⛏️", {"mining_yield": 0.03, "cargo_bonus": 0.03}, "mining yield and cargo"),
}

FIRST = ("Ada", "Bram", "Cass", "Dov", "Esk", "Fen", "Gil", "Hale", "Ines", "Jory", "Kael", "Lio", "Mara", "Nox",
         "Oren", "Pell", "Quin", "Rhea", "Sabe", "Tam", "Uli", "Vey", "Wren", "Yara", "Zed")
LAST = ("Ashby", "Brask", "Corr", "Dunmore", "Emberly", "Fask", "Gorran", "Holt", "Iver", "Jarrow", "Kade", "Lusk",
        "Marsh", "Nale", "Orrin", "Pike", "Quell", "Rook", "Stave", "Tarrow", "Vance", "Wick")
LOOKS = ([255, 150, 80], [140, 230, 140], [230, 120, 230], [250, 220, 90], [120, 220, 220], [150, 170, 255])
COMPLEMENT = {  # Hands on Deck's volunteer covers what your class lacks
    "vanguard": "medic", "warden": "gunner", "medic": "vanguard", "gunner": "warden", "hacker": "vanguard",
    "engineer": "medic", "psion": "warden", "shade": "medic"}
QUEST = "crew"  # the 👥 Hands on Deck story: your first sidekick and ship crew join in it


# ---------------------------------------------------------------- saved data
def data(c) -> dict:
    d = c.flags.setdefault("crew", {})
    d.setdefault("xp", 0)
    d.setdefault("next", 1)
    if d.get("v") != 2:
        _migrate(d)
    if not d.get("v3"):
        d["v3"] = True
        _give_back_a_sidekick(c, d)
    return d


def _give_back_a_sidekick(c, d: dict) -> None:
    """The first crew update turned everyone's old crew into ship crew only, so pilots who'd met their Hands on Deck
    volunteer lost their companion on foot. Their first crew member becomes a sidekick again."""
    from . import quests as Q
    s = Q.state(c, QUEST) or {}
    met = s.get("done") or s.get("step", 0) > 2
    if d.get("sidekicks") or not d.get("ship") or not met:
        return
    m = min(d["ship"], key=lambda x: x["id"])
    d["ship"] = [x for x in d["ship"] if x["id"] != m["id"]]
    from .data import CLASSES
    cls = COMPLEMENT.get(getattr(c, "cls", ""), "medic")
    d["sidekicks"].append({"id": m["id"], "name": m["name"], "look": m.get("look") or LOOKS[0],
                           "cls": cls if cls in CLASSES else "medic", "nodes": [keystone(cls)]})
    d["active"] = m["id"]
    d["xp"] += sum(RANK_COST * r for r in range(1, m.get("rank", 1)))


def _migrate(d: dict) -> None:
    """Old crew (one crew member did both: fought on foot from a Crew board and held a ship post) become ship crew
    in the role of their post, and every crew XP spent on them comes back to the pool."""
    old = d.pop("members", [])
    d.setdefault("sidekicks", [])
    d.setdefault("active", None)
    ship = d.setdefault("ship", [])
    for m in old:
        d["xp"] = d.get("xp", 0) + int(m.get("spent", 0))
        post = m.get("post")
        role = {"engineer": "armor_mech"}.get(post, post) if post in ("gunner", "engineer", "pilot", "scanner",
                                                                        "quartermaster") else "gunner"
        ship.append({"id": m["id"], "name": m["name"], "look": m.get("look") or LOOKS[0], "role": role, "rank": 1,
                     "ship": None})
        d["next"] = max(d.get("next", 1), int(m["id"]) + 1)
    d["v"] = 2


def _crew(c) -> dict:
    """data(c) without creating anything on a character who has never had crew."""
    flags = getattr(c, "flags", None) or {}
    return data(c) if "crew" in flags else {"xp": 0, "sidekicks": [], "ship": [], "active": None}


def sidekicks(c) -> list[dict]:
    return list(_crew(c).get("sidekicks", []))


def ship_crew(c) -> list[dict]:
    return list(_crew(c).get("ship", []))


def has_any(c) -> bool:
    return bool(sidekicks(c) or ship_crew(c))


def find_sidekick(c, sid) -> dict | None:
    return next((s for s in sidekicks(c) if str(s["id"]) == str(sid)), None)


def find_crew(c, cid) -> dict | None:
    return next((m for m in ship_crew(c) if str(m["id"]) == str(cid)), None)


def pool(c) -> int:
    return int(_crew(c).get("xp", 0))


def earn(c, points: float) -> int:
    """Crew XP for points you just earned (SP, LP or PP). Returns what was added. Nothing until someone has joined
    you, so the pool doesn't pile up before then."""
    if points <= 0 or not has_any(c):
        return 0
    xp = int(round(points * XP_SHARE))
    data(c)["xp"] += xp
    return xp


def _name(d: dict, rng: random.Random) -> str:
    taken = {m["name"] for m in d.get("sidekicks", []) + d.get("ship", [])}
    return next((n for n in (f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(60)) if n not in taken),
                f"{rng.choice(FIRST)} {rng.choice(LAST)}")


# ---------------------------------------------------------------- 🧑‍🤝‍🧑 sidekicks
def _tree():
    from .character import TREE  # imported here: character imports professions, which imports this module
    return TREE


def region_nodes(cls: str) -> list[str]:
    return [n for n, v in _tree().nodes.items() if v.get("region") == cls]


def keystone(cls: str) -> str:
    from .data import CLASSES
    return CLASSES[cls]["keystone"]


def recruit_sidekick(c, cls: str | None = None, name: str | None = None, rng: random.Random | None = None,
                     why: str = "") -> tuple[bool, str]:
    """Someone joins you as a sidekick (free). cls None: a random class."""
    from .data import CLASSES
    rng = rng or random.Random()
    d = data(c)
    if len(d["sidekicks"]) >= MAX_SIDEKICKS:
        return False, f"You already keep {MAX_SIDEKICKS} sidekicks, so they wish you luck and go their own way."
    cls = cls if cls in CLASSES else rng.choice(sorted(CLASSES))
    name = name or _name(d, rng)
    used = [s.get("look") for s in d["sidekicks"]]
    sk = {"id": d["next"], "name": name, "look": rng.choice([x for x in LOOKS if x not in used] or LOOKS),
          "cls": cls, "nodes": [keystone(cls)]}
    d["next"] += 1
    d["sidekicks"].append(sk)
    if d.get("active") is None:
        d["active"] = sk["id"]
    return True, (f"🧑‍🤝‍🧑 **{name}** ({CLASSES[cls]['name']}) joins you as a **sidekick**{why}. "
                  "They fight beside you on foot: train them on the 👥 Crew screen.")


def active_sidekick(c) -> dict | None:
    d = _crew(c)
    return next((s for s in d.get("sidekicks", []) if s["id"] == d.get("active")), None)


def set_active(c, sid) -> tuple[bool, str]:
    if sid in (None, "", "none"):
        data(c)["active"] = None
        return True, "No sidekick comes along now."
    sk = find_sidekick(c, sid)
    if not sk:
        return False, "No such sidekick."
    if c.game or getattr(c, "flags", {}).get("exp"):
        return False, "Finish what you're doing on foot first."
    data(c)["active"] = sk["id"]
    return True, f"🧑‍🤝‍🧑 **{sk['name']}** comes along now."


def open_nodes(sk: dict) -> list[str]:
    """Their class region's nodes they can unlock next (linked to one they have)."""
    tree, have = _tree(), set(sk["nodes"])
    return [n for n in region_nodes(sk["cls"]) if n not in have and tree.links[n] & have]


def node_cost(node: str) -> int:
    return int(round(_tree().cost(node) * NODE_COST))


def unlock(c, sid, node: str) -> tuple[bool, str]:
    sk = find_sidekick(c, sid)
    if not sk:
        return False, "No such sidekick."
    tree = _tree()
    if node not in tree.nodes or tree.nodes[node].get("region") != sk["cls"]:
        return False, f"**{sk['name']}** can only learn their own class's part of the board."
    if node in sk["nodes"]:
        return False, "They already have that."
    if node not in open_nodes(sk):
        return False, "That isn't connected to anything they've learned yet."
    cost = node_cost(node)
    d = data(c)
    if d["xp"] < cost:
        return False, f"That costs **{cost:,} crew XP**; you have {d['xp']:,}."
    d["xp"] -= cost
    sk["nodes"].append(node)
    return True, f"✅ **{sk['name']}** learns **{tree.nodes[node]['name']}** ({tree.describe(node)}) for {cost:,} crew XP."


def sidekick_spent(sk: dict) -> int:
    return sum(node_cost(n) for n in sk["nodes"] if n != keystone(sk["cls"]))


def retrain(c, sid) -> tuple[bool, str]:
    """Wipe a sidekick's board back to their class license; every crew XP spent comes back."""
    sk = find_sidekick(c, sid)
    if not sk:
        return False, "No such sidekick."
    if not c.docked:
        return False, "Dock at a station to retrain."
    back = sidekick_spent(sk)
    if not back:
        return False, f"**{sk['name']}** hasn't learned anything yet."
    sk["nodes"] = [keystone(sk["cls"])]
    data(c)["xp"] += back
    return True, f"🔄 **{sk['name']}** starts over: **{back:,} crew XP** back in the pool."


def dismiss_sidekick(c, sid) -> tuple[bool, str]:
    sk = find_sidekick(c, sid)
    if not sk:
        return False, "No such sidekick."
    d = data(c)
    back = sidekick_spent(sk)
    d["sidekicks"] = [s for s in d["sidekicks"] if s["id"] != sk["id"]]
    d["xp"] += back
    if d.get("active") == sk["id"]:
        d["active"] = d["sidekicks"][0]["id"] if d["sidekicks"] else None
    return True, f"👋 **{sk['name']}** goes their own way ({back:,} crew XP back in the pool)."


# License-only classes have no starting stats of their own (no pilot starts as one), so a sidekick of that class
# borrows the body of the starting class closest to its role.
BODY_OF = {"warden": "vanguard", "engineer": "hacker", "psion": "hacker", "shade": "gunner"}


def _body(cls: str) -> dict:
    from .data import CLASSES
    info = CLASSES[cls]
    return info if "base" in info else CLASSES[BODY_OF.get(cls, "vanguard")]


def sidekick_stats(owner, sk: dict) -> dict:
    """Their stats on foot: HALF of what a pilot of their class at your level would have from base, level growth
    and their nodes (HP, ATK, TECH, DEF, SPD); % stats keep the class base and get half of the nodes'. No gear."""
    from .character import BASE_PCT, STATS
    from .data import CLASSES
    tree, info = _tree(), _body(sk["cls"])
    s = {k: info["base"].get(k, BASE_PCT.get(k, 0)) for k in STATS}
    for k, v in info.get("growth", {}).items():
        s[k] += v * (owner.level - 1)
    for n in sk["nodes"]:
        for k, v in tree.nodes[n].get("stats", {}).items():
            s[k] += v if k in BODY else HALF * v
    s = {k: round(v * HALF if k in BODY else v) for k, v in s.items()}
    s["hp"], s["spd"] = max(1, s["hp"]), max(0, s["spd"])
    return s


def sidekick_passives(sk: dict) -> dict[str, float]:
    """Their nodes' passives: numbers at half strength, on/off switches (1) as they are."""
    out: dict[str, float] = {}
    for n in sk["nodes"]:
        for k, v in _tree().nodes[n].get("passive", {}).items():
            out[k] = out.get(k, 0) + (v if v == 1 else v * HALF)
    return out


def sidekick_abilities(sk: dict) -> list[str]:
    return sorted({a for n in sk["nodes"] for a in _tree().node_abilities(n)})


def fighter(owner, sk: dict):
    from .combat import Fighter
    from .data import CLASSES
    info = CLASSES[sk["cls"]]
    sprite = dict(info.get("sprite", {}))
    sprite["color"] = list(sk.get("look") or LOOKS[0])
    return Fighter(sk["name"], "players", sidekick_stats(owner, sk), sidekick_abilities(sk), sidekick_passives(sk),
                   sprite=sprite, attack_stat=_body(sk["cls"]).get("attack_stat", "str"))


def fill(chars: list, slots: int) -> list:
    """Sidekick fighters for the empty slots of a fight on foot: each pilot's active sidekick (one each), the
    strongest first, up to the free slots."""
    if slots <= 0:
        return []
    picks = [(len(sk["nodes"]), c, sk) for c in chars if (sk := active_sidekick(c))]
    picks.sort(key=lambda t: -t[0])
    return [fighter(c, sk) for _, c, sk in picks[:slots]]


def boost(crew_fighters: list, level: float = 0) -> float:
    """How much tougher the hostiles get for these sidekicks, at this (party) level."""
    lo, hi = THREAT_FADE
    fade = min(1.0, max(0.0, (hi - level) / (hi - lo)))
    return 1 + THREAT * fade * len(crew_fighters)


# ---------------------------------------------------------------- 🛸 ship crew
def recruit_crew(c, role: str | None = None, name: str | None = None, rng: random.Random | None = None,
                 why: str = "", rank: int = 1) -> tuple[bool, str]:
    """A specialist joins your ship crew (free). They go aboard your active ship if it has a free crew slot."""
    rng = rng or random.Random()
    d = data(c)
    if len(d["ship"]) >= MAX_SHIP_CREW:
        return False, f"You already have {MAX_SHIP_CREW} ship crew, so they find another berth."
    role = role if role in ROLES else rng.choice(sorted(ROLES))
    name = name or _name(d, rng)
    m = {"id": d["next"], "name": name, "look": rng.choice(LOOKS), "role": role, "rank": max(1, min(MAX_RANK, rank)),
         "ship": None}
    d["next"] += 1
    d["ship"].append(m)
    aboard = ""
    from . import universe as U
    ship = U.active_ship(c)
    if ship and len(aboard_of(c, ship)) < slots(ship):
        m["ship"] = ship_id(c, ship)
        aboard = f" They take a berth on the **{ship['name']}**."
    r = ROLES[role]
    return True, (f"{r[1]} **{name}** signs on as your **{r[0]}**{why}.{aboard} Assign them on the 👥 Crew screen.")


def ship_id(c, ship: dict) -> int:
    """A ship's crew id (kept on the ship, so crew stay with it however the hangar is reordered)."""
    if "cid" not in ship:
        ship["cid"] = c.flags["ship_cid"] = int(c.flags.get("ship_cid", 0)) + 1
    return ship["cid"]


def slots(ship: dict | None) -> int:
    from .data import HULLS
    if not ship:
        return 0
    h = HULLS.get(ship["hull"], {})
    return h.get("crew_slots") or SLOTS_BY_SIZE.get(h.get("size") or 1, 1)


def aboard_of(c, ship: dict | None) -> list[dict]:
    if not ship or "cid" not in ship:
        return []
    return [m for m in ship_crew(c) if m.get("ship") == ship["cid"]]


def assign(c, cid, ship_index) -> tuple[bool, str]:
    """Put a ship crew member aboard one of your ships (an index into c.ships), or ashore (None)."""
    m = find_crew(c, cid)
    if not m:
        return False, "No such crew member."
    if ship_index in (None, "", "none"):
        m["ship"] = None
        return True, f"**{m['name']}** waits ashore."
    try:
        ship = c.ships[int(ship_index)]
    except (ValueError, IndexError, TypeError):
        return False, "No such ship."
    sid = ship_id(c, ship)
    if m.get("ship") == sid:
        return True, f"**{m['name']}** is already aboard the {ship['name']}."
    if len(aboard_of(c, ship)) >= slots(ship):
        return False, f"The **{ship['name']}** has no free crew slot ({slots(ship)})."
    m["ship"] = sid
    return True, f"{ROLES[m['role']][1]} **{m['name']}** goes aboard the **{ship['name']}**."


def tidy(c) -> None:
    """Crew whose ship is gone (destroyed, sold) wait ashore."""
    have = {s.get("cid") for s in getattr(c, "ships", []) if s.get("cid")}
    for m in _crew(c).get("ship", []):
        if m.get("ship") is not None and m["ship"] not in have:
            m["ship"] = None


def rank_cost(m: dict) -> int | None:
    return None if m["rank"] >= MAX_RANK else RANK_COST * m["rank"]


def train(c, cid) -> tuple[bool, str]:
    m = find_crew(c, cid)
    if not m:
        return False, "No such crew member."
    cost = rank_cost(m)
    if cost is None:
        return False, f"**{m['name']}** is at the top rank."
    d = data(c)
    if d["xp"] < cost:
        return False, f"That costs **{cost:,} crew XP**; you have {d['xp']:,}."
    d["xp"] -= cost
    m["rank"] += 1
    return True, f"✅ **{m['name']}** is now a rank {m['rank']} {ROLES[m['role']][0]} ({cost:,} crew XP)."


def dismiss_crew(c, cid) -> tuple[bool, str]:
    m = find_crew(c, cid)
    if not m:
        return False, "No such crew member."
    d = data(c)
    back = sum(RANK_COST * r for r in range(1, m["rank"]))
    d["ship"] = [x for x in d["ship"] if x["id"] != m["id"]]
    d["xp"] += back
    return True, f"👋 **{m['name']}** leaves your crew ({back:,} crew XP back in the pool)."


def crew_bonus(c, ship: dict | None = None) -> dict[str, float]:
    """The perks a ship's crew give (default: your active ship). Same-role crew stack with diminishing returns."""
    from . import universe as U
    ship = ship or U.active_ship(c)
    out: dict[str, float] = {}
    seen: dict[str, int] = {}
    for m in sorted(aboard_of(c, ship), key=lambda m: -m["rank"]):
        n = seen[m["role"]] = seen.get(m["role"], 0) + 1
        mult = STACK[min(n, len(STACK)) - 1] * m["rank"]
        for k, v in ROLES[m["role"]][2].items():
            out[k] = out.get(k, 0) + v * mult
    return out


def perk(c, key: str) -> float:
    """Your active ship's crew bonus for one License-board perk key (added to professions.perk)."""
    if not ship_crew(c):
        return 0.0
    ship = None
    ships, i = getattr(c, "ships", None) or [], getattr(c, "active_ship", -1)
    if 0 <= i < len(ships):
        ship = ships[i]
    if not ship or "cid" not in ship:
        return 0.0
    return crew_bonus(c, ship).get(key, 0.0)


def bonus_text(bonus: dict) -> str:
    names = {"weapon_dmg": "weapon damage", "ship_acc": "ACC", "ship_crit": "CRIT", "armor_pct": "armor",
             "shield_pct": "shields", "ship_cap": "capacitor", "ship_eva": "EVA", "camp_dodge": "gate-camp dodge",
             "warp_speed": "warp speed", "scan_strength": "scan strength", "mining_yield": "mining yield",
             "cargo_bonus": "cargo"}
    flat = ("ship_acc", "ship_eva", "ship_cap", "ship_crit")
    out = []
    for k, v in bonus.items():
        out.append(f"{v:+.0f} {names.get(k, k)}" if k in flat else f"{v * 100:+.1f}% {names.get(k, k)}".replace(".0%", "%"))
    return ", ".join(out) or "nothing yet"


# ---------------------------------------------------------------- recruiting from events
SURVIVOR_ROLES = {  # derelict survivors (expeditions.SURVIVOR_NAMES) -> the specialist they'd make
    "a wounded engineer": "armor_mech", "two frightened deckhands": "quartermaster", "a stranded pilot": "pilot",
    "a scavenger with a broken leg": "scanner", "a family of salvagers": "quartermaster",
    "a ship's medic": "sidekick:medic",  # joins you on foot instead
}
DERELICT_JOIN = 0.35  # each survivor you carry out alive may sign on as ship crew (one per run)
PLANET_JOIN = 0.30  # a settlement you saved may send a fighter with you as a sidekick
HAULER_JOIN = 0.30  # a hauler crew you defended from pirates may send someone to serve on your ship
COLONY_JOIN = 0.25  # a survivor from a Xeno colony you cleared may fight beside you


def maybe(c, chance: float, kind: str, rng: random.Random | None = None, why: str = "", **kw) -> str:
    """Roll for someone to join you after an event. Returns a line for the player, or ""."""
    rng = rng or random.Random()
    if rng.random() >= chance:
        return ""
    ok, msg = (recruit_sidekick if kind == "sidekick" else recruit_crew)(c, rng=rng, why=why, **kw)
    return msg if ok else ""
