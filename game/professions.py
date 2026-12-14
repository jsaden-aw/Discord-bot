"""Professions: Mining, Industry, Trade, Navigation, Hacking, Exploration, Salvaging, Research and Diplomacy.

One 🛠️ Profession board (data/prof_board.json, made by tools/gen_profboard.py) with a slice per profession, like
the License board. Two separate things:
- **PP** (c.pp), one pool spent anywhere on the board. PP only comes from work somebody hires you for: 📋 corp
  jobs, 🧭 relic hunts and 🪐 distress calls (earn_pp). Mining, trading or building on your own never pays PP, so
  you always know when you're earning it.
- **Rank** (1-10 in each profession): doing that profession's work raises it (practice), and so do its corp jobs.
  The big skills and unlocks need a rank in their profession, so the best mining nodes need you to mine.
Perks are plain numbers keyed by name (e.g. mining_yield 0.05) that game/universe.py adds up with perk().
"""
from .data import PROF_BOARD_RAW, PROFESSIONS_RAW, SHIP_BOARD_RAW
from .skilltree import SkillTree

PROF_TREE = SkillTree(PROF_BOARD_RAW)  # the Profession board, paid in PP
SHIP_TREE = SkillTree(SHIP_BOARD_RAW)  # the License board, paid in LP

SHIP_INFO = {k: SHIP_BOARD_RAW[k] for k in ("name", "emoji", "color", "blurb", "start")}
PROF_INFO: dict[str, dict] = {pid: {"name": r["name"], "emoji": r["emoji"], "color": r["color"],
                                    "blurb": PROFESSIONS_RAW.get(pid, {}).get("blurb", ""), "start": f"{pid}_root"}
                              for pid, r in PROF_BOARD_RAW["regions"].items()}
JOBS = {  # where each profession's PP comes from (chores somebody hires you for), and what raises its rank
    "mining": "PP from ⛏️ Ferrocline jobs (deliver ore or minerals) · rank from mining",
    "industry": "PP from 🏭 Halvorsen-Teague build orders · rank from finishing manufacturing jobs",
    "trade": "PP from 📦 Lantern Line procurement jobs · rank from selling at a profit",
    "navigation": "PP from 📦 Lantern Line courier runs · rank from gate jumps with cargo aboard",
    "hacking": "PP from 🔐 Quietus jobs (data cores, lattice, relics) · rank from hacking",
    "exploration": "PP from 🧭 relic hunts · rank from scanning down signatures",
    "salvaging": "PP from 🔐 Quietus jobs (salvaged parts, reaver tags) · rank from salvage you recover",
    "research": "PP from 🏭 research commissions · rank from finishing research and copy jobs",
    "diplomacy": "PP from 🪐 distress calls · rank from standing you gain",
}
for _pid, _info in PROF_INFO.items():
    _info["jobs"] = JOBS.get(_pid, "PP from corp jobs")
STARTING_PP = 200  # enough for a first ranked skill or two
PP_PER_UNIT = 40  # a corp job worth "+2" pays 80 PP (job["pp"] is in these units)
RANK_XP = [0, 10, 25, 45, 70, 100, 140, 190, 250, 320]  # practice needed for rank 1..10 (a corp job is 1-4)
MAX_RANK = len(RANK_XP)
PP_VERSION = 2  # v2: one Profession board and one PP pool (older saves are refunded on load)
FREE_PROF_NODES = list(PROF_BOARD_RAW.get("free", [PROF_BOARD_RAW["start"]]))


def prof(c, pid: str) -> dict:
    """This character's rank in one profession: {"level": rank 1-10, "xp": practice so far} (made on first use)."""
    p = c.prof.get(pid)
    if p is None:
        p = c.prof[pid] = {"level": 1, "xp": 0}
    return p


def rank_for(xp: float) -> int:
    return max(r + 1 for r, need in enumerate(RANK_XP) if xp >= need)


def practice(c, pid: str, amount: float) -> str:
    """Doing a profession's work raises its rank (never PP). Returns a note only when the rank goes up."""
    if amount <= 0 or pid not in PROF_INFO:
        return ""
    p = prof(c, pid)
    before = p["level"]
    p["xp"] = round(p.get("xp", 0) + amount, 3)
    p["level"] = rank_for(p["xp"])
    if p["level"] > before:
        info = PROF_INFO[pid]
        return f"\n{info['emoji']} **{info['name']} rank {p['level']}!** New nodes may have opened on the 🛠️ Profession board."
    return ""


def next_rank_text(c, pid: str) -> str:
    """'rank 3 · 12/20 to rank 4' style progress."""
    p = prof(c, pid)
    if p["level"] >= MAX_RANK:
        return f"rank {p['level']} (max)"
    lo, hi = RANK_XP[p["level"] - 1], RANK_XP[p["level"]]
    return f"rank {p['level']} · {p.get('xp', 0) - lo:g}/{hi - lo} to rank {p['level'] + 1}"


FREE_SHIP_NODES = list(SHIP_BOARD_RAW.get("free", [SHIP_BOARD_RAW["start"]]))  # everyone owns these
# The first 🚀 board (v1) gave licenses for whole hull classes; these are the nodes that replace them.
V1_LICENSES = {
    "hull_frigate": ["lic_halberd", "lic_cinder", "lic_gadfly"],
    "hull_bc": ["lic_rampart", "lic_penitent", "lic_privateer"],
    "hull_bs": ["lic_sovereign", "lic_reliquary", "lic_free_admiral"],
    "hull_marauder": ["lic_arbiter", "lic_pyre_saint", "lic_liberator"],
    "hull_titan": ["lic_aegis_throne", "lic_last_rite", "lic_open_sky"],
    "hull_mining2": ["lic_bedrock"], "hull_mining3": ["lic_maw"], "hull_haul2": ["lic_packhorse"],
    "hull_haul3": ["lic_atlas"], "hull_gas1": ["lic_siphon"], "hull_gas2": ["lic_mistcaller"],
    "hull_gas3": ["lic_vortex"],
    "rig_adv": ["lic_fire_control_rig", "lic_gravimetric_rig", "lic_sleeper_core_rig"],
    "extra_upgrade": ["sk_fitting_mastery"], "extra_rig": ["sk_rig_mastery"],
}


def grant_ship_node(c, node_id: str) -> None:
    """Give a License board node for free, with every node on the way to it from the centre."""
    while node_id and node_id not in c.ship_nodes:
        c.ship_nodes.append(node_id)
        node_id = SHIP_TREE.nodes[node_id].get("parent")


def migrate_ship_board(c, old_board: dict) -> int:
    """Move a save from the v1 🚀 board (hull classes, generic perks) to the current one. Licenses you held come
    across as the matching nodes; LP spent on everything else comes back. Ships and parts you already own get
    their licenses too. Returns the LP refunded."""
    from .data import HULLS, PARTS
    old_nodes, old_costs = old_board["nodes"], old_board["costs"]
    held = [n for n in c.ship_nodes if n in old_nodes and n not in SHIP_TREE.nodes]
    c.ship_nodes = [n for n in c.ship_nodes if n in SHIP_TREE.nodes]
    refund = 0
    for n in held:
        keys = [k for k in old_nodes[n].get("passive", {}) if k in V1_LICENSES]
        if keys:
            for k in keys:
                for nid in V1_LICENSES[k]:
                    grant_ship_node(c, nid)
        elif old_nodes[n]["kind"] != "keystone":
            refund += old_costs[old_nodes[n]["kind"]]
    keys = {HULLS[s["hull"]].get("license") for s in c.ships if s.get("hull") in HULLS}
    for s in c.ships:
        keys |= {PARTS[p].get("license") for p in s.get("upgrades", []) + s.get("rigs", []) if p in PARTS}
    keys |= {PARTS[p].get("license") for p in c.parts if p in PARTS}
    for nid, node in SHIP_TREE.nodes.items():
        if keys & set(node.get("passive", {})):
            grant_ship_node(c, nid)
    c.ap += refund
    return refund


def refund_license_prices(c, old_prices: dict) -> int:
    """The License board got cheaper (v4): give back the difference on every node you bought at the old price.
    Returns the LP refunded."""
    back = sum(max(0, old_prices.get(n, 0) - SHIP_TREE.cost(n)) for n in set(c.ship_nodes) if n in SHIP_TREE.nodes)
    c.ap += back
    return back


def ensure_free_ship_nodes(c) -> None:
    for nid in FREE_SHIP_NODES:
        if nid not in c.ship_nodes:
            c.ship_nodes.append(nid)


def perk(c, key: str) -> float:
    """Total of one perk across every profession board and the ship board this character has nodes on."""
    from . import crew  # 👥 crew at their ship posts
    total = sum(SHIP_TREE.nodes.get(nid, {}).get("passive", {}).get(key, 0) for nid in c.ship_nodes)
    return (total + sum(PROF_TREE.nodes.get(nid, {}).get("passive", {}).get(key, 0) for nid in c.prof_nodes)
            + crew.perk(c, key) + ship_perk(c, key))


def ship_perk(c, key: str) -> float:
    """🛠️ A profession story ship's gear, while it's your active ship: its bonus × your rank in that profession."""
    from .data import HULLS
    ships = getattr(c, "ships", None) or []
    i = getattr(c, "active_ship", -1)
    if not 0 <= i < len(ships):
        return 0.0
    h = HULLS.get(ships[i]["hull"], {})
    per = h.get("prof_perks", {}).get(key)
    return per * prof(c, h["prof"])["level"] if per else 0.0


def earn_pp(c, pid: str, amount: float) -> str:
    """A job somebody hired you for pays PP into your one pool (amount is in job units: a "+2" job pays 80 PP) and
    counts as practice for that profession. Returns a note."""
    if amount <= 0 or pid not in PROF_INFO:
        return ""
    pp = round(amount * PP_PER_UNIT)
    c.pp += pp
    from . import crew  # 👥 crew XP on top
    crew.earn(c, pp)
    return f"\n🛠️ **+{pp:,} PP** ({c.pp:,} to spend on the Profession board)" + practice(c, pid, amount)


def ship_ranks(node_id: str) -> int:
    """How many times a License board node can be bought (ranked licenses: 5; everything else: 1)."""
    return SHIP_TREE.nodes.get(node_id, {}).get("ranks", 1)


def ship_rank(c, node_id: str) -> int:
    """How many ranks of a node you hold (each rank is one more copy of it in c.ship_nodes)."""
    return c.ship_nodes.count(node_id)


def ship_price(c, node_id: str) -> int:
    """LP for the next rank of a node (or the node itself); 0 once it's maxed."""
    node = SHIP_TREE.nodes.get(node_id)
    if not node:
        return 0
    have = ship_rank(c, node_id)
    if "rank_cost" in node:
        return node["rank_cost"][have] if have < len(node["rank_cost"]) else 0
    return SHIP_TREE.cost(node_id)


def ship_available(c) -> list[str]:
    """Nodes you could buy next: new ones linked to yours, and ranked ones you haven't maxed. Cheapest first."""
    owned = set(c.ship_nodes)
    more = [n for n in owned if n in SHIP_TREE.nodes and ship_rank(c, n) < ship_ranks(n)]
    return sorted(set(SHIP_TREE.available(owned)) | set(more), key=lambda n: (ship_price(c, n), n))


def ship_rank_text(c, node_id: str) -> str:
    """' (rank 2/5)' for a ranked node, else ''."""
    ranks = ship_ranks(node_id)
    return f" (rank {ship_rank(c, node_id)}/{ranks})" if ranks > 1 else ""


def unlock_ship(c, node_id: str) -> tuple[bool, str]:
    """Spend LP on a 🚀 License board node, or on the next rank of a ranked one."""
    owned = set(c.ship_nodes)
    price = ship_price(c, node_id)
    if node_id in owned and node_id in SHIP_TREE.nodes and ship_rank(c, node_id) < ship_ranks(node_id):
        if c.ap < price:
            return False, f"You need {price:,} LP (you have {c.ap:,})."
    else:
        ok, reason = SHIP_TREE.can_unlock(node_id, owned, c.ap, price)
        if not ok:
            return False, reason.replace("AP", "LP")
    c.ap -= price
    c.ship_nodes.append(node_id)
    node = SHIP_TREE.nodes[node_id]
    return True, f"Unlocked **{node['name']}**{ship_rank_text(c, node_id)}: {node.get('desc', '')}"


def prof_ranks(node_id: str) -> int:
    return PROF_TREE.nodes.get(node_id, {}).get("ranks", 1)


def prof_rank_held(c, node_id: str) -> int:
    return c.prof_nodes.count(node_id)


def prof_price(c, node_id: str) -> int:
    """PP for the next rank of a node (or the node itself); 0 once it's maxed."""
    node = PROF_TREE.nodes.get(node_id)
    if not node:
        return 0
    if "rank_cost" in node:
        have = prof_rank_held(c, node_id)
        return node["rank_cost"][have] if have < len(node["rank_cost"]) else 0
    return PROF_TREE.cost(node_id)


def rank_needed(c, node_id: str) -> tuple[str, int] | None:
    """(profession, rank) a node needs that you don't have yet, else None."""
    node = PROF_TREE.nodes.get(node_id, {})
    need = node.get("rank", 0)
    if need and prof(c, node["region"])["level"] < need:
        return node["region"], need
    return None


def prof_available(c) -> list[str]:
    """Nodes you could buy next (new ones linked to yours, ranked ones not maxed), whatever your rank. Cheapest first."""
    owned = set(c.prof_nodes)
    more = [n for n in owned if n in PROF_TREE.nodes and prof_rank_held(c, n) < prof_ranks(n)]
    return sorted(set(PROF_TREE.available(owned)) | set(more), key=lambda n: (prof_price(c, n), n))


def unlock_prof(c, node_id: str) -> tuple[bool, str]:
    """Spend PP on a 🛠️ Profession board node, or the next rank of a ranked one."""
    if node_id not in PROF_TREE.nodes:
        return False, "That node doesn't exist."
    owned = set(c.prof_nodes)
    price = prof_price(c, node_id)
    gap = rank_needed(c, node_id)
    if gap:
        info = PROF_INFO[gap[0]]
        return False, (f"Needs {info['emoji']} **{info['name']} rank {gap[1]}** (you're {next_rank_text(c, gap[0])}). "
                       f"Rank comes from doing the work: {info['jobs'].split(' · ')[-1]}.")
    if node_id in owned and prof_rank_held(c, node_id) < prof_ranks(node_id):
        if c.pp < price:
            return False, f"You need {price:,} PP (you have {c.pp:,})."
    else:
        ok, reason = PROF_TREE.can_unlock(node_id, owned, c.pp, price)
        if not ok:
            return False, reason.replace("AP", "PP")
    c.pp -= price
    c.prof_nodes.append(node_id)
    node = PROF_TREE.nodes[node_id]
    ranks = prof_ranks(node_id)
    tag = f" (rank {prof_rank_held(c, node_id)}/{ranks})" if ranks > 1 else ""
    return True, f"Unlocked **{node['name']}**{tag}: {node.get('desc', '')}"


def ensure_free_prof_nodes(c) -> None:
    for nid in FREE_PROF_NODES:
        if nid not in c.prof_nodes:
            c.prof_nodes.append(nid)


def migrate_professions(c, old_raw: dict) -> int:
    """v1 had nine small boards, each with its own PP. Everything you held or spent there comes back as PP in the
    one pool (old units × PP_PER_UNIT, less the free starting PP every board gave), your practice carries over as
    rank, and the old nodes are gone: rebuy what you like on the new board. Returns the PP refunded."""
    old_scale = {"diplomacy": 3, "industry": 4, "research": 4}
    units = 0.0
    for pid, p in list(c.prof.items()):
        raw = old_raw.get(pid)
        if not raw or not isinstance(p, dict):
            continue
        spent = 0
        for nid in p.get("unlocked", []):
            node = raw["nodes"].get(nid)
            if node and node["kind"] != "keystone":
                base = node["cost"] if node.get("cost") is not None else raw["costs"][node["kind"]]
                spent += base * old_scale.get(pid, 8)
        units += max(0, p.get("pp", 0) + spent - 8)
        xp = p.get("earned", 0)
        c.prof[pid] = {"level": rank_for(xp), "xp": xp}
    back = round(units * PP_PER_UNIT)
    c.pp += back
    return back
