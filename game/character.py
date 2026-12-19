"""Player characters: saved data plus the stats worked out from class, level and skill grid."""
from dataclasses import dataclass, field

from .data import CLASS_COMBOS, CLASSES, ITEMS, PROF_BOARD_RAW, SHIP_BOARD_RAW, STARTER_CLASSES
from .skilltree import THIRD_LICENSE_SP, TREE
from .universe import ship_combat

STATS = ("hp", "str", "mag", "def", "spd", "crit", "critdmg", "acc", "eva", "res")
BASE_PCT = {"crit": 5, "critdmg": 150, "acc": 0, "eva": 0, "res": 0}  # defaults for the % stats
STARTING_AP = 300  # enough for three stat nodes
LP_VERSION = 4  # v2: LP ×100 (costs went from 1-8 to 100-1,000); v3: a License board node per hull and part;
# v4: cheaper License board with ranked skills (the difference is refunded)
SP_VERSION = 3  # v2: no more injecting; your level comes from SP spent on the skill board
#                v3: board prices grow away from your class; boards reset once, refunding a third of SP spent
RESET_V3_SHARE = 1 / 3
# Clone insurance: (SP it protects when you die, price in credits). One death uses it up.
INSURANCE = ((2_500, 150), (10_000, 300))
POS_CLONE_COST = 500  # growing a clone in a wormhole tower's clone bay
AP_PER_LEVEL = 0  # levels give stats only; LP comes from merc fights
MAX_SUPPLY = 5  # most of one supply item you can carry
SELL_BACK = 0.5  # share of the price you get back when selling gear
STARTER_CAP = 10  # the level Juno's Last Run is tuned for (it's open at any level; there's no level cap)
RESPEC_BASE = 250  # a skill board reset costs this much plus RESPEC_PER_LEVEL per level
RESPEC_PER_LEVEL = 50
STATE_FIELDS = ("sp", "clone", "location", "docked", "site", "wh", "ships", "active_ship", "parts", "cargo",
                "blueprints", "jobs", "mining", "prof", "flags", "standing", "done", "game",
                "orders", "stash", "intel", "missions", "lp_v", "bookmarks", "ship_nodes", "priority", "sp_v",
                "transit", "fit_v", "store", "bps", "store_v", "slots_v", "pp", "prof_nodes", "pp_v")


def combo_title(classes) -> str | None:
    """The title for holding these class licenses together, or None for 0-1 licenses."""
    classes = sorted(set(classes))
    if len(classes) < 2:
        return None
    return CLASS_COMBOS.get("+".join(classes))


def xp_to_next(level: int) -> int:
    """SP you need to spend on the skill board to go from this level to the next."""
    return 50 * level


def level_for(spent: int) -> tuple[int, int]:
    """(level, SP into that level) for this much SP spent on the skill board."""
    level = 1
    while spent >= xp_to_next(level):
        spent -= xp_to_next(level)
        level += 1
    return level, spent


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
    gear: list[str] = field(default_factory=list)  # item ids you own, in the order you bought them
    equipped: dict[str, str] = field(default_factory=dict)  # slot (weapon/armor) -> item id
    supplies: dict[str, int] = field(default_factory=dict)  # consumable item id -> how many you carry
    # Everything below is saved together in the "state" column (see to_state / load_state).
    sp: int = 0  # unspent skill points from missions on foot: spend them on the skill board (lost if you die)
    clone: dict = field(default_factory=lambda: {"station": "port_calder", "insured": 0})  # where you wake up, and
    #                                                      how much unspent SP your insurance protects
    location: str = "teshra"  # a system id, or "wh-<id>" inside a wormhole
    docked: str | None = "port_calder"  # the station you're docked at, or None in space
    site: str | None = None  # where you are in space: "station:<id>", "gate:<system>", "belt:<ore>", "anom:<id>",
    #                          "site:<id>" (combat site), "sig:<id>" (wormhole signature), or None (deep space)
    wh: dict | None = None  # the wormhole you're in: id, cls, expires, home
    ships: list = field(default_factory=list)  # {hull, name, upgrades, rigs}
    active_ship: int = -1
    parts: list = field(default_factory=list)  # old saves only: spare parts before per-station storage (see store)
    cargo: dict = field(default_factory=dict)  # commodity id -> units in the hold
    blueprints: list = field(default_factory=list)  # old saves only: blueprint ids before originals/copies (see bps)
    jobs: list = field(default_factory=list)  # industry jobs: {kind: build/copy/research, bp, station, done_at, ...}
    store: dict = field(default_factory=dict)  # station id -> {part or item id: qty}: spare parts and crafted gear
    bps: list = field(default_factory=list)  # blueprints: {uid, bp, kind: bpo/bpc, runs, lvl, at (station)}
    store_v: int = 1  # 1: per-station storage (older saves are moved over once, on load)
    mining: dict | None = None  # the mining run in progress: {system, ore, start}
    prof: dict = field(default_factory=dict)  # profession id -> {level: rank 1-10, xp: practice}
    pp: int = 200  # 🛠️ PP to spend on the Profession board (game/professions.py STARTING_PP)
    prof_nodes: list = field(default_factory=lambda: list(PROF_BOARD_RAW.get("free", ["prof_root"])))  # 🛠️ board
    pp_v: int = 2  # Profession board rules this save follows (game/professions.py PP_VERSION)
    flags: dict = field(default_factory=dict)  # story progress, e.g. "rustwing"
    standing: dict = field(default_factory=dict)  # faction id -> standing, -10 to +10
    done: dict = field(default_factory=dict)  # anomaly id -> the day you finished it (anomalies are once a day)
    game: dict | None = None  # the hacking or mining mini-game you're playing (see game/minigames.py)
    orders: list = field(default_factory=list)  # market buy/sell orders (see game/market.py)
    stash: dict = field(default_factory=dict)  # station id -> {item: qty}: goods waiting in station hangars
    intel: dict = field(default_factory=dict)  # system id -> {item: mid price, "_t": when you saw it}
    missions: list = field(default_factory=list)  # corp jobs you've accepted (see game/missions.py)
    lp_v: int = LP_VERSION  # which LP scale `ap` is in (older saves are converted on load)
    bookmarks: list = field(default_factory=list)  # wormhole ids you've scanned down (game/jspace.py)
    ship_nodes: list = field(default_factory=lambda: list(SHIP_BOARD_RAW.get("free", ["ship_root"])))  # 🚀 License board (LP)
    priority: list = field(default_factory=list)  # ability ids in the order you want them used; [] = smart auto
    sp_v: int = SP_VERSION  # SP rules this save follows (older saves are converted on load)
    fit_v: int = 1  # 1: ships need fitted weapons and miners (older saves get a civilian fit once, on load)
    slots_v: int = 1  # 1: high, mid and low slots (older saves have modules that no longer fit stored, once)
    transit: dict | None = None  # a gate trip in progress: {id, from, path, legs (arrival times), camp, cost}
    ambush: dict | None = field(default=None, repr=False)  # set (not saved) when pirates jump you: a combat site

    def to_state(self) -> dict:
        return {k: getattr(self, k) for k in STATE_FIELDS}

    def load_state(self, state: dict) -> None:
        for k in STATE_FIELDS:
            if k in state:
                setattr(self, k, state[k])
        if "store_v" not in state:  # saved before per-station storage and blueprint originals/copies
            from .universe import migrate_storage  # imported here: universe imports this module
            migrate_storage(self)
            self.store_v = 1
        if "fit_v" not in state:  # saved before ships needed modules
            from .universe import migrate_fits  # imported here: universe imports this module
            migrate_fits(self)
            self.fit_v = 1
        for b in self.bps:  # 📜 blueprints no longer live at a station: you own them wherever you are
            b["at"] = None
        if "slots_v" not in state:  # saved before high, mid and low slots
            from .universe import migrate_slots  # imported here: universe imports this module
            migrate_slots(self)
            self.slots_v = 1

    @classmethod
    def new(cls, user_id: int, name: str, class_id: str) -> "Character":
        start = CLASSES[class_id]["keystone"]
        return cls(user_id=user_id, name=name, cls=class_id, unlocked={start})

    @property
    def class_info(self) -> dict:
        return CLASSES[self.cls]

    @property
    def licenses(self) -> list[str]:
        """The classes whose license you hold, your starting class first."""
        held = [cid for cid, info in CLASSES.items() if info["keystone"] in self.unlocked]
        return sorted(held, key=lambda cid: (cid != self.cls, cid))

    @property
    def title(self) -> str:
        """What you're called: your class, or the combo name for 2-3 class licenses (e.g. Medic + Warden = Sanctifier)."""
        return combo_title(self.licenses) or self.class_info["name"]

    def stats(self, in_ship: bool = False) -> dict[str, int]:
        """Class base, plus the class's growth for every level after 1, plus board nodes, plus gear.
        in_ship: a fight in space, where the fighter is your ship (hull, fit and License board), not you."""
        if in_ship:
            return ship_combat(self)
        info = self.class_info
        s = {k: info["base"].get(k, BASE_PCT.get(k, 0)) for k in STATS}
        for k, v in info.get("growth", {}).items():
            s[k] += v * (self.level - 1)
        for node_id in self.unlocked:
            for k, v in TREE.nodes[node_id].get("stats", {}).items():
                s[k] += v
        for k, v in self.gear_bonus().items():
            s[k] += v
        s = {k: round(v) for k, v in s.items()}
        s["hp"] = max(1, s["hp"])
        s["spd"] = max(0, s["spd"])
        return s

    def gear_bonus(self) -> dict[str, int]:
        """Stats added by equipped gear."""
        total: dict[str, int] = {}
        for item_id in self.equipped.values():
            for k, v in ITEMS[item_id]["stats"].items():
                total[k] = total.get(k, 0) + v
        return total

    # ---------------------------------------------------------------- shop and gear
    def buy(self, item_id: str) -> tuple[bool, str]:
        item = ITEMS.get(item_id)
        if not item:
            return False, "That item isn't sold here."
        if item.get("crafted"):
            return False, (f"The **{item['name']}** isn't sold in shops: it's built from an advanced blueprint. "
                           "Buy one from another pilot on the 🏪 Exchange, or build it in 🏭 Industry.")
        supply = item["slot"] == "supply"
        if supply and self.supplies.get(item_id, 0) >= MAX_SUPPLY:
            return False, f"You can't carry more than {MAX_SUPPLY} **{item['name']}**."
        if not supply and item_id in self.gear:
            return False, f"You already own the **{item['name']}**."
        if self.gold < item["price"]:
            return False, f"The **{item['name']}** costs **{item['price']} credits**; you have {self.gold}."
        self.gold -= item["price"]
        if supply:
            self.supplies[item_id] = self.supplies.get(item_id, 0) + 1
            return True, (f"Bought a **{item['name']}** for {item['price']} credits "
                          f"(you carry {self.supplies[item_id]}).")
        self.gear.append(item_id)
        return True, f"Bought the **{item['name']}** for {item['price']} credits."

    def take_supply(self, item_id: str) -> bool:
        """Use up one of a supply item. False if you have none."""
        if self.supplies.get(item_id, 0) <= 0:
            return False
        self.supplies[item_id] -= 1
        if not self.supplies[item_id]:
            del self.supplies[item_id]
        return True

    def sell_price(self, item_id: str) -> int:
        it = ITEMS[item_id]
        return int((it.get("base_price") or it["price"]) * SELL_BACK)

    def sell(self, item_id: str) -> tuple[bool, str]:
        if item_id not in self.gear:
            return False, "You don't own that."
        slot = ITEMS[item_id]["slot"]
        if self.equipped.get(slot) == item_id:
            self.unequip(slot)
        self.gear.remove(item_id)
        price = self.sell_price(item_id)
        self.gold += price
        return True, f"Sold the **{ITEMS[item_id]['name']}** for {price} credits."

    def equip(self, item_id: str) -> tuple[bool, str]:
        if item_id not in self.gear:
            return False, "You don't own that."
        item = ITEMS[item_id]
        old = self.equipped.get(item["slot"])
        self.equipped[item["slot"]] = item_id
        swap = f" (swapped out the {ITEMS[old]['name']})" if old and old != item_id else ""
        return True, f"Equipped the **{item['name']}**{swap}."

    def unequip(self, slot: str) -> tuple[bool, str]:
        item_id = self.equipped.pop(slot, None)
        if not item_id:
            return False, f"Nothing equipped as {slot}."
        return True, f"Took off the **{ITEMS[item_id]['name']}**."


    def abilities(self) -> list[str]:
        return sorted({a for n in self.unlocked for a in TREE.node_abilities(n)})

    def ability_order(self) -> list[str]:
        """Your abilities in priority order: your saved order first (abilities you no longer have are dropped),
        then any you haven't placed yet."""
        have = self.abilities()
        placed = [a for a in self.priority if a in have]
        return placed + [a for a in have if a not in placed]

    def passives(self) -> dict[str, float]:
        total: dict[str, float] = {}
        for n in self.unlocked:
            for k, v in TREE.nodes[n].get("passive", {}).items():
                total[k] = total.get(k, 0) + v
        return total

    # ---------------------------------------------------------------- level = SP spent on the board
    @property
    def home_node(self) -> str:
        """Your starting class license: skill board prices grow with every step away from it."""
        return CLASSES[self.cls]["keystone"]

    def node_price(self, node_id: str) -> int:
        price = TREE.price(node_id, self.home_node)
        if node_id in TREE.keystones and node_id not in self.unlocked and TREE.keystone_count(self.unlocked) == 2:
            price += THIRD_LICENSE_SP  # your third class license
        return price

    def price_note(self, node_id: str) -> str:
        """Why a class license costs what it does, when it's your third: '3,000 + 10,000 for a 3rd class license'.
        Empty for everything else."""
        price = self.node_price(node_id)
        base = TREE.price(node_id, self.home_node)
        if price <= base:
            return ""
        return f"{base:,} + {price - base:,} for a 3rd class license"

    def board_paid(self) -> int:
        """SP actually paid for the nodes you own (what a reset refunds). Older saves paid base prices."""
        start = self.home_node
        return int(self.flags.get("board_paid", sum(TREE.cost(n) for n in self.unlocked if n != start)))

    def board_spent(self) -> int:
        """SP spent on the skill board (your starting class license was free)."""
        start = CLASSES[self.cls]["keystone"]
        return sum(TREE.cost(n) for n in self.unlocked if n != start)

    def sync_level(self) -> int:
        """Sets your level from the SP you've spent on the board. Returns levels gained (negative if lost)."""
        before = self.level
        self.level, self.xp = level_for(self.board_spent())
        return self.level - before

    # ---------------------------------------------------------------- respec
    def respec_cost(self) -> int:
        return RESPEC_BASE + RESPEC_PER_LEVEL * self.level

    def respec(self, new_cls: str) -> tuple[bool, str]:
        """Pay credits to wipe the skill board (every SP spent comes back) and pick a starting class again."""
        if new_cls not in STARTER_CLASSES:
            return False, "Pick one of the four starting classes."
        cost = self.respec_cost()
        if self.gold < cost:
            return False, f"A license reset costs **{cost:,} Cr**; you have {self.gold:,}."
        refund = self.board_paid()  # every SP you paid comes back (your starting license was free)
        self.gold -= cost
        self.sp += refund
        self.cls = new_cls
        self.unlocked = {CLASSES[new_cls]["keystone"]}
        self.flags["board_paid"] = 0
        self.sync_level()
        return True, (f"Skill board reset for {cost:,} Cr: **+{refund:,} SP** refunded (spend it again to get your "
                      f"levels back). You're now a **{CLASSES[new_cls]['name']}**.")

    # ---------------------------------------------------------------- SP, clones and death
    def gain_sp(self, amount: int) -> None:
        """Missions on foot pay SP. Spend it on the skill board; until then it's lost if you die (unless your clone
        insurance covers it)."""
        self.sp += max(0, int(amount))
        from . import crew  # 👥 crew XP on top
        crew.earn(self, amount)

    def gain_lp(self, amount: int) -> None:
        """Ship fights and missions pay LP for the 🚀 License board (plus crew XP on top)."""
        self.ap += max(0, int(amount))
        from . import crew
        crew.earn(self, amount)

    @property
    def insured(self) -> int:
        """How much unspent SP your clone insurance protects (0 = none)."""
        return int(self.clone.get("insured", 0))

    def at_risk(self) -> int:
        """Unspent SP you'd lose if you died right now."""
        return max(0, self.sp - self.insured)

    def buy_insurance(self, cover: int, cost: int) -> tuple[bool, str]:
        if cover <= self.insured:
            return False, f"You're already insured for **{self.insured:,} SP**."
        if self.gold < cost:
            return False, f"That policy costs **{cost:,} Cr**; you have {self.gold:,}."
        self.gold -= cost
        self.clone["insured"] = cover
        return True, (f"🛡️ Insured: if you die, up to **{cover:,} unspent SP** survives with your clone. "
                      "One death uses the policy up.")

    def move_clone(self, station: str) -> tuple[bool, str]:
        if self.clone.get("station") == station and not self.clone.get("pos"):
            return False, "Your clone is already here."
        self.clone["station"] = station
        self.clone.pop("pos", None)
        return True, "🧬 Your clone now waits here. This is where you'll wake up if you die."

    def die(self, lose_cargo: bool = False, pos: dict | None = None) -> dict:
        """You died: wake up in your clone. Unspent SP is gone, except what your insurance covers (which uses the
        policy up). Nodes on the skill board, and so your level, are never lost.

        Returns what was lost: sp, saved (SP the insurance kept), levels (always 0), ap, cargo (bool), station."""
        kept = min(self.sp, self.insured)
        lost = {"sp": self.sp - kept, "saved": kept, "levels": 0, "ap": 0, "cargo": False,
                "station": self.clone.get("station", "port_calder")}
        self.sp = kept
        self.transit = None  # a trip in progress ends with you
        if kept:
            self.clone["insured"] = 0
        if lose_cargo and self.cargo:
            self.cargo = {}
            lost["cargo"] = True
        from .data import STATIONS  # the station you wake up at
        st = STATIONS.get(lost["station"]) or STATIONS["port_calder"]
        lost["station"] = st["id"]
        self.location, self.docked, self.site, self.wh, self.mining = st["system"], st["id"], None, None, None
        clone_pos = self.clone.get("pos")
        if pos and clone_pos:  # an online control tower holds your clone: wake up there, in wormhole space
            self.location, self.docked, self.site = clone_pos["system"], None, clone_pos["site"]
            lost["pos"] = True
        self.game = None
        return lost

    def unlock(self, node_id: str) -> tuple[bool, str]:
        price = self.node_price(node_id)
        ok, reason = TREE.can_unlock(node_id, self.unlocked, self.sp, price)
        if not ok:
            return False, reason.replace("AP", "SP")
        before = self.title
        self.flags["board_paid"] = self.board_paid() + price
        self.sp -= price
        self.unlocked.add(node_id)
        self.flags.setdefault("tried", {})["skill"] = self.flags.get("tried", {}).get("skill", 0) + 1  # quest "try" goals
        up = self.sync_level()
        msg = f"Unlocked **{TREE.nodes[node_id]['name']}** ({TREE.describe(node_id)})"
        if up > 0:
            msg += f"\n⬆️ **Level {self.level}!** Your class's stat growth comes with every level."
        if self.title != before:
            msg += f"\n🎖️ With {' + '.join(CLASSES[k]['name'] for k in self.licenses)} you now go by **{self.title}**."
        return True, msg
