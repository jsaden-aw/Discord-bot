"""The skill board: a graph of nodes you unlock by moving out from ones you own.

Node kinds: stat, ability, passive, and keystone (a class license: a big passive plus 2 abilities).
Everyone starts owning their class's keystone and may hold at most max_keystones of them, but can unlock
every other node, including the ones around another class's keystone.
"""
from collections import defaultdict

from .art import stat_str
from .data import ABILITIES, SKILL_TREE_RAW


class SkillTree:
    def __init__(self, raw: dict):
        self.regions: dict = raw["regions"]
        self.nodes: dict = raw["nodes"]
        self.costs: dict = raw["costs"]
        self.max_keystones: int = raw.get("max_keystones", 3)
        self.legend: dict = raw.get("legend", {})  # kind -> label under the board picture
        self.links: dict[str, set[str]] = defaultdict(set)
        for a, b in raw["links"]:
            if a not in self.nodes or b not in self.nodes:
                raise ValueError(f"Link refers to unknown node: {a} <-> {b}")
            self.links[a].add(b)
            self.links[b].add(a)
        for node_id, node in self.nodes.items():
            for ab in self.node_abilities(node_id):
                if ab not in ABILITIES:
                    raise ValueError(f"Node {node_id} uses unknown ability {ab}")
        self.keystones = {n for n, node in self.nodes.items() if node["kind"] == "keystone"}

    def node_abilities(self, node_id: str) -> list[str]:
        node = self.nodes[node_id]
        return list(node.get("abilities", [])) + ([node["ability"]] if node.get("ability") else [])

    def cost(self, node_id: str) -> int:
        node = self.nodes[node_id]
        return node["cost"] if node.get("cost") is not None else self.costs[node["kind"]]

    def keystone_count(self, unlocked: set[str]) -> int:
        return len(unlocked & self.keystones)

    def available(self, unlocked: set[str]) -> list[str]:
        """Nodes you could unlock next: linked to something you own, not owned yet.

        Keystones drop out once you hold the maximum."""
        frontier = set()
        for node_id in unlocked:
            frontier |= self.links[node_id]
        frontier -= unlocked
        if self.keystone_count(unlocked) >= self.max_keystones:
            frontier -= self.keystones
        # cheapest first, so the unlock menu leads with stats
        return sorted(frontier, key=lambda n: (self.cost(n), n))

    def can_unlock(self, node_id: str, unlocked: set[str], ap: int) -> tuple[bool, str]:
        if node_id not in self.nodes:
            return False, "That node doesn't exist."
        if node_id in unlocked:
            return False, "You already have that node."
        if not (self.links[node_id] & unlocked):
            return False, "That node isn't connected to anything you've unlocked."
        if node_id in self.keystones and self.keystone_count(unlocked) >= self.max_keystones:
            return False, (f"You already hold {self.max_keystones} class licenses (keystones). "
                           "You can still unlock everything around this one.")
        if ap < self.cost(node_id):
            return False, f"You need {self.cost(node_id)} AP (you have {ap})."
        return True, ""

    def describe(self, node_id: str) -> str:
        """Short text for what a node gives, e.g. '+10 ATK' or 'Ability: Railgun'."""
        node = self.nodes[node_id]
        parts = []
        if node.get("stats"):
            parts.append(", ".join(stat_str(k, v) for k, v in node["stats"].items()))
        abilities = self.node_abilities(node_id)
        if abilities:
            parts.append(("Abilities: " if len(abilities) > 1 else "Ability: ")
                         + " + ".join(ABILITIES[a]["name"] for a in abilities))
        if node.get("passive"):
            parts.append(node.get("desc", "Passive"))
        return " · ".join(parts)

    def region_label(self, node_id: str) -> str:
        r = self.regions[self.nodes[node_id]["region"]]
        return f"{r['emoji']} {r['name']}"


TREE = SkillTree(SKILL_TREE_RAW)
