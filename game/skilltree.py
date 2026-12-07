"""The skill grid: a graph of nodes you unlock by moving out from ones you own."""
from collections import defaultdict

from .data import ABILITIES, SKILL_TREE_RAW


class SkillTree:
    def __init__(self, raw: dict):
        self.regions: dict = raw["regions"]
        self.nodes: dict = raw["nodes"]
        self.costs: dict = raw["costs"]
        self.links: dict[str, set[str]] = defaultdict(set)
        for a, b in raw["links"]:
            if a not in self.nodes or b not in self.nodes:
                raise ValueError(f"Link refers to unknown node: {a} <-> {b}")
            self.links[a].add(b)
            self.links[b].add(a)
        for node_id, node in self.nodes.items():
            if node.get("kind") == "ability" and node["ability"] not in ABILITIES:
                raise ValueError(f"Node {node_id} uses unknown ability {node['ability']}")

    def cost(self, node_id: str) -> int:
        return self.costs[self.nodes[node_id]["kind"]]

    def available(self, unlocked: set[str]) -> list[str]:
        """Nodes you could unlock next: linked to something you own, not owned yet."""
        frontier = set()
        for node_id in unlocked:
            frontier |= self.links[node_id]
        return sorted(frontier - unlocked)

    def can_unlock(self, node_id: str, unlocked: set[str], ap: int) -> tuple[bool, str]:
        if node_id not in self.nodes:
            return False, "That node doesn't exist."
        if node_id in unlocked:
            return False, "You already have that node."
        if not (self.links[node_id] & unlocked):
            return False, "That node isn't connected to anything you've unlocked."
        if ap < self.cost(node_id):
            return False, f"You need {self.cost(node_id)} AP (you have {ap})."
        return True, ""

    def describe(self, node_id: str) -> str:
        """Short text for what a node gives, e.g. '+2 STR' or 'Ability: Fireball'."""
        node = self.nodes[node_id]
        parts = []
        if node.get("stats"):
            parts.append(", ".join(f"+{v} {k.upper()}" for k, v in node["stats"].items()))
        if node.get("ability"):
            parts.append(f"Ability: {ABILITIES[node['ability']]['name']}")
        if node.get("passive"):
            parts.append(node.get("desc", "Passive"))
        return " · ".join(parts)

    def region_label(self, node_id: str) -> str:
        r = self.regions[self.nodes[node_id]["region"]]
        return f"{r['emoji']} {r['name']}"


TREE = SkillTree(SKILL_TREE_RAW)
