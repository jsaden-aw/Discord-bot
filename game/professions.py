"""Professions: Mining, Industry, Trade and Navigation.

Each has its own small license board (data/professions.json, made by tools/gen_professions.py). Finishing a
job (a mining run, a hack, a manufacturing job, a big sale...) pays PP (profession points) straight to that
profession's board. Your rank in a profession goes up every RANK_PP points earned.
Perks are plain numbers keyed by name (e.g. mining_yield 0.05) that game/universe.py adds up with perk().
"""
from .data import PROFESSIONS_RAW, SHIP_BOARD_RAW
from .skilltree import SkillTree

PROF_TREES: dict[str, SkillTree] = {pid: SkillTree(raw) for pid, raw in PROFESSIONS_RAW.items()}
SHIP_TREE = SkillTree(SHIP_BOARD_RAW)  # the License board, paid in LP
SHIP_INFO = {k: SHIP_BOARD_RAW[k] for k in ("name", "emoji", "color", "blurb", "start")}
PROF_INFO: dict[str, dict] = {pid: {k: raw[k] for k in ("name", "emoji", "color", "blurb", "start")}
                              for pid, raw in PROFESSIONS_RAW.items()}
JOBS = {  # how each profession earns PP, shown on the profession screens
    "mining": "PP from ⛏️ Ferrocline corp jobs: deliver ore or minerals (+1 to +3). Mining itself pays in ore.",
    "industry": "PP from 🏭 Halvorsen-Teague corp jobs: manufacture and deliver an order (+2 to +3).",
    "trade": "PP from 📦 Lantern Line corp jobs: courier sealed crates or procure goods (+1 to +3).",
    "navigation": "PP from 🔐 Quietus corp jobs: recover salvage, data cores and relics (+1 to +3).",
}
for _pid, _info in PROF_INFO.items():
    _info["jobs"] = JOBS.get(_pid, "PP from finishing jobs")
STARTING_PP = 2
RANK_PP = 5  # PP earned per profession rank (a rank is just a badge of how much you've done)


def prof(c, pid: str) -> dict:
    """This character's progress in one profession (made on first use)."""
    p = c.prof.get(pid)
    if p is None:
        p = c.prof[pid] = {"level": 1, "xp": 0, "pp": STARTING_PP, "unlocked": [PROF_INFO[pid]["start"]]}
    return p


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


def ensure_free_ship_nodes(c) -> None:
    for nid in FREE_SHIP_NODES:
        if nid not in c.ship_nodes:
            c.ship_nodes.append(nid)


def perk(c, key: str) -> float:
    """Total of one perk across every profession board and the ship board this character has nodes on."""
    total = sum(SHIP_TREE.nodes.get(nid, {}).get("passive", {}).get(key, 0) for nid in c.ship_nodes)
    for pid, p in c.prof.items():
        tree = PROF_TREES.get(pid)
        if not tree:
            continue
        for nid in p.get("unlocked", []):
            total += tree.nodes.get(nid, {}).get("passive", {}).get(key, 0)
    return total


def earn_pp(c, pid: str, amount: int) -> str:
    """A finished job pays PP to one profession board. Returns a note for the player ("" for nothing)."""
    amount = int(amount)
    if amount <= 0:
        return ""
    p = prof(c, pid)
    before = p["level"]
    p["pp"] += amount
    p["earned"] = p.get("earned", 0) + amount
    p["level"] = 1 + p["earned"] // RANK_PP
    info = PROF_INFO[pid]
    note = f"\n{info['emoji']} **+{amount} PP** for the {info['name']} board ({p['pp']} to spend)."
    if p["level"] > before:
        note += f" {info['name']} rank **{p['level']}**!"
    return note


def unlock_ship(c, node_id: str) -> tuple[bool, str]:
    """Spend LP on a 🚀 License board node."""
    ok, reason = SHIP_TREE.can_unlock(node_id, set(c.ship_nodes), c.ap)
    if not ok:
        return False, reason.replace("AP", "LP")
    c.ap -= SHIP_TREE.cost(node_id)
    c.ship_nodes.append(node_id)
    node = SHIP_TREE.nodes[node_id]
    return True, f"Unlocked **{node['name']}**: {node.get('desc', '')}"


def unlock_prof(c, pid: str, node_id: str) -> tuple[bool, str]:
    tree = PROF_TREES.get(pid)
    if not tree:
        return False, "No such profession."
    p = prof(c, pid)
    owned = set(p["unlocked"])
    ok, reason = tree.can_unlock(node_id, owned, p["pp"])
    if not ok:
        return False, reason.replace("AP", "PP")
    p["pp"] -= tree.cost(node_id)
    p["unlocked"].append(node_id)
    node = tree.nodes[node_id]
    return True, f"Unlocked **{node['name']}**: {node.get('desc', '')}"
