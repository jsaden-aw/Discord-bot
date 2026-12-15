"""👥 Crew: NPCs you hire who fight beside you on foot and man a post on your ship.

- Crew XP: whenever you earn SP, LP or PP, XP_SHARE of it *extra* goes into one crew XP pool (it never comes out of
  your own points). Spend the pool on whichever crew member you like.
- On foot a crew member is a weaker copy of you: your stats times their share (SHARE_BASE, plus their level and
  their training on the crew board), with your abilities. They fill empty party slots: real players always come
  first, and when there are more crew than slots the highest-level crew go.
- On your ship each crew member can hold one post (one crew member per post). A post's ranks add License-board-style
  perks (see POSTS), and the crew member's level makes every bonus a little stronger.
- Crew never die: they're in the escape pod when your ship goes, and down-but-alive when a fight on foot is lost.

Everything is saved in c.flags["crew"]: {"xp": pool, "next": id counter, "members": [member, ...]}, where a member
is {"id", "name", "look", "post", "spent", "ranks": {node: rank}}.
"""
import random

XP_SHARE = 0.2  # crew XP earned on top of every SP, LP and PP you earn
MAX_CREW = 6  # your roster: on duty and on the bench
ON_DUTY = 3  # crew on duty fight on foot and man ship posts (a full party on foot is you plus three)
HIRE_COST = (2_000, 15_000, 60_000, 100_000, 150_000, 200_000)  # to hire with 0-5 crew (the first joins free in the story)
MAX_LANES = 3  # each crew member trains at most this many Crew board branches: specialists, not all-rounders
RETRAIN_REFUND = 0.75  # retraining wipes their board and gives back this share of the crew XP spent on it
MAX_RANK = 5
RANK_COST = 100  # rank n costs RANK_COST * n crew XP (100, 200, 300, 400, 500)
XP_PER_LEVEL = 500  # a crew member's level: 1 + crew XP spent on them / this
MAX_LEVEL = 20
LEVEL_BOOST = 0.04  # every level after 1 makes their post bonuses 4% stronger
SHARE_BASE = 0.3  # on foot: a fresh crew member has 30% of your HP, ATK, TECH and DEF
SHARE_PER_LEVEL = 0.01
THREAT = 0.15  # each crew member in a fight on foot makes the enemy group 15% bigger

# The crew board on foot: node -> (name, emoji, what a rank gives). share_* raise their share of your stats; the
# rest are flat points added on top.
FOOT = {
    "vitality": ("Vitality", "❤️", {"share_hp": 0.04}),
    "drills": ("Weapon drills", "⚔️", {"share_atk": 0.03}),
    "guard": ("Guard training", "🛡️", {"share_def": 0.04}),
    "reflexes": ("Reflexes", "💨", {"spd": 1, "eva": 2}),
    "precision": ("Precision", "🎯", {"crit": 2, "acc": 2}),
}
# Ship posts: post -> (name, emoji, License board perks a rank gives, what it's for).
POSTS = {
    "gunner": ("Gunner", "🔫", {"weapon_dmg": 0.02, "ship_acc": 1}, "weapon damage and accuracy"),
    "engineer": ("Engineer", "🔧", {"armor_pct": 0.02, "shield_pct": 0.02, "ship_cap": 3},
                 "armor, shields and capacitor"),
    "pilot": ("Pilot", "🧭", {"ship_eva": 1, "camp_dodge": 0.02, "warp_speed": 0.02},
              "evasion, slipping gate camps and warp speed"),
    "scanner": ("Scanner", "📡", {"scan_strength": 0.03}, "scan strength (signatures, relics)"),
    "quartermaster": ("Quartermaster", "⛏️", {"mining_yield": 0.03, "cargo_bonus": 0.03}, "mining yield and cargo space"),
}
# 👥 The Crew board (tools/gen_crewboard.py): one shared layout, ranks per crew member. Each branch is a skill, its
# advanced skill and a capstone; a node opens once the node before it has a rank.
from .data import DATA_DIR  # noqa: E402
from .skilltree import SkillTree  # noqa: E402
import json as _json  # noqa: E402

CREW_TREE = SkillTree(_json.loads((DATA_DIR / "crew_board.json").read_text(encoding="utf-8")))
ROOT = "crew_root"
NODES = {nid: (n["name"], CREW_TREE.regions[n["region"]]["emoji"], n.get("passive", {}))
         for nid, n in CREW_TREE.nodes.items() if nid != ROOT}
POST_CAP_RANKS = 3  # a post's capstone counts as this many ranks of the post

FIRST = ("Ada", "Bram", "Cass", "Dov", "Esk", "Fen", "Gil", "Hale", "Ines", "Jory", "Kael", "Lio", "Mara", "Nox",
         "Odo", "Pell", "Quill", "Rhea", "Sol", "Tamsin", "Ulla", "Vex", "Wynn", "Yara", "Zed")
LAST = ("Ashby", "Brask", "Corr", "Dunmore", "Emberly", "Fask", "Gorran", "Holt", "Iver", "Jarrow", "Kade", "Lusk",
        "Marsh", "Nyle", "Orrin", "Pike", "Rook", "Sable", "Thorne", "Vance", "Wick", "Yorke")
LOOKS = ([255, 150, 80], [140, 230, 140], [230, 120, 230], [250, 220, 90], [120, 220, 220])


# ---------------------------------------------------------------- the roster
def data(c) -> dict:
    d = c.flags.setdefault("crew", {})
    d.setdefault("xp", 0)
    d.setdefault("next", 1)
    d.setdefault("members", [])
    return d


def members(c) -> list[dict]:
    return list((getattr(c, "flags", None) or {}).get("crew", {}).get("members", []))


def find(c, crew_id) -> dict | None:
    return next((m for m in members(c) if str(m["id"]) == str(crew_id)), None)


def level(m: dict) -> int:
    return min(MAX_LEVEL, 1 + m.get("spent", 0) // XP_PER_LEVEL)


def next_level_in(m: dict) -> int | None:
    """Crew XP still to spend on them for their next level (None at the top)."""
    if level(m) >= MAX_LEVEL:
        return None
    return XP_PER_LEVEL - m.get("spent", 0) % XP_PER_LEVEL


def rank(m: dict, node: str) -> int:
    return int(m.get("ranks", {}).get(node, 0))


QUEST = "crew"  # the 👥 Hands on Deck story: your first crew member joins in it, and finishing it lets you hire


def can_hire(c) -> bool:
    return bool(c.flags.get("crew_charter"))


def hire_cost(c) -> int | None:
    n = len(members(c))
    return HIRE_COST[n] if n < MAX_CREW else None


def hire(c, rng: random.Random | None = None) -> tuple[bool, str]:
    cost = hire_cost(c)
    if cost is None:
        return False, f"Your crew is full ({MAX_CREW})."
    if not can_hire(c):
        return False, ("Finish the 👥 **Hands on Deck** story first (Hollis Brandt, Port Calder): the hiring hall "
                       "has to vouch for you.")
    if not c.docked:
        return False, "Dock at a station to hire crew."
    if c.gold < cost:
        return False, f"Hiring costs **{cost:,} Cr**; you have {c.gold:,}."
    c.gold -= cost
    ok, msg = join(c, rng)
    return ok, msg.replace("signs on", f"signs on for {cost:,} Cr")


def join(c, rng: random.Random | None = None) -> tuple[bool, str]:
    """Someone joins your crew, free (a quest reward). False if the crew is full."""
    rng = rng or random.Random()
    if len(members(c)) >= MAX_CREW:
        return False, f"Your crew is already full ({MAX_CREW}), so they wish you well and stay on the docks."
    d = data(c)
    taken = {m["name"] for m in d["members"]}
    name = next(n for n in (f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(50)) if n not in taken)
    used = [m.get("look") for m in d["members"]]
    look = rng.choice([x for x in LOOKS if x not in used] or LOOKS)
    m = {"id": d["next"], "name": name, "look": look, "post": None, "spent": 0, "ranks": {},
         "duty": len(duty(c)) < ON_DUTY}
    d["next"] += 1
    d["members"].append(m)
    where = ("They'll fight beside you on foot; give them a 🚀 ship post" if m["duty"] else
             f"Your {ON_DUTY} duty slots are full, so they start on the 🪑 bench: swap them in from the Crew screen")
    return True, f"👥 **{name}** signs on. {where}, and train them with crew XP (up to {MAX_LANES} branches)."


def dismiss(c, crew_id) -> tuple[bool, str]:
    m = find(c, crew_id)
    if not m:
        return False, "No such crew member."
    data(c)["members"] = [x for x in members(c) if x["id"] != m["id"]]
    return True, f"👋 **{m['name']}** leaves your crew. (The crew XP spent on them is gone.)"


def rename(c, crew_id, name: str) -> tuple[bool, str]:
    m = find(c, crew_id)
    name = " ".join(name.split())[:24]
    if not m or not name:
        return False, "Pick a name."
    m["name"] = name
    return True, f"Renamed to **{name}**."


# ---------------------------------------------------------------- crew XP
def earn(c, points: float) -> int:
    """Crew XP for points you just earned (SP, LP or PP). Returns what was added. Nothing until you have crew, so
    the pool doesn't pile up before you hire anyone."""
    if points <= 0 or not members(c):
        return 0
    xp = int(round(points * XP_SHARE))
    data(c)["xp"] += xp
    return xp


def pool(c) -> int:
    return int((getattr(c, "flags", None) or {}).get("crew", {}).get("xp", 0))


def ranks_of(node: str) -> int:
    return CREW_TREE.nodes[node].get("ranks", 1)


def lane(node: str) -> str:
    """The Crew board branch (region) a node is in."""
    return CREW_TREE.nodes[node]["region"]


def lanes(m: dict) -> list[str]:
    """Branches this crew member trains (at most MAX_LANES), in board order."""
    have = {lane(n) for n, r in m.get("ranks", {}).items() if r > 0 and n in NODES}
    return [r for r in CREW_TREE.regions if r in have]


def lane_name(region: str) -> str:
    r = CREW_TREE.regions[region]
    return f"{r['emoji']} {r['name']}"


def on_duty(m: dict) -> bool:
    return m.get("duty", True)


def duty(c) -> list[dict]:
    """Crew on duty: they fight on foot and man ship posts."""
    return [m for m in members(c) if on_duty(m)]


def owned(m: dict) -> set[str]:
    """Crew board nodes this crew member has at least one rank in (and the start)."""
    return {ROOT} | {n for n, r in m.get("ranks", {}).items() if r > 0 and n in CREW_TREE.nodes}


def open_nodes(m: dict) -> list[str]:
    """Nodes this crew member can train next: ranks left, and the node before it trained."""
    have, ln = owned(m), lanes(m)
    full = len(ln) >= MAX_LANES
    return [n for n in NODES if rank(m, n) < ranks_of(n)
            and (n in have or CREW_TREE.links[n] & have and CREW_TREE.nodes[n].get("parent") in have)
            and not (full and lane(n) not in ln)]


def train_cost(m: dict, node: str) -> int | None:
    if node not in NODES:
        return None
    r = rank(m, node)
    return None if r >= ranks_of(node) else CREW_TREE.nodes[node]["rank_cost"][r]


def train(c, crew_id, node: str) -> tuple[bool, str]:
    m = find(c, crew_id)
    if not m or node not in NODES:
        return False, "Pick a crew member and a skill."
    cost = train_cost(m, node)
    if cost is None:
        return False, f"{NODES[node][0]} is maxed out."
    ln = lanes(m)
    if len(ln) >= MAX_LANES and lane(node) not in ln:
        return False, (f"**{m['name']}** already trains {MAX_LANES} branches ({', '.join(lane_name(r) for r in ln)}). "
                       "Retrain them to pick different ones, or train another crew member for that.")
    if node not in open_nodes(m):
        before_it = CREW_TREE.nodes[CREW_TREE.nodes[node]["parent"]]["name"]
        return False, f"Train **{before_it}** first: {NODES[node][0]} branches off it."
    d = data(c)
    if d["xp"] < cost:
        return False, f"That costs **{cost:,} crew XP**; you have {d['xp']:,}."
    before = level(m)
    d["xp"] -= cost
    m.setdefault("ranks", {})[node] = rank(m, node) + 1
    m["spent"] = m.get("spent", 0) + cost
    up = f" They're now **level {level(m)}**!" if level(m) > before else ""
    return True, f"✅ **{m['name']}**: {NODES[node][1]} {NODES[node][0]} rank {rank(m, node)} ({cost:,} crew XP).{up}"


def retrain(c, crew_id) -> tuple[bool, str]:
    """Wipe a crew member's Crew board: RETRAIN_REFUND of the crew XP spent on it goes back into the pool (their
    level drops to match what's still invested)."""
    m = find(c, crew_id)
    if not m:
        return False, "No such crew member."
    if not c.docked:
        return False, "Dock at a station to retrain crew."
    spent = sum(sum(CREW_TREE.nodes[n]["rank_cost"][:r]) for n, r in m.get("ranks", {}).items() if n in NODES)
    if not spent:
        return False, f"**{m['name']}** hasn't trained anything yet."
    back = int(spent * RETRAIN_REFUND)
    m["ranks"] = {}
    m["spent"] = max(0, m.get("spent", 0) - spent)
    data(c)["xp"] += back
    return True, (f"🔄 **{m['name']}** forgets their training: **{back:,} crew XP** back in the pool "
                  f"({spent - back:,} lost). Pick up to {MAX_LANES} new branches.")


def set_duty(c, crew_id, on: bool) -> tuple[bool, str]:
    m = find(c, crew_id)
    if not m:
        return False, "No such crew member."
    if on and not on_duty(m):
        if len(duty(c)) >= ON_DUTY:
            return False, f"You already have {ON_DUTY} crew on duty: bench one of them first."
        m["duty"] = True
        return True, f"🟢 **{m['name']}** is on duty: they fight beside you and can man a ship post."
    if not on and on_duty(m):
        m["duty"], left = False, m.get("post")
        m["post"] = None
        return True, (f"🪑 **{m['name']}** is on the bench" + (f" and leaves the {POSTS[left][0]} post." if left else "."))
    return True, f"**{m['name']}** is already {'on duty' if on else 'on the bench'}."


def set_post(c, crew_id, post: str | None) -> tuple[bool, str]:
    m = find(c, crew_id)
    if not m:
        return False, "No such crew member."
    if post and post not in POSTS:
        return False, "No such post."
    if post and not on_duty(m):
        return False, f"**{m['name']}** is on the bench: put them on duty first."
    note = ""
    if post:
        for other in members(c):
            if other["id"] != m["id"] and other.get("post") == post:
                other["post"] = None
                note = f" ({other['name']} steps down from it.)"
    m["post"] = post
    if not post:
        return True, f"**{m['name']}** has no ship post now."
    return True, f"{POSTS[post][1]} **{m['name']}** is your ship's **{POSTS[post][0]}**.{note}"


# ---------------------------------------------------------------- what crew give
def post_bonus(m: dict) -> dict[str, float]:
    """The License-board perks this crew member gives from their post (empty with no post)."""
    post = m.get("post")
    if post not in POSTS:
        return {}
    b = f"post_{post}"
    r = rank(m, b) + rank(m, f"{b}_2") + POST_CAP_RANKS * rank(m, f"{b}_cap")
    boost = 1 + LEVEL_BOOST * (level(m) - 1)
    base = 0.5 if r == 0 else r  # an untrained crew member at a post still helps a little
    return {k: v * base * boost for k, v in POSTS[post][2].items()}


def perk(c, key: str) -> float:
    """Crew post bonuses for one License-board perk key (added to professions.perk)."""
    return sum(post_bonus(m).get(key, 0) for m in duty(c))


def foot_stats(owner_stats: dict, m: dict) -> dict:
    """A crew member's stats on foot: a share of yours, plus their crew board."""
    lv = level(m) - 1
    bonus = {}
    for node, (_, _, per) in NODES.items():  # foot branches carry the passives (post nodes have none)
        for k, v in per.items():
            bonus[k] = bonus.get(k, 0) + v * rank(m, node)
    base = SHARE_BASE + SHARE_PER_LEVEL * lv
    share = {"hp": base + bonus.get("share_hp", 0), "str": base + bonus.get("share_atk", 0),
             "mag": base + bonus.get("share_atk", 0), "def": base + bonus.get("share_def", 0)}
    out = dict(owner_stats)
    for st, k in share.items():
        out[st] = max(1, round(owner_stats.get(st, 0) * k))
    out["spd"] = max(1, owner_stats.get("spd", 5) - 2 + bonus.get("spd", 0))  # a step slower than you
    for st in ("eva", "crit", "acc"):
        out[st] = owner_stats.get(st, 0) + bonus.get(st, 0)
    return out


def fighter(owner, m: dict):
    from .combat import Fighter
    sprite = dict(owner.class_info.get("sprite", {}))  # drawn like you, in their own colours
    sprite["color"] = list(m.get("look") or LOOKS[0])
    return Fighter(m["name"], "players", foot_stats(owner.stats(), m), owner.abilities(), dict(owner.passives()),
                   sprite=sprite, attack_stat=owner.class_info.get("attack_stat", "str"))


def fill(chars: list, slots: int) -> list:
    """Crew fighters for the empty slots of a fight on foot: everyone's crew, highest level first."""
    if slots <= 0:
        return []
    pool_ = [(level(m), m.get("spent", 0), c, m) for c in chars for m in duty(c)]
    pool_.sort(key=lambda t: (-t[0], -t[1]))
    return [fighter(c, m) for _, _, c, m in pool_[:slots]]


def boost(crew_fighters: list) -> float:
    """How much bigger the enemy group gets for these crew fighters."""
    return 1 + THREAT * len(crew_fighters)


def describe(m: dict) -> str:
    """One line: level, post, foot training."""
    post = m.get("post")
    if not on_duty(m):
        p = "🪑 on the bench"
    else:
        p = f"{POSTS[post][1]} {POSTS[post][0]} (rank {rank(m, 'post_' + post)})" if post else "no ship post"
    ln = lanes(m)
    return f"Level {level(m)} · {p} · {len(ln)}/{MAX_LANES} branches" + (f" ({', '.join(CREW_TREE.regions[r]['name'] for r in ln)})" if ln else "")
