"""Loads the game content (classes, abilities, enemies, skill tree) from data/*.json."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load(name: str):
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


CLASSES: dict = _load("classes.json")
ABILITIES: dict = _load("abilities.json")
ENEMIES: list = _load("enemies.json")
SKILL_TREE_RAW: dict = _load("skill_tree.json")
