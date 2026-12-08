"""Loads the game content (classes, abilities, enemies, boards, items, contracts, universe, ships...) from data/*.json."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load(name: str):
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _strip(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}  # "_doc" keys are notes, not content


CLASSES: dict = _strip(_load("classes.json"))
STARTER_CLASSES: dict = {k: v for k, v in CLASSES.items() if v.get("starter")}
ABILITIES: dict = _strip(_load("abilities.json"))
STATUSES: dict = _strip(_load("statuses.json"))
ENEMIES: list = _load("enemies.json")
SKILL_TREE_RAW: dict = _load("skill_tree.json")
LEGACY_TREE: dict = _load("legacy_skill_tree.json")  # the old 37-node grid, to refund AP spent on it
ITEMS: dict = _load("items.json")
CONTRACTS: dict = _strip(_load("contracts.json"))
_UNIVERSE = _load("universe.json")
SYSTEMS: dict = _strip(_UNIVERSE)  # star systems you can fly between
WORMHOLE: dict = _UNIVERSE["_wormhole"]  # template for wormhole space
STATIONS: dict = {st["id"]: dict(st, system=sid) for sid, sysinfo in SYSTEMS.items() for st in sysinfo["stations"]}
FACTIONS: dict = _strip(_load("factions.json"))
CLASS_COMBOS: dict = _strip(_load("class_combos.json"))  # "a+b(+c)" -> title for holding those licenses
COMMODITIES: dict = _strip(_load("commodities.json"))  # ores, minerals, trade goods, salvage (ship cargo)
_SHIPS = _load("ships.json")
HULLS: dict = _SHIPS["hulls"]
PARTS: dict = _SHIPS["parts"]  # ship upgrades and rigs
BLUEPRINTS: dict = _strip(_load("blueprints.json"))
PROFESSIONS_RAW: dict = _load("professions.json")  # made by tools/gen_professions.py
SHIP_BOARD_RAW: dict = _load("ship_board.json")  # made by tools/gen_shipboard.py
SHIP_BOARD_V1: dict = _load("ship_board_v1.json")  # the first ship board, kept to move old saves across
SLOTS = ("weapon", "armor")  # gear you wear
SHOP_TABS = ("weapon", "armor", "supply")  # supply = consumables, used between contract stages
