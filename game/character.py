"""Player characters: saved data plus the stats worked out from class, level and skill grid."""
from dataclasses import dataclass, field

from .data import CLASSES
from .skilltree import TREE

STATS = ("hp", "str", "mag", "def", "spd")
STARTING_AP = 3
AP_PER_LEVEL = 3
HP_PER_LEVEL = 5


def xp_to_next(level: int) -> int:
    return 50 * level


@dataclass
class Character:
    user_id: int
    name: str
    cls: str
    level: int = 1
    xp: int = 0
    ap: int = STARTING_AP
    gold: int = 0
    unlocked: set[str] = field(default_factory=set)

    @classmethod
    def new(cls, user_id: int, name: str, class_id: str) -> "Character":
        start = CLASSES[class_id]["start_node"]
        return cls(user_id=user_id, name=name, cls=class_id, unlocked={start})

    @property
    def class_info(self) -> dict:
        return CLASSES[self.cls]

    def stats(self) -> dict[str, int]:
        info = self.class_info
        s = dict(info["base"])
        s["hp"] += HP_PER_LEVEL * (self.level - 1)
        s[info["growth"]] += self.level - 1
        for node_id in self.unlocked:
            for k, v in TREE.nodes[node_id].get("stats", {}).items():
                s[k] += v
        return s

    def abilities(self) -> list[str]:
        return sorted(
            TREE.nodes[n]["ability"] for n in self.unlocked if TREE.nodes[n].get("ability")
        )

    def passives(self) -> dict[str, float]:
        total: dict[str, float] = {}
        for n in self.unlocked:
            for k, v in TREE.nodes[n].get("passive", {}).items():
                total[k] = total.get(k, 0) + v
        return total

    def gain_xp(self, amount: int) -> int:
        """Adds XP, handles level-ups, returns how many levels were gained."""
        self.xp += amount
        gained = 0
        while self.xp >= xp_to_next(self.level):
            self.xp -= xp_to_next(self.level)
            self.level += 1
            self.ap += AP_PER_LEVEL
            gained += 1
        return gained

    def unlock(self, node_id: str) -> tuple[bool, str]:
        ok, reason = TREE.can_unlock(node_id, self.unlocked, self.ap)
        if not ok:
            return False, reason
        self.ap -= TREE.cost(node_id)
        self.unlocked.add(node_id)
        return True, f"Unlocked **{TREE.nodes[node_id]['name']}** ({TREE.describe(node_id)})"
