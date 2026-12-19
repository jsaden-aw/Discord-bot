"""Auto-battle engine. Pure Python with no Discord code, so it can be tested on its own.

Stats: HP, ATK (str), TECH (mag), DEF, SPD, plus the % stats CRIT, CRIT DMG, ACC, EVA and RES.
SPD sets the turn order each round, and fighters faster than the other side's average build ⚡ tempo toward extra
turns at the end of the round (11 SPD faster: one every round; see tempo_gain).
A hit lands with BASE_HIT + attacker ACC - target EVA percent (Blind lowers ACC). RES is the chance to shrug
off a debuff.

Status effects live on Fighter.effects as small dicts:
    {"id", "name", "rounds", "stacks", "good", plus "dot" (damage per stack), "shield" (absorb left) or
     "power" (turret / bomb strength) where it applies}
What a status *does* is in data/statuses.json. Effects count down at the start of the affected fighter's turn.

Combos: abilities can prime a target (Static, Fuel-Soaked, Chill, Bleed, Prone, Marked...) and others cash
the primer in for bonus damage ("vs" in data/abilities.json).
"""
import math
import random
from dataclasses import dataclass, field
from functools import lru_cache

from .character import BASE_PCT, Character
from .data import ABILITIES, CONTRACTS, ENEMIES, ITEMS, STATUSES, WEAPON_VS

MAX_ROUNDS = 30
BASE_HIT = 90  # % chance to hit before ACC and EVA
MIN_HIT, MAX_HIT = 20, 100
MAX_RES = 75  # RES never blocks more than this % of debuffs
HURT_AT = 0.3  # below this share of max HP a fighter is "badly hurt"
MAX_ENEMIES = 4
ENEMY_STRAY = 0.35  # chance an enemy hits a random target instead of focusing the weakest
BEYOND_TOP = 0.03  # open-pool fights (merc contracts, guild runs) past the strongest enemy's level: this much more per level
SCALE_PER_LEVEL = 0.065  # enemies get 6.5% tougher for each level the party is above them
SQUAD_BONUS = 0.15  # and 15% tougher for each crew member after the first
FOOT_SQUAD = -0.7  # open fights on foot: each pilot brings their own share of hostiles, about 10% softer per extra
# pilot instead (both sides focus fire, so bigger fights run harder on the players than the numbers say)
DETONATE_AT = 1.5  # the AI fires a combo finisher once it would deal at least this multiple
PCT = set(BASE_PCT)
SCALED = ("hp", "str", "mag", "def")  # enemy stats that grow with difficulty
# Ship fights: HP is shields, then armor, then hull (Fighter.layers). Lasers burn capacitor every turn; when it runs
# dry they fire at LASER_DRY strength. Missiles can't be dodged. Only hull damage stays after the fight.
ENEMY_CAP, ENEMY_CAP_REGEN = 100, 12  # enemy ships run a capacitor too, so neuts and nos bite
LAYERS = ("s", "a", "h")
LAYER_WORD = {"s": "shields", "a": "armor", "h": "hull"}
LAYER_EMOJI = {"s": "🔵", "a": "🟠", "h": "🔴"}
LASER_CAP = 10  # capacitor an all-laser fit uses each turn
LASER_DRY = 0.3
REPAIR_WHEN = 0.7  # active repairs run when their layer is below this share (balanced style)
STYLE_REPAIR = {"aggressive": 0.45, "balanced": 0.7, "defensive": 0.85, "support": 0.7}
STYLE_RR = {"aggressive": 0.5, "balanced": 0.65, "defensive": 0.7, "support": 0.85}  # remote reps: squadmate below this
DRONE_LOSS, DRONE_LOSS_MAX = 0.2, 0.6  # each area hit shoots down this share of a ship's drones (at most this much)
ENEMY_SHIP_REGEN = 0.03
ENEMY_LOOKS = {  # enemy ships by family: (shield, armor, hull shares), weapon mix
    "sleeper": ((0.35, 0.35, 0.3), {"laser": 1 / 3, "gun": 1 / 3, "missile": 1 / 3}),
    "drone": ((0.55, 0.2, 0.25), {"laser": 1.0}),
    "scav": ((0.2, 0.3, 0.5), {"gun": 1.0}),
    "reaver": ((0.2, 0.5, 0.3), {"gun": 0.6, "missile": 0.4}),
}
SHIELD_REAVERS = {"reaver_scout", "reaver_frigate", "reaver_destroyer", "reaver_logi", "reaver_bc"}  # light hulls: shield-tanked
SHIELD_REAVER_LOOK = ((0.5, 0.25, 0.25), {"gun": 0.5, "missile": 0.5})


def enemy_look(e: dict) -> tuple[tuple, dict]:
    if e.get("layers") or e.get("weapons"):
        return tuple(e.get("layers", (0.34, 0.33, 0.33))), dict(e.get("weapons", {}))
    eid = e["id"]
    if eid in SHIELD_REAVERS:
        return SHIELD_REAVER_LOOK
    for key, look in ENEMY_LOOKS.items():
        if key in eid:
            return look
    return (0.34, 0.33, 0.33), {}


def fx_snapshot(f: "Fighter") -> list[dict]:
    """A fighter's effects for the replay; ships add their shields, armor, hull and capacitor (id "_layers")."""
    out = [dict(e) for e in f.effects]
    if f.layers:
        out.append({"id": "_layers", **{L: f.layers[L] for L in LAYERS},
                    **{L + "_max": f.layer_max[L] for L in LAYERS},
                    "cap": round(f.cap), "cap_max": round(f.cap_max)})
    return out


def mix_vs(mix: dict) -> dict:
    return {L: sum(m * WEAPON_VS[f][L] for f, m in mix.items()) for L in LAYERS} if mix else {}

# How each body type does a basic Attack, for the battle log ("Scrap Drone rams Kai for 60").
ATTACK_VERBS = {
    "vanguard": "slashes", "medic": "zaps", "hacker": "shocks", "gunner": "shoots",
    "drone": "rams", "bug": "bites", "pirate": "blasts", "alien": "rakes", "orb": "zaps",
    "mech": "stomps on", "wraith": "lashes",
    "ship_pirate": "fires on", "ship_drone": "strafes", "ship_scav": "fires on", "ship_sleeper": "lances",
    "runner": "fires on", "hauler": "fires on", "barge": "fires on", "explorer": "fires on", "frigate": "fires on",
    "concord": "fires on", "compact": "fires on", "covenant": "fires on",
}


@dataclass
class Fighter:
    name: str
    side: str  # "players" or "enemies"
    stats: dict
    abilities: list[str]
    passives: dict = field(default_factory=dict)
    cooldowns: dict = field(default_factory=dict)
    effects: list = field(default_factory=list)
    user_id: int | None = None
    enemy_id: str | None = None
    sprite: dict = field(default_factory=dict)
    attack_stat: str = "str"  # which stat the basic Attack uses
    scale: float = 1.0  # enemy difficulty multiplier (also scales its rewards)
    priority: list = field(default_factory=list)  # the player's ability order; [] = the smart auto choice
    layers: dict | None = None  # ships: max shields (s), armor (a) and hull (h); hp is then their sum
    cap_max: float = 0  # ships: capacitor (0: doesn't use one)
    cap_regen: float = 0
    s_regen: float = 0  # shields recharged each turn, as a share of max
    mix: dict = field(default_factory=dict)  # ships: share of damage from lasers, guns, missiles
    vs: dict = field(default_factory=dict)  # ships: damage multiplier against shields, armor, hull
    style: str = "balanced"  # ships: aggressive, balanced, defensive or support (how the autopilot fights)

    def __post_init__(self):
        self.dry = False  # lasers out of capacitor this turn
        self.fled = False  # warped out of the fight (ships): out of it, but not dead
        self.tempo = 0.0  # ⚡ speed built up toward an extra turn (see TEMPO in battle_steps)
        self.drones_lost = 0.0  # share of the drones shot down
        self.cap = self.cap_max
        if self.layers:
            self.layer_max = {L: int(self.layers.get(L, 0)) for L in LAYERS}
            self.layers = dict(self.layer_max)
            self.cap = self.cap_max
            self.max_hp = sum(self.layer_max.values())
        else:
            self.max_hp = self.stats["hp"]
        self._hp = self.max_hp

    @property
    def hp(self) -> int:
        return sum(self.layers.values()) if self.layers else self._hp

    @hp.setter
    def hp(self, value) -> None:
        """Setting HP on a ship takes damage from the top (shields first) or repairs (armor, then shields)."""
        if not self.layers:
            self._hp = value
            return
        diff = int(round(value)) - self.hp
        if diff < 0:
            self.take(-diff)
        elif diff > 0:
            self.mend(diff)

    def take(self, raw: float, vs: dict | None = None) -> tuple[int, list[str]]:
        """Ships: damage goes through shields, then armor, then hull, each hit harder or softer by the weapons (vs).
        Returns (damage dealt, layers it broke through)."""
        dealt, broke = 0, []
        for L in LAYERS:
            if raw <= 1e-9:
                break
            cur = self.layers[L]
            if cur <= 0:
                continue
            m = max(0.05, (vs or {}).get(L, 1.0))
            if raw * m < cur:
                n = max(1, round(raw * m))
                self.layers[L] = cur - n
                dealt += n
                raw = 0
            else:
                self.layers[L] = 0
                dealt += cur
                raw -= cur / m
                if L != "h" and cur >= 0.2 * self.layer_max[L]:
                    broke.append(L)
        return dealt, broke

    def mend(self, amount: int, layer: str | None = None) -> int:
        """Ships: repairs one layer, or armor then shields (hull can't be fixed mid-fight). Returns how much."""
        done = 0
        for L in ([layer] if layer else ["a", "s"]):
            room = self.layer_max[L] - self.layers[L]
            n = max(0, min(room, amount - done))
            self.layers[L] += n
            done += n
        return done

    def set_integrity(self, frac: float) -> None:
        """Ships: start a fight with earlier hull damage (armor and hull at frac, shields full)."""
        if self.layers:
            for L in ("a", "h"):
                self.layers[L] = max(1 if L == "h" else 0, round(self.layer_max[L] * frac))
        else:
            self._hp = max(1, round(self.max_hp * frac))

    def integrity(self) -> float:
        """Ships: how much armor and hull is left after a fight (shields come back on their own)."""
        if not self.layers:
            return self.hp / max(1, self.max_hp)
        top = self.layer_max["a"] + self.layer_max["h"]
        return (self.layers["a"] + self.layers["h"]) / max(1, top) if self.layers["h"] > 0 else 0.0

    @property
    def alive(self) -> bool:
        if self.fled:
            return False
        return (self.layers["h"] > 0) if self.layers else self._hp > 0

    def stat(self, name: str) -> float:
        """A stat with buffs and debuffs applied. % stats add points, the others scale by a fraction."""
        base = self.stats.get(name, BASE_PCT.get(name, 0))
        add = 0.0
        for e in self.effects:
            st = STATUSES.get(e["id"], {})
            add += st.get("mods", {}).get(name, 0)
            add += st.get("per_stack", {}).get(name, 0) * e.get("stacks", 1)
        if name in PCT:
            return base + add
        return max(0.0, base * (1 + add))

    def effect(self, status_id: str) -> dict | None:
        return next((e for e in self.effects if e["id"] == status_id), None)

    def has(self, status_id: str) -> bool:
        return self.effect(status_id) is not None

    def stacks(self, status_id: str) -> int:
        e = self.effect(status_id)
        return e.get("stacks", 1) if e else 0

    def remove(self, status_id: str) -> None:
        self.effects = [e for e in self.effects if e["id"] != status_id]

    def flag(self, key: str):
        """The value of a status property (e.g. 'taunt', 'skip', 'confuse') from any effect on them."""
        for e in self.effects:
            v = STATUSES.get(e["id"], {}).get(key)
            if v:
                return v
        return None

    @property
    def taunting(self) -> bool:
        return bool(self.flag("taunt"))

    @property
    def debuffs(self) -> list[dict]:
        return [e for e in self.effects if not e.get("good")]

    @classmethod
    def from_character(cls, c: Character, in_ship: bool = False) -> "Fighter":
        if in_ship:
            return cls.from_ship(c)
        passives = c.passives()
        return cls(c.name, "players", c.stats(), c.abilities(), passives, user_id=c.user_id,
                   sprite=dict(c.class_info.get("sprite", {})), attack_stat=c.class_info.get("attack_stat", "str"),
                   priority=c.ability_order() if c.priority else [])

    @classmethod
    def from_ship(cls, c: Character) -> "Fighter":
        """In space the fighter is your ship: hull, fitted modules and License board. Not your level or class."""
        from .data import HULLS
        from .universe import active_ship, ship_fight
        ship = active_ship(c)
        stats, abilities, passives = ship_fight(c)
        if not ship:  # no ship (shouldn't happen in space): an escape pod
            stats, abilities, passives = {"hp": 300, "str": 0, "mag": 0, "def": 5, "hull": 300}, [], {"unarmed": 1}
        stats = dict(stats)
        mix, vs = stats.pop("_mix", {}), stats.pop("_vs", {})
        from .universe import SHIELD_REGEN
        h = HULLS[ship["hull"]] if ship else {}
        name = f"{c.name}'s {ship['name']}" if ship else f"{c.name}'s pod"
        return cls(name, "players", stats, abilities, passives, user_id=c.user_id,
                   layers={"s": stats.get("shield", 0), "a": stats.get("armor", 0), "h": stats.get("hull", stats["hp"])},
                   cap_max=stats.get("cap", 0), cap_regen=stats.get("cap_regen", 0), s_regen=SHIELD_REGEN, mix=mix, vs=vs,
                   style=(ship or {}).get("style", "balanced"),
                   sprite={"shape": h.get("faction") or h.get("shape", "runner"),
                           "color": list(h.get("color", [180, 180, 200])), "ship": True, "size": h.get("size", 1),
                           "label": c.name, "sub": ship["name"] if ship else "pod"})  # picture: pilot over ship

    @classmethod
    def from_enemy(cls, e: dict, label: str | None = None, scale: float = 1.0) -> "Fighter":
        stats = {k: (round(v * scale) if k in SCALED else v) for k, v in e["stats"].items()}
        stats.setdefault("spd", 5)
        sprite = dict(e.get("sprite", {}), ship=True) if e.get("ship") else dict(e.get("sprite", {}))
        ship = {}
        if e.get("ship"):  # enemy ships get shields, armor and hull, and weapons of their family
            shares, mix = enemy_look(e)
            hp = stats["hp"]
            layers = {L: round(hp * sh) for L, sh in zip(LAYERS, shares)}
            layers["h"] = max(1, hp - layers["s"] - layers["a"])
            ship = {"layers": layers, "mix": mix, "vs": mix_vs(mix), "s_regen": ENEMY_SHIP_REGEN,
                    "cap_max": round(ENEMY_CAP * max(1.0, scale)), "cap_regen": ENEMY_CAP_REGEN}
        return cls(label or e["name"], "enemies", stats, list(e["abilities"]), dict(e.get("passives", {})),
                   enemy_id=e["id"],
                   sprite=sprite, scale=scale, attack_stat=e.get("attack_stat", "str"), **ship)

    @property
    def attack_verb(self) -> str:
        return ATTACK_VERBS.get(self.sprite.get("shape"), "attacks")


@dataclass
class Turn:
    """One fighter's turn: who acted, what the log says, and everyone's HP and effects right after."""
    round: int
    actor: int  # index into BattleResult.fighters
    lines: list[str]
    hp: list[int]
    effects: list[list[dict]]


@dataclass
class BattleResult:
    winner: str | None  # "players", "enemies", or None for a draw
    log: list[str]
    rounds: int
    fighters: list[Fighter]
    hp_after_round: list[list[int]] = field(default_factory=list)  # HP of each fighter, per round
    effects_after_round: list[list[list[dict]]] = field(default_factory=list)  # effects on each fighter, per round
    turns: list[Turn] = field(default_factory=list)  # turn-by-turn replay


def threat_budget(levels: list[int]) -> int:
    """How much enemy "threat" a squad faces. Each enemy costs its level in threat.

    Every crew member adds 80% of their level + 1, so a level 1 solo runner meets about 2 levels' worth
    of hostiles and a squad of four level 5s meets about 20.
    """
    return sum(max(1, round(lv * 0.8)) + 1 for lv in levels)


def pick_enemies(party_level: float, party_size: int, rng: random.Random,
                 levels: list[int] | None = None, pool_ids: list[str] | None = None,
                 budget_scale: float = 1.0, squad_bonus: float = 1.0, toughness: float = 1.0,
                 even: bool = False) -> list[Fighter]:
    """Pick an enemy group worth about threat_budget() for this squad.

    Enemies come from the strongest few the party is ready for (level up to party level + 1).
    Budget left over once the group is full (4 enemies) makes them tougher, and enemies below
    the party's level are scaled up so early hostiles still put up a fight later on.
    """
    levels = levels or [round(party_level)] * party_size
    budget = max(1, round(threat_budget(levels) * budget_scale))
    foot = [e for e in ENEMIES if not e.get("ship") and not e.get("xeno")]  # enemy ships only turn up in space,
    # and Xeno only in invasions: both only when asked for
    source = [e for e in ENEMIES if e["id"] in pool_ids] if pool_ids is not None else foot
    source = source or foot
    pool = sorted((e for e in source if e["level"] <= party_level + 1), key=lambda e: e["level"])
    pool = pool[-4:] or sorted(source, key=lambda e: e["level"])[:1]
    picks: list[dict] = []
    if even:  # each pilot brings their own share (a duo meets about twice a solo's group, never three times)
        shares = [max(1, round((max(1, round(lv * 0.8)) + 1) * budget_scale)) for lv in levels]
        budget = 0
        for share in shares:
            while len(picks) < MAX_ENEMIES:
                fits = [e for e in pool if e["level"] <= share]
                if not fits:
                    break
                e = rng.choice(fits)
                picks.append(e)
                share -= e["level"]
            budget += max(0, share)  # what's left of each share makes the group tougher
    while not even and len(picks) < MAX_ENEMIES:
        fits = [e for e in pool if e["level"] <= budget]
        if not fits:
            break
        e = rng.choice(fits)
        picks.append(e)
        budget -= e["level"]
    if not picks:
        picks.append(pool[0])
    extra = max(0, budget) / len(picks)  # leftover threat, shared out as extra toughness
    # Past the toughest enemy there is (merc work on foot tops out at level 20), a full skill board keeps
    # outgrowing them: open-pool fights scale harder for every level beyond it.
    top = max(e["level"] for e in source)
    past_top = BEYOND_TOP * max(0.0, party_level - top) if pool_ids is None else 0.0
    # Number duplicates: "Void Mite A", "Void Mite B"
    totals: dict[str, int] = {}
    for e in picks:
        totals[e["name"]] = totals.get(e["name"], 0) + 1
    seen: dict[str, int] = {}
    fighters = []
    for e in picks:
        label = e["name"]
        if totals[label] > 1:
            label = f"{label} {chr(ord('A') + seen.get(e['name'], 0))}"
            seen[e["name"]] = seen.get(e["name"], 0) + 1
        gap = max(0.0, party_level - e["level"]) + extra / max(1, e["level"])
        scale = ((1 + SCALE_PER_LEVEL * gap + past_top) * (1 + SQUAD_BONUS * (party_size - 1) * squad_bonus)
                 * toughness)  # a site can field tougher hostiles than its level (level 1 security missions)
        fighters.append(Fighter.from_enemy(e, label, scale=round(scale, 2)))
    return fighters


# ---------------------------------------------------------------- statuses
def status_label(e: dict) -> str:
    """'Blind x12', 'Stun'."""
    return f"{e['name']} x{e['stacks']}" if STATUSES[e["id"]]["max"] > 1 else e["name"]


def add_status(src: Fighter | None, target: Fighter, sid: str, stacks: int = 1, chance: float = 100,
               rounds: int | None = None, amount: float | None = None, stat: str = "mag",
               rng: random.Random | None = None) -> str | None:
    """Put a status on target. Returns a short note for the log ('Blind x8', 'resisted Stun'),
    or None when the chance roll failed (nothing worth saying).

    src is who applied it (None for supplies and start-of-fight effects): their passives can add stacks,
    extend durations and power up shields, turrets and bombs.
    """
    st = STATUSES[sid]
    rng = rng or random
    if chance < 100 and rng.random() * 100 >= chance:
        return None
    hostile = not st["good"] and src is not None and src.side != target.side
    if hostile:
        if st.get("cc") and target.has("steady"):
            return f"Steady vs {st['name']}"
        res = min(MAX_RES, max(0.0, target.stat("res")))
        if st.get("cc"):
            res += 100 * target.passives.get("cc_resist", 0)
        if rng.random() * 100 < res:
            return f"resisted {st['name']}"
    rounds = rounds or st["rounds"]
    if src is not None:
        if not st["good"] and st["max"] > 1:
            stacks = math.ceil(stacks * (1 + src.passives.get("stack_bonus", 0)))
        if not st.get("cc"):  # crowd control never gets longer
            rounds += int(src.passives.get("buff_extend" if st["good"] else "debuff_extend", 0))
    e = target.effect(sid)
    if e:
        e["stacks"] = min(st["max"], e["stacks"] + stacks)
        e["rounds"] = max(e["rounds"], rounds)
    else:
        e = {"id": sid, "name": st["name"], "rounds": rounds, "stacks": min(st["max"], stacks), "good": st["good"]}
        target.effects.append(e)
    if src is not None and st.get("dot"):
        e["dot"] = max(e.get("dot", 0), max(1, round(src.stat(stat) * st["dot"])))
    if amount:  # gadgets (shields, turrets, bombs) scale with the better of ATK and TECH
        best = max(src.stat("str"), src.stat("mag")) if src else 100
        power = round(best * amount * (1 + (src.passives.get("gadget_power", 0) if src else 0)))
        if st.get("absorb"):
            e["shield"] = max(e.get("shield", 0), power)
        else:
            e["power"] = max(e.get("power", 0), power)
    note = status_label(e)
    if st.get("convert") and e["stacks"] >= st["max"]:  # e.g. 5 Chill freezes solid
        target.remove(sid)
        if target.has("steady"):
            return f"{note} (Steady)"
        add_status(None, target, st["convert"])
        note = f"{STATUSES[st['convert']]['name'].upper()}!"
    return note


def _cleanse(target: Fighter, n: int) -> list[str]:
    """Remove up to n debuffs, crowd control first, then the biggest stacks."""
    bad = sorted(target.debuffs, key=lambda e: (not STATUSES[e["id"]].get("cc"), -e.get("stacks", 1)))[:n]
    for e in bad:
        target.remove(e["id"])
    return [e["name"] for e in bad]


# ---------------------------------------------------------------- damage
def _hit_chance(actor: Fighter, target: Fighter) -> float:
    if target.flag("skip"):  # stunned or frozen: can't dodge
        return 100
    chance = min(MAX_HIT, max(MIN_HIT, BASE_HIT + actor.stat("acc") - target.stat("eva")))
    missiles = actor.mix.get("missile", 0)  # missiles can't be dodged
    return chance + missiles * (100 - chance)


def _vs_now(actor: Fighter) -> dict | None:
    """The attacker's damage against shields, armor and hull right now (lasers weaken when the capacitor is dry)."""
    if not actor.vs:
        return None
    if not actor.dry:
        return actor.vs
    k = 1 - (1 - LASER_DRY) * actor.mix.get("laser", 0)
    return {L: v * k for L, v in actor.vs.items()}


def _vs_mult(ab: dict, target: Fighter) -> float:
    """How much a combo finisher's damage is multiplied against this target (1.0 = no primer)."""
    mult = 1.0
    for sid, spec in ab.get("vs", {}).items():
        if sid == "debuffs":
            n = sum(e.get("stacks", 1) for e in target.debuffs)
        else:
            n = target.stacks(sid)
        if n:
            mult *= spec.get("mult", 1) + spec.get("per_stack", 0) * n
    return mult


def _apply(target: Fighter, dmg: int, vs: dict | None = None) -> tuple[int, int, list[str]]:
    """Take dmg: a shield effect (bubble) soaks first, then ships take it layer by layer.
    Returns (soaked by the bubble, damage dealt after it, ship layers broken)."""
    shield = target.effect("shield")
    soaked = 0
    if shield:
        soaked = min(shield.get("shield", 0), dmg)
        shield["shield"] = shield.get("shield", 0) - soaked
        if shield["shield"] <= 0:
            target.remove("shield")
    rest = dmg - soaked
    if target.layers:
        dealt, broke = target.take(rest, vs)
        return soaked, dealt, broke
    target.hp = max(0, target.hp - rest)
    return soaked, rest, []


def _deal(target: Fighter, dmg: int, vs: dict | None = None) -> int:
    """Take dmg, shields first. Returns how much the shield bubble soaked up."""
    return _apply(target, dmg, vs)[0]


def _broke_note(target: Fighter, broke: list[str]) -> str:
    return "".join(f" · {LAYER_EMOJI[L]} {target.name}'s {LAYER_WORD[L]} {'are' if L == 's' else 'is'} down"
                   for L in broke)


def _down(f: Fighter) -> str:
    return "" if f.alive else f", ☠️ {f.name} goes down!"


def _hurt_line(target: Fighter, hp_before: int) -> str | None:
    """A warning the first time a hit drops someone below HURT_AT of their max HP."""
    limit = target.max_hp * HURT_AT
    if target.alive and target.hp < limit <= hp_before:
        return f"⚠️ {target.name} is badly hurt ({target.hp}/{target.max_hp} HP)"
    return None


def _explode(bearer: Fighter, side: list[Fighter], rng: random.Random) -> list[str]:
    """A Sticky Charge goes off: it hits the bearer and everyone on their side."""
    e = bearer.effect("charged")
    bearer.remove("charged")
    power = e.get("power", 100) if e else 100
    lines = [f"💣 The Sticky Charge on {bearer.name} explodes!"]
    for f in [x for x in side if x.alive]:
        dmg = max(1, round(power * rng.uniform(0.9, 1.1) - f.stat("def") * 0.25))
        _deal(f, dmg)
        lines.append(f"   💥 {f.name} takes {dmg}{_down(f)}")
    return lines


FOOT_DEF = 1.0  # on foot, a hit lands at punch² / (punch + FOOT_DEF × DEF): armor always matters, never walls


def mitigate(punch: float, defense: float, ship: bool = False) -> float:
    """A hit's damage after the target's DEF. Ships subtract half their DEF (10% always gets through); on foot
    the ratio form keeps a well-armored target from shrugging off every hit at high level."""
    if ship:
        return max(punch * 0.1, punch - defense * 0.5)
    if punch <= 0:
        return 0.0
    return punch * punch / (punch + FOOT_DEF * max(0.0, defense))


def _strike(actor: Fighter, target: Fighter, ab_id: str, rng: random.Random, target_side: list[Fighter],
            area: bool = False, counter: bool = False) -> list[str]:
    """One damaging hit (with its statuses) from actor on target. Returns log lines."""
    ab = ABILITIES[ab_id]
    basic = ab_id == "attack"
    move = "attack" if basic else ab["name"]
    if rng.random() * 100 >= _hit_chance(actor, target):
        return [f"💨 {target.name} dodges {actor.name}'s {move}"]

    stat = actor.attack_stat if basic else ab["stat"]
    power = ab["power"] * (0.7 if counter else 1)
    if not basic:
        power *= 1 + actor.passives.get("spell_power", 0)
    pierce = min(1.0, ab.get("pierce", 0) + actor.passives.get("pierce", 0))
    punch = actor.stat(stat) * power
    raw = mitigate(punch, target.stat("def") * (1 - pierce), ship=bool(target.layers or actor.layers)) * rng.uniform(0.9, 1.1)

    notes: list[str] = []
    after: list[dict] = []  # statuses to apply once the hit lands
    mult = 1.0
    distinct = len({e["id"] for e in target.debuffs})
    for sid, spec in ab.get("vs", {}).items():
        if sid == "debuffs":
            n = sum(e.get("stacks", 1) for e in target.debuffs)
            if n and spec.get("consume"):
                target.effects = [e for e in target.effects if e.get("good")]
        else:
            n = target.stacks(sid)
            if n and spec.get("consume"):
                target.remove(sid)
        if not n:
            continue
        mult *= spec.get("mult", 1) + spec.get("per_stack", 0) * n
        what = STATUSES[sid]["name"] if sid in STATUSES else "debuffs"
        notes.append(f"{spec.get('text', 'exploits ' + what)} ({what} x{n})" if spec.get("per_stack")
                     else spec.get("text", f"exploits {what}"))
        after += spec.get("apply", [])
        if spec.get("stun_at") and n >= spec["stun_at"]:
            after.append({"status": "stun"})
    mult *= 1 + actor.passives.get("exploit", 0) * distinct
    if actor.passives.get("last_stand") and actor.hp < actor.max_hp * 0.3:
        mult *= 1 + actor.passives["last_stand"]
    if actor.passives.get("execute") and target.hp < target.max_hp * 0.3:
        mult *= 1 + actor.passives["execute"]
    mult *= 1 + STATUSES["exposed"]["exposed"] * target.stacks("exposed")
    if target.has("webbed"):
        mult *= 1 + STATUSES["webbed"]["exposed"]
    sure_crit = False
    if actor.has("stealth"):
        mult *= 1.5 + actor.passives.get("ambush", 0)
        sure_crit = True
        actor.remove("stealth")
        notes.append("from the shadows")
    if target.has("marked"):
        sure_crit = True
        target.remove("marked")
    guard = target.passives.get("guard", 0) + sum(f.passives.get("aura_guard", 0) for f in target_side if f.alive)
    mult *= 1 - min(0.6, guard)
    crit = sure_crit or rng.random() * 100 < actor.stat("crit") + ab.get("crit_bonus", 0)
    if crit:
        mult *= max(100, actor.stat("critdmg")) / 100

    dmg = max(1, round(raw * mult))
    before = target.hp
    if target.passives.get("adaptive") and actor.mix:  # Sleepers harden against whatever hits them most
        top = max(actor.mix.values())
        if top > 0.6:
            dmg = max(1, round(dmg * (1 - target.passives["adaptive"] * (top - 0.6) / 0.4)))
    soaked, dealt, broke = _apply(target, dmg, _vs_now(actor))
    if target.layers:
        dmg = dealt
    if area:
        what = f"{ab['name']} hits {target.name}"
    elif basic:
        what = f"{actor.name} {actor.attack_verb} {target.name}"
    else:
        what = f"{actor.name} uses {ab['name']} on {target.name}"
    if counter:
        what = f"↩️ {actor.name} counters {target.name}"
    line = f"{'💥' if crit else '' if counter else '⚔️'} {what} for {dmg}{' (crit!)' if crit else ''}"
    if soaked:
        line += f" (🔰 {soaked} absorbed)"
    if notes:
        line += f" · {', '.join(notes)}"
    line += _broke_note(target, broke)
    if area and target.passives.get("drones") and target.drones_lost < DRONE_LOSS_MAX and target.alive:
        target.drones_lost = min(DRONE_LOSS_MAX, target.drones_lost + DRONE_LOSS)
        line += f" · 🛸 drones shot down ({1 - target.drones_lost:.0%} left)"

    primed = target.has("charged")  # a bomb already on them goes off from this hit (not one this hit plants)
    if target.alive:
        for spec in [a for a in ab.get("apply", []) if a.get("to", "target") == "target"] + after:
            note = add_status(actor, target, spec["status"], spec.get("stacks", 1), spec.get("chance", 100),
                              spec.get("rounds"), spec.get("amount"), stat, rng)
            if note:
                line += f" · {note}"
    line += _down(target)
    lines = [line.strip()]
    hurt = _hurt_line(target, before)
    if hurt:
        lines.append(hurt)

    # what happens because of the hit
    if not counter and actor.alive:
        bounce = (target.flag("reflect") or 0) + target.passives.get("thorns", 0)
        if bounce:
            back = max(1, round(dmg * bounce))
            _deal(actor, back)
            lines.append(f"🪞 {target.name} reflects {back} back at {actor.name}{_down(actor)}")
    if actor.alive and actor.passives.get("lifesteal"):
        heal = min(actor.max_hp - actor.hp, round(dmg * actor.passives["lifesteal"]))
        actor.hp += heal
    if actor.alive and actor.passives.get("focus_on_hit"):
        add_status(actor, actor, "focus", int(actor.passives["focus_on_hit"]))
    if primed and target.has("charged"):
        lines += _explode(target, target_side, rng)
    if (not counter and not area and target.alive and actor.alive and target.side != actor.side
            and not target.flag("skip")):
        chance = target.passives.get("counter", 0) + (target.flag("counter") or 0)
        if chance and rng.random() < chance:
            lines += _strike(target, actor, "attack", rng, [actor], counter=True)
    return lines


def _heal(actor: Fighter, t: Fighter, ab: dict, rng: random.Random) -> str:
    if ab.get("repair"):  # ships: remote shield booster or remote armor repairer
        L = ab["repair"]
        if not t.layers or actor.cap < ab.get("cap", 0):
            return f"⚡ {actor.name} can't run the {ab['name']}: capacitor too low"
        actor.cap -= ab.get("cap", 0)
        amt = t.mend(round(t.layer_max[L] * ab["power"] * (1 + actor.passives.get("rr", 0))), L)
        return f"{LAYER_EMOJI[L]} {actor.name} uses {ab['name']} on {t.name}: +{amt} {LAYER_WORD[L]}"
    power = ab["power"] * (1 + actor.passives.get("spell_power", 0)) * (1 + actor.passives.get("heal_power", 0))
    amt = min(t.max_hp - t.hp, max(1, round(actor.stat(ab["stat"]) * power * rng.uniform(0.9, 1.1))))
    t.hp += amt
    line = f"💚 {actor.name} uses {ab['name']} on {t.name} (+{amt} HP)"
    cleansed = _cleanse(t, int(ab.get("cleanse", 0) + actor.passives.get("cleanse_on_heal", 0)))
    if cleansed:
        line += f" · cleansed {', '.join(cleansed)}"
    for spec in ab.get("apply", []):
        note = add_status(actor, t, spec["status"], spec.get("stacks", 1), spec.get("chance", 100), spec.get("rounds"),
                          spec.get("amount"), ab.get("stat", "mag"), rng)
        if note:
            line += f" · {note}"
    return line


# ---------------------------------------------------------------- the AI
def _main_status(ab: dict, to: str = "target") -> str | None:
    """The first status an ability puts on its target, which the AI uses to avoid re-applying it."""
    for spec in ab.get("apply", []):
        if spec.get("to", "target") == to:
            return spec["status"]
    return None


def _wants(f: Fighter, sid: str | None) -> bool:
    """Would putting sid on f do something? (Not there yet, or still far from max stacks.)"""
    if not sid:
        return True
    st = STATUSES[sid]
    if st["max"] > 1:
        return f.stacks(sid) <= st["max"] // 2
    return not f.has(sid)


def _focus(actor: Fighter, pickable: list[Fighter], rng: random.Random) -> Fighter:
    """Who a plain damaging hit goes at. Marked foes first. Players focus fire: the foe with the least HP left
    (finish it off, then move on), Juno too. Enemies do the same most of the time, but sometimes swing at someone else,
    so they don't always gang up on the weakest player."""
    if actor.side == "players" and actor.layers:
        return _ship_focus(actor, pickable)
    pool = [f for f in pickable if f.has("marked")] or pickable
    if actor.side == "enemies" and rng.random() < ENEMY_STRAY:
        return rng.choice(pool)
    return min(pool, key=lambda f: (f.hp, f.hp / max(1, f.max_hp)))


def _targets(foes: list[Fighter]) -> list[Fighter]:
    """Who single-target moves can pick: taunters if any, never stealthed fighters (unless that's everyone)."""
    seen = [f for f in foes if not f.has("stealth")] or foes
    return [f for f in seen if f.taunting] or seen


def _rr_target(actor: Fighter, ab: dict, allies: list[Fighter]) -> Fighter | None:
    """A squadmate whose layer the remote repairer mends (never yourself), if anyone needs it and there's capacitor."""
    L = ab["repair"]
    if actor.cap < ab.get("cap", 0):
        return None
    line = STYLE_RR.get(actor.style, 0.65)
    hurt = [f for f in allies if f is not actor and f.alive and f.layers and f.layer_max[L]
            and f.layers[L] < f.layer_max[L] * line]
    return min(hurt, key=lambda f: f.layers[f"{L}"] / f.layer_max[L]) if hurt else None


def _ship_focus(actor: Fighter, pool: list[Fighter]) -> Fighter:
    """A ship's autopilot: painted targets first, then (unless aggressive) enemy logistics, then whoever your
    weapons hurt most on the layer they're down to, finishing off the weakest."""
    def score(f):
        layer = next((L for L in LAYERS if f.layers and f.layers[L] > 0), "h") if f.layers else "h"
        logi = actor.style != "aggressive" and any(ABILITIES[a]["kind"] == "heal" for a in f.abilities)
        return (f.has("marked"), logi, round((actor.vs or {}).get(layer, 1.0), 2), -f.hp)
    return max(pool, key=score)


def _useful(a: str, actor: Fighter, allies: list[Fighter], foes: list[Fighter], pickable: list[Fighter],
            rng: random.Random) -> tuple[bool, Fighter | None]:
    """Would using ability a right now do something, and on whom? Used for the player's own priority order, so
    a heal waits for someone to be hurt and a buff isn't recast while it's still on."""
    ab = ABILITIES[a]
    kind, target = ab["kind"], ab["target"]
    if kind == "heal" and ab.get("repair"):
        t = _rr_target(actor, ab, allies)
        return bool(t), t
    if kind == "heal":
        hurt = [f for f in allies if f.hp < f.max_hp * 0.5]
        locked = [f for f in allies if any(STATUSES[e["id"]].get("cc") for e in f.debuffs)] if ab.get("cleanse") else []
        who = hurt or locked
        return bool(who), (min(who, key=lambda f: f.hp / f.max_hp) if who else None)
    if kind == "buff":
        if ab.get("repair"):
            return _repair_wanted(actor, ab), actor
        sid = _main_status(ab)
        if target == "self":
            if _taunt_only(ab) and len([f for f in allies if f.alive]) <= 1:
                return False, actor
            return not actor.has(sid), actor
        lacking = [f for f in allies if not f.has(sid)]
        return bool(lacking), (min(lacking, key=lambda f: f.hp / f.max_hp) if lacking else None)
    if kind == "debuff":
        sid = _main_status(ab)
        lacking = [f for f in (foes if target == "all" else pickable) if _wants(f, sid)]
        return bool(lacking), (max(lacking, key=lambda f: f.hp) if lacking else None)
    if target == "all":
        return True, None
    best = max(pickable, key=lambda f: (_vs_mult(ab, f), f.has("marked")))
    if _vs_mult(ab, best) <= 1 and not best.has("marked"):
        best = _focus(actor, pickable, rng)
    return True, best


def _taunt_only(ab: dict) -> bool:
    """A self buff whose only point is drawing enemy fire (Provoke): wasted when you fight alone."""
    ids = [s["status"] for s in ab.get("apply", []) if s.get("to", "self") == "self" or ab["target"] == "self"]
    return bool(ids) and all(STATUSES[s].get("taunt") for s in ids)


def _choose_action(actor: Fighter, allies: list[Fighter], foes: list[Fighter], rng: random.Random,
                   silenced: bool = False, disarmed: bool = False) -> tuple[str | None, Fighter | None]:
    """Pick an ability and (for single-target ones) a target. With the player's own priority order: the first
    ready ability in it that would do something. Otherwise the smart auto choice: heal, combo finisher, self buff,
    debuff, ally buff, area attack, strongest hit. Returns (None, None) when they can't do anything."""
    ready = [] if silenced else [a for a in actor.abilities if actor.cooldowns.get(a, 0) == 0]
    if disarmed:
        ready = [a for a in ready if ABILITIES[a].get("stat") != "str"]
    if actor.priority:
        pickable = _targets(foes)
        for a in actor.priority:
            if a in ready:
                ok, target = _useful(a, actor, allies, foes, pickable, rng)
                if ok:
                    return a, target
    by_kind = lambda kind: [a for a in ready if ABILITIES[a]["kind"] == kind]  # noqa: E731
    pickable = _targets(foes)

    for a in by_kind("heal"):  # ships: remote repairers on a squadmate who needs it
        if ABILITIES[a].get("repair"):
            t = _rr_target(actor, ABILITIES[a], allies)
            if t:
                return a, t
    heals = [a for a in by_kind("heal") if not ABILITIES[a].get("repair")]
    hurt = [f for f in allies if f.hp < f.max_hp * 0.5]
    locked = [f for f in allies if any(STATUSES[e["id"]].get("cc") for e in f.debuffs)]
    if heals and (hurt or (locked and any(ABILITIES[a].get("cleanse") for a in heals))):
        if not hurt:
            heals = [a for a in heals if ABILITIES[a].get("cleanse")]
        a = max(heals, key=lambda a: ABILITIES[a]["power"])
        return a, min(hurt or locked, key=lambda f: f.hp / f.max_hp)

    reps = [a for a in by_kind("buff") if _repair_wanted(actor, ABILITIES[a])]
    if reps:  # ships: run the repairer for whichever layer is lower
        a = min(reps, key=lambda a: actor.layers[ABILITIES[a]["repair"]] / actor.layer_max[ABILITIES[a]["repair"]])
        return a, actor

    if actor.layers and actor.side == "players":  # ships: the fight style decides what comes first
        pick = _ship_choice(actor, by_kind, foes, pickable, rng)
        if pick:
            return pick
    best = None
    for a in by_kind("damage"):
        ab = ABILITIES[a]
        if ab.get("vs") and ab["target"] == "single":
            for f in pickable:
                m = _vs_mult(ab, f)
                if m >= DETONATE_AT and (best is None or m > best[0]):
                    best = (m, a, f)
    if best:
        return best[1], best[2]

    pick = None if getattr(actor, "utility_streak", 0) >= UTILITY_RUN else _utility(actor, allies, foes, pickable, by_kind)
    if pick:
        actor.utility_streak = getattr(actor, "utility_streak", 0) + 1
        return pick
    actor.utility_streak = 0
    return _attack_choice(actor, foes, pickable, by_kind, ready, disarmed, rng)


UTILITY_RUN = 1  # the auto choice takes at most this many buff/debuff turns in a row before it attacks


def _utility(actor: Fighter, allies: list[Fighter], foes: list[Fighter], pickable: list[Fighter], by_kind):
    """A self buff, debuff or ally buff worth casting now, or None."""
    solo = len([f for f in allies if f.alive]) <= 1
    for a in by_kind("buff"):
        ab = ABILITIES[a]
        if ab["target"] == "self" and not ab.get("repair") and not actor.has(_main_status(ab)):
            if solo and _taunt_only(ab):  # nobody to protect: drawing fire does nothing
                continue
            return a, actor
    for a in by_kind("debuff"):
        ab = ABILITIES[a]
        sid = _main_status(ab)
        lacking = [f for f in (foes if ab["target"] == "all" else pickable) if _wants(f, sid)]
        if lacking and (ab["target"] == "single" or len(lacking) >= 2 or len(foes) == 1):
            return a, max(lacking, key=lambda f: f.hp)
    for a in by_kind("buff"):
        ab = ABILITIES[a]
        sid = _main_status(ab)
        if ab["target"] != "self":
            lacking = [f for f in allies if not f.has(sid)]
            if lacking:
                return a, min(lacking, key=lambda f: f.hp / f.max_hp)
    return None


def _attack_choice(actor: Fighter, foes: list[Fighter], pickable: list[Fighter], by_kind, ready: list[str],
                   disarmed: bool, rng: random.Random):
    """The strongest hit: an area attack into a group, else the best single-target move, else a basic attack."""
    dmg = by_kind("damage")
    aoe = [a for a in dmg if ABILITIES[a]["target"] == "all"]
    punch = lambda a: ABILITIES[a]["power"] * actor.stat(ABILITIES[a].get("stat", actor.attack_stat))  # noqa: E731
    if aoe and len(foes) >= 2:
        return max(aoe, key=punch), None
    target = _focus(actor, pickable, rng)
    single = [a for a in dmg if ABILITIES[a]["target"] == "single"]
    if single:
        best = max(single, key=lambda a: punch(a) * _vs_mult(ABILITIES[a], target))
        if disarmed or actor.passives.get("unarmed") or punch(best) >= actor.stat(actor.attack_stat):
            return best, target  # (an ATK move from a TECH class can be weaker than just shooting)
    if not disarmed and not actor.passives.get("unarmed"):
        return "attack", target
    if ready:  # disarmed, but some TECH move is ready (e.g. a debuff nobody "needs")
        a = ready[0]
        return a, (actor if ABILITIES[a]["target"] == "self" else target)
    return None, None


def _ship_choice(actor: Fighter, by_kind, foes: list[Fighter], pickable: list[Fighter],
                 rng: random.Random) -> tuple[str, Fighter | None] | None:
    """A player's ship, after repairs: what its fight style does first.
    aggressive: big hits before electronic warfare. defensive: shut down the hardest hitter first.
    support and balanced: electronic warfare on the main target (logistics first), then hits."""
    def debuff_pick(prefer_threat: bool):
        for a in by_kind("debuff"):
            ab = ABILITIES[a]
            if ab.get("neut") or ab.get("nos"):
                if ab.get("nos") and actor.cap > actor.cap_max * 0.6:
                    continue
                return a, (max(pickable, key=lambda f: f.stat("str")) if prefer_threat else _ship_focus(actor, pickable))
            sid = _main_status(ab)
            lacking = [f for f in pickable if _wants(f, sid)]
            if lacking:
                t = (max(lacking, key=lambda f: f.stat("str")) if prefer_threat
                     else _ship_focus(actor, lacking))
                return a, t
        return None

    def hit_pick():
        dmg = by_kind("damage")
        aoe = [a for a in dmg if ABILITIES[a]["target"] == "all"]
        if aoe and len(foes) >= 2:
            return max(aoe, key=lambda a: ABILITIES[a]["power"]), None
        single = [a for a in dmg if ABILITIES[a]["target"] == "single"]
        if len(foes) == 1:  # one enemy left: an area attack is just another hit on it
            single += aoe
        if single:
            t = _ship_focus(actor, pickable)
            return max(single, key=lambda a: ABILITIES[a]["power"]), t
        return None

    order = {"aggressive": (hit_pick, lambda: debuff_pick(False)),
             "defensive": (lambda: debuff_pick(True), hit_pick)}.get(actor.style, (lambda: debuff_pick(False), hit_pick))
    for step in order:
        got = step()
        if got:
            return got
    return None


# ---------------------------------------------------------------- turns
TEMPO_CAP = 1  # extra turns a fighter can get in one round
TEMPO_PER_SPD = 0.1  # of an extra turn per round, per point of SPD over the other side's average...
TEMPO_GRACE = 1  # ...past the first point (a 1-SPD edge only wins you the first move)


def tempo_gain(actor: Fighter, foes: list[Fighter]) -> float:
    """⚡ How much of an extra turn a fighter builds each round: TEMPO_PER_SPD for every point of SPD it has over the
    other side's average, after the first (TEMPO_GRACE). 11 SPD faster: an extra turn every round. 6 faster: every
    other round. 1 faster, as fast, or slower: none."""
    if not foes:
        return 0.0
    pace = sum(f.stat("spd") for f in foes) / len(foes)
    return max(0.0, (actor.stat("spd") - pace - TEMPO_GRACE) * TEMPO_PER_SPD)


def _bonus_turns(order, everyone, side_alive, log, rng, turns, rnd) -> None:
    """After everyone's had their turn, fighters whose ⚡ tempo bar is full act again (fastest first)."""
    for actor in order:
        if not actor.alive:
            continue
        other = "enemies" if actor.side == "players" else "players"
        actor.tempo = min(TEMPO_CAP + 0.99, actor.tempo + tempo_gain(actor, side_alive(other)))
        if actor.tempo < 1:
            continue
        actor.tempo -= 1
        foes = side_alive(other)
        if not foes:
            break
        flags = {k: actor.flag(k) for k in ("skip", "silence", "disarm", "confuse", "berserk", "cower")}
        if flags["skip"]:
            continue  # stunned or frozen: the extra turn is lost
        mark = len(log)
        log.append(f"⚡ **{actor.name}** is fast enough for an extra turn!")
        _act(actor, side_alive(actor.side), foes, log, rng, flags)
        turns.append(Turn(rnd, everyone.index(actor), log[mark:], [f.hp for f in everyone],
                          [fx_snapshot(f) for f in everyone]))


def _start_turn(actor: Fighter, allies: list[Fighter], log: list[str], rng: random.Random) -> dict:
    """Regen and damage over time, then count down effects. Returns the crowd-control flags for this turn."""
    if actor.layers and actor.alive:
        _ship_tick(actor, log)
    regen = actor.passives.get("regen")
    if regen and actor.alive and actor.hp < actor.max_hp:
        amt = min(actor.max_hp - actor.hp, max(1, round(actor.max_hp * regen)))
        actor.hp += amt
        log.append(f"🌿 {actor.name} regenerates {amt} HP")
    for e in list(actor.effects):
        st = STATUSES[e["id"]]
        if not actor.alive:
            break
        if st.get("dot") and e.get("dot"):
            dmg = e["dot"] * e.get("stacks", 1)
            actor.hp = max(0, actor.hp - dmg)
            log.append(f"{st['emoji']} {status_label(e)} deals {dmg} to {actor.name}{_down(actor)}")
        if st.get("regen") and actor.hp < actor.max_hp:
            amt = min(actor.max_hp - actor.hp, max(1, round(actor.max_hp * st["regen"])))
            actor.hp += amt
            log.append(f"🌿 Regen heals {actor.name} for {amt}")
    if not actor.alive:
        return {}
    flags = {k: actor.flag(k) for k in ("skip", "silence", "disarm", "confuse", "berserk", "cower")}
    flags["skip_name"] = next((e["name"] for e in actor.effects if STATUSES[e["id"]].get("skip")), None)

    for e in actor.effects:
        e["rounds"] -= 1
    gone = [e for e in actor.effects if e["rounds"] <= 0]
    actor.effects = [e for e in actor.effects if e["rounds"] > 0]
    for e in gone:
        if e["id"] in ("stun", "frozen", "lock_broken"):
            add_status(None, actor, "steady")
        if e["id"] == "charged":
            actor.effects.append(e)  # put it back so _explode can read its power
            log += _explode(actor, allies, rng)
    worn = [e["name"] for e in gone if e["id"] != "charged" and not STATUSES[e["id"]].get("skip")]
    if worn:
        log.append(f"⌛ {', '.join(worn)} wore off {actor.name}")
    return flags


def _ship_tick(actor: Fighter, log: list[str]) -> None:
    """A ship's turn starts: capacitor recharges, shields recharge a little, lasers draw their capacitor."""
    if actor.cap_max:
        actor.cap = min(actor.cap_max, actor.cap + actor.cap_regen)
    if actor.s_regen and actor.layers["s"] < actor.layer_max["s"]:
        actor.mend(max(1, round(actor.layer_max["s"] * actor.s_regen)), "s")
    lasers = actor.mix.get("laser", 0)
    if lasers and actor.cap_max:
        cost = LASER_CAP * lasers * (1 - actor.passives.get("laser_cap", 0))
        was = actor.dry
        actor.dry = actor.cap < cost
        if not actor.dry:
            actor.cap -= cost
        elif not was:
            log.append(f"⚡ {actor.name}'s capacitor is empty: lasers fire at {LASER_DRY:.0%}")


def _repair_wanted(actor: Fighter, ab: dict) -> bool:
    L = ab.get("repair")
    line = STYLE_REPAIR.get(actor.style, REPAIR_WHEN) if actor.side == "players" else REPAIR_WHEN
    return bool(L and actor.layers and actor.layer_max[L] and actor.layers[L] < actor.layer_max[L] * line
                and actor.cap >= ab.get("cap", 0))


def _act(actor: Fighter, allies: list[Fighter], foes: list[Fighter], log: list[str],
         rng: random.Random, flags: dict | None = None) -> None:
    """One fighter's action for this turn (after effects ticked). Appends what happened to log."""
    flags = flags or {}
    try:
        if flags.get("skip"):
            log.append(f"💫 {actor.name} is {'frozen solid' if flags.get('skip_name') == 'Frozen' else 'stunned'} "
                       "and loses the turn")
            return
        if flags.get("cower") and rng.random() < flags["cower"]:
            log.append(f"😨 {actor.name} cowers in fear")
            return
        if flags.get("berserk"):
            target = rng.choice(foes)
            log.append(f"😡 {actor.name} rages!")
            log += _strike(actor, target, "attack", rng, foes)
            return
        if flags.get("confuse") and rng.random() < flags["confuse"]:
            pool = [f for f in allies + foes if f is not actor]
            if pool:
                target = rng.choice(pool)
                log.append(f"😵 {actor.name} is confused and lashes out at {target.name}!")
                log += _strike(actor, target, "attack", rng, allies if target in allies else foes)
                return
        ab_id, target = _choose_action(actor, allies, foes, rng, bool(flags.get("silence")),
                                       bool(flags.get("disarm")))
        if ab_id is None:
            log.append(f"🛡️ {actor.name} has no guns and can only hold on" if actor.passives.get("unarmed")
                       else f"🚫 {actor.name} is silenced and disarmed, and can only watch")
            return
        _use(actor, ab_id, target, allies, foes, log, rng)
    finally:
        sentry = actor.effect("sentry")
        live = [f for f in foes if f.alive]
        if sentry and actor.alive and live and not flags.get("skip"):
            t = rng.choice(_targets(live))
            dmg = max(1, round(sentry.get("power", 50) * rng.uniform(0.9, 1.1) - t.stat("def") * 0.3))
            _deal(t, dmg)
            log.append(f"🔫 {actor.name}'s turret fires at {t.name} for {dmg}{_down(t)}")
        _ship_extras(actor, allies, foes, log, rng, flags)
        for k in list(actor.cooldowns):
            actor.cooldowns[k] = max(0, actor.cooldowns[k] - 1)


def _ship_extras(actor: Fighter, allies: list[Fighter], foes: list[Fighter], log: list[str],
                 rng: random.Random, flags: dict) -> None:
    """End of a pilot's turn in a ship fight: combat drones strike and remote repairers mend (License board)."""
    if not actor.alive or flags.get("skip"):
        return
    drones = actor.passives.get("drones", 0)
    live = [f for f in foes if f.alive]
    if drones and live:
        t = rng.choice(_targets(live))
        drones *= (1 + actor.passives.get("drone_power", 0)) * (1 - actor.drones_lost)
        dmg = max(1, round(actor.stat("mag") * drones * rng.uniform(0.9, 1.1) - t.stat("def") * 0.2))  # drones need no guns
        _deal(t, dmg)
        log.append(f"🛸 {actor.name}'s drones hit {t.name} for {dmg}{_down(t)}")
    rr = actor.passives.get("remote_repair", 0)
    hurt = [f for f in allies if f.alive and f.hp < f.max_hp]
    if rr and hurt:
        t = min(hurt, key=lambda f: f.hp / f.max_hp)
        amt = min(t.max_hp - t.hp, max(1, round(t.max_hp * rr)))
        t.hp += amt
        log.append(f"🔧 {actor.name} remote-repairs {'their own hull' if t is actor else t.name} for {amt}")


def _use(actor: Fighter, ab_id: str, target: Fighter | None, allies: list[Fighter], foes: list[Fighter],
         log: list[str], rng: random.Random) -> None:
    ab = ABILITIES[ab_id]
    if ab["cooldown"]:
        actor.cooldowns[ab_id] = ab["cooldown"] + 1  # +1: it ticks down at the end of this turn
    kind = ab["kind"]
    stat = ab.get("stat") or actor.attack_stat

    def apply_list(who: list[Fighter], to: str) -> list[str]:
        notes = []
        for spec in ab.get("apply", []):
            if spec.get("to", "target") != to:
                continue
            chance = spec.get("chance", 100) + (actor.passives.get("ewar", 0) if ab.get("ewar") else 0)
            for f in who:
                note = add_status(actor, f, spec["status"], spec.get("stacks", 1), chance,
                                  spec.get("rounds"), spec.get("amount"), stat, rng)
                if note:
                    notes.append(note if len(who) == 1 else f"{f.name}: {note}")
        return notes

    if kind == "heal":
        targets = allies if ab["target"] == "all" else [target or min(allies, key=lambda f: f.hp / f.max_hp)]
        for t in targets:
            log.append(_heal(actor, t, ab, rng))
    elif kind == "buff" and ab.get("repair"):  # ships: shield booster, armor repairer
        L = ab["repair"]
        if not actor.layers:
            return
        if actor.cap < ab.get("cap", 0):
            log.append(f"⚡ {actor.name} can't run the {ab['name']}: capacitor too low")
            return
        actor.cap -= ab.get("cap", 0)
        boost = 1 + actor.passives.get(f"{L}_rep", 0)
        amt = actor.mend(round(actor.layer_max[L] * ab["power"] * boost), L)
        log.append(f"{LAYER_EMOJI[L]} {actor.name} runs {ab['name']}: +{amt} {LAYER_WORD[L]} "
                   f"(⚡ {round(actor.cap)}/{round(actor.cap_max)})")
    elif kind == "buff":
        if ab["target"] == "self":
            targets, where = [actor], ""
        elif ab["target"] == "all":
            targets, where = allies, " on the crew" if actor.side == "players" else " on its pack"
        else:
            targets = [target or min(allies, key=lambda f: f.hp / f.max_hp)]
            where = "" if targets[0] is actor else f" on {targets[0].name}"
        notes = []
        for spec in ab.get("apply", []):
            name = None
            for t in targets:
                note = add_status(actor, t, spec["status"], spec.get("stacks", 1), spec.get("chance", 100),
                                  spec.get("rounds"), spec.get("amount"), stat, rng)
                name = name or note
            if name:
                shield = targets[0].effect("shield")
                notes.append(f"{name} ({shield['shield']})" if spec["status"] == "shield" and shield else name)
        log.append(f"✨ {actor.name} uses {ab['name']}{where}: {', '.join(notes)}")
    else:  # damage or debuff
        targets = [f for f in foes if f.alive] if ab["target"] == "all" else [target or rng.choice(_targets(foes))]
        if ab.get("power"):
            if ab["target"] == "all":
                log.append(f"🌐 {actor.name} unleashes {ab['name']}!")
            for t in targets:
                if t.alive:
                    log += _strike(actor, t, ab_id, rng, foes, area=ab["target"] == "all")
        else:
            notes = apply_list(targets, "target")
            for t in targets:
                notes += _drain(actor, t, ab)
            log.append(f"📡 {actor.name} uses {ab['name']}"
                       + (f" on {targets[0].name}" if len(targets) == 1 else "")
                       + (f" · {', '.join(notes)}" if notes else " · no effect"))
    self_notes = apply_list([actor], "self") if actor.alive else []
    if self_notes:
        log.append(f"✨ {actor.name}: {', '.join(self_notes)}")
    ally_notes = apply_list(allies, "allies")
    if ally_notes:
        log.append(f"✨ {', '.join(ally_notes)}")


def _drain(actor: Fighter, t: Fighter, ab: dict) -> list[str]:
    """Energy neutralizers drain a target's capacitor; a Nosferatu steals it for you (a little from ships
    that don't use one: their reactor)."""
    amount = ab.get("neut") or ab.get("nos")
    if not amount:
        return []
    amount = round(amount * (1 + actor.passives.get("capwar", 0)))
    took = min(t.cap, amount) if t.cap_max else 0
    if t.cap_max:
        t.cap -= took
    if ab.get("nos") and actor.cap_max:
        got = took or round(amount * 0.6)
        actor.cap = min(actor.cap_max, actor.cap + got)
        return [f"⚡ stole {got} capacitor"]
    return [f"⚡ -{took} capacitor"] if took else []


def _status_line(everyone: list[Fighter]) -> str:
    if everyone and all(f.user_id for f in everyone):  # a duel: player against player
        return "📊 " + " · ".join(f"{f.name} {f.hp}/{f.max_hp} HP" for f in everyone)
    crew = [f for f in everyone if f.side == "players"]
    foes = [f for f in everyone if f.side == "enemies" and f.alive]
    hp = sum(f.hp for f in crew)
    top = sum(f.max_hp for f in crew)
    foe_hp = sum(f.hp for f in foes)
    return f"📊 Crew {hp}/{top} HP · {len(foes)} hostile{'s' if len(foes) != 1 else ''} left ({foe_hp} HP)"


def run_battle(players: list[Fighter], enemies: list[Fighter], seed: int | None = None,
               before_round=None) -> BattleResult:
    """Fight it out and return the result. before_round(round, fighters, log, rng): see battle_steps."""
    steps = battle_steps(players, enemies, seed, before_round)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def battle_steps(players: list[Fighter], enemies: list[Fighter], seed: int | None = None, before_round=None):
    """The fight one round at a time: yields each round's new Turns, and returns the BattleResult.

    before_round(round, fighters, log, rng), if given, runs before every round after the first: that's where pilots
    step in mid-fight (overheat modules, try to warp out). Whatever it adds to the log shows with that round. A
    fighter it marks fled is out of the fight; if every player has fled the result's winner is "fled"."""
    rng = random.Random(seed)
    everyone = players + enemies
    log: list[str] = []
    hp_snaps: list[list[int]] = []
    fx_snaps: list[list[list[dict]]] = []
    turns: list[Turn] = []

    def side_alive(side):
        return [f for f in everyone if f.side == side and f.alive]

    def snapshot():
        hp_snaps.append([f.hp for f in everyone])
        fx_snaps.append([fx_snapshot(f) for f in everyone])

    for f in everyone:  # Shade keystone: open every fight in stealth
        if f.alive and f.passives.get("stealth_start"):
            add_status(None, f, "stealth")
            log.append(f"👤 {f.name} slips into the shadows")

    for rnd in range(1, MAX_ROUNDS + 1):
        log.append(f"**— Round {rnd} —**")
        first_turn = len(turns)
        if before_round and rnd > 1:
            mark = len(log)
            before_round(rnd, everyone, log, rng)
            if len(log) > mark:  # pilots' orders show as a turn of their own
                pilot = next((i for i, f in enumerate(everyone) if f.side == "players"), 0)
                turns.append(Turn(rnd, pilot, log[mark:], [f.hp for f in everyone],
                                  [fx_snapshot(f) for f in everyone]))
            if not side_alive("players") and any(f.fled for f in everyone if f.side == "players"):
                if not any(f.alive for f in everyone if f.side == "players"):
                    snapshot()
                    yield turns[first_turn:]
                    return BattleResult("fled", log, rnd, everyone, hp_snaps, fx_snaps, turns)
        order = sorted((f for f in everyone if f.alive), key=lambda f: (f.stat("spd"), rng.random()), reverse=True)
        for actor in order:
            if not actor.alive:
                continue
            foes = side_alive("enemies" if actor.side == "players" else "players")
            if not foes:
                break
            mark = len(log)
            flags = _start_turn(actor, side_alive(actor.side), log, rng)
            foes = side_alive("enemies" if actor.side == "players" else "players")
            if actor.alive and foes:
                _act(actor, side_alive(actor.side), foes, log, rng, flags)
            if len(log) > mark:  # one snapshot per turn, so the battle can be replayed turn by turn
                turns.append(Turn(rnd, everyone.index(actor), log[mark:],
                                  [f.hp for f in everyone], [fx_snapshot(f) for f in everyone]))
        _bonus_turns(order, everyone, side_alive, log, rng, turns, rnd)

        log.append(_status_line(everyone))
        if turns and turns[-1].round == rnd:
            turns[-1].lines.append(log[-1])  # the round's status line shows with its last turn
        snapshot()
        yield turns[first_turn:]
        if not side_alive("enemies"):
            return BattleResult("players", log, rnd, everyone, hp_snaps, fx_snaps, turns)
        if not side_alive("players"):
            return BattleResult("enemies", log, rnd, everyone, hp_snaps, fx_snaps, turns)

    return BattleResult(None, log, MAX_ROUNDS, everyone, hp_snaps, fx_snaps, turns)


# Squads are paid more than the sum of their parts: the whole squad's payout is this many times what one
# player would get alone, shared evenly. So each player gets 1x, 1.5x, 3x and 4x a solo payout.
SQUAD_PAYOUT = {1: 1, 2: 2.5, 3: 4.5, 4: 7}  # whole squad's pay: each player gets x1, x1.25, x1.5, x1.75
def squad_share(size: int) -> float:
    """Each player's pay, as a multiple of what they'd get doing it alone."""
    size = max(1, min(size, max(SQUAD_PAYOUT)))
    return SQUAD_PAYOUT[size] / size


def squad_rewards(enemies: list[Fighter], size: int, party_level: float) -> tuple[int, int]:
    """SP and credits for each squad member.

    A bigger squad fights a bigger, tougher enemy group, so the group's raw value is first brought back down to
    what one player would have earned, then multiplied by squad_share()."""
    sp, gold = rewards_for(enemies)
    size = max(1, min(size, max(SQUAD_PAYOUT)))
    party = max(1, round(party_level))
    worth = _group_value(party, size) / _group_value(party, 1)  # a squad's enemy group vs a solo's, on average
    share = squad_share(size)
    return max(1, round(sp / worth * share)), max(1, round(gold / worth * share))


@lru_cache(maxsize=256)
def _group_value(level: int, size: int) -> float:
    """Average SP an enemy group is worth for this squad size and level (fixed seeds, so it's steady)."""
    total = 0
    for seed in range(40):
        total += rewards_for(pick_enemies(level, size, random.Random(seed)))[0]
    return total / 40


MERC_LP = 25  # LP for a won ship fight (combat site, anomaly, ambush), solo, before pay multiplier and squad share.
# LP buys the 🚀 License board (data/ship_board.json): about 28,000 LP a section (professions.LICENSE_SECTION_LP).
# Skill board pace (SP): a won fight on foot pays 55 SP, +0.4 per level, so SP doesn't snowball with level.
# At ~2 minutes a fight: a 2nd class license in ~95 fights (about a day of play), a 3rd in ~350 (about a week,
# with skilltree.THIRD_LICENSE_SP), and the whole board in ~1,800 (a couple of months).
SP_PER_FIGHT = (55, 0.4)
MERC_SP = 1.0  # a won merc contract on foot pays this many fights' worth of SP
GUILD_SP = 1.0  # guild runs pay this many fights' worth of SP per stage (×(0.8 + 0.1 × job weight))
EVENT_SP = 2.0  # one-time events (derelicts, distress calls, Xeno invasions and colonies, Juno's story) pay this many
# fights' worth per fight: always more than the best repeatable guild job (1.6 at most), before the same band pay
STORY_FIGHTS = 3  # a chapter of Juno's story is one fight, paid like this many event fights


def fight_sp(level: float) -> float:
    """SP one won fight on foot is worth at this level, solo."""
    base, growth = SP_PER_FIGHT
    return base + growth * (max(1, round(level)) - 1)


def merc_lp(size: int, pay: float = 1.0, level: float | None = None) -> int:
    """LP each squad member gets for winning a ship fight (combat site, anomaly, mission, ambush). Harder fights
    (higher enemy level) pay more: x0.7 at level 1, x1 at 4, x2 at 14, x3 at 24."""
    lv = 1.0 if level is None else 0.6 + level / 10
    return max(1, round(MERC_LP * pay * squad_share(size) * lv))


def merc_sp(level: float, size: int, pay: float = 1.0) -> int:
    """SP each squad member gets for winning a merc contract on foot (a station deck or a planet)."""
    return max(1, round(fight_sp(level) * MERC_SP * pay * squad_share(size)))


def event_sp(level: float, size: int, band: float = 1.0, fights: float = 1) -> int:
    """SP each squad member gets for a fight in a one-time event: EVENT_SP fights' worth, ×band pay (low-sec ×2,
    null-sec ×3), times the squad share."""
    return max(1, round(fight_sp(level) * EVENT_SP * fights * band * squad_share(size)))


def guild_sp(contract_id: str, size: int, level: float) -> int:
    """SP each squad member gets for clearing a guild run: a few fights' worth for your level, more for harder
    jobs (the contract's "ap" weight), times the squad share."""
    con = CONTRACTS[contract_id]
    per_fight = fight_sp(level)
    weight = 0.8 + 0.1 * con["ap"]
    return max(1, round(per_fight * len(con["stages"]) * GUILD_SP * weight * squad_share(size)))


GUILD_CR = (100, 25)  # credits per stage: base + this × the job's fight level (×weight, squad share, band pay)


def guild_cr(contract_id: str, size: int, level: float, band: float = 1.0) -> int:
    """Credits each squad member gets for clearing a guild run (story jobs pay none: Juno pays in ships)."""
    con = CONTRACTS[contract_id]
    if con.get("story"):
        return 0
    base, per = GUILD_CR
    weight = 0.8 + 0.1 * con["ap"]
    return int(round((base + per * level) * len(con["stages"]) * weight * squad_share(size) * band, -1))


def rewards_for(enemies: list[Fighter]) -> tuple[int, int]:
    """Total XP and credits for beating this enemy group (each player gets the full amount)."""
    by_id = {e["id"]: e for e in ENEMIES}
    xp = sum(round(by_id[f.enemy_id]["xp"] * f.scale) for f in enemies)
    gold = sum(round(by_id[f.enemy_id]["gold"] * f.scale) for f in enemies)
    return xp, gold


# ---------------------------------------------------------------- city contracts (multi-stage fights)
STAGE_BUDGET = 0.4  # each contract stage is lighter than a normal job, since HP carries over...
STAGE_BUDGET_PER_CREW = 0.045  # ...but bigger squads (who can heal and cover each other) get more
BOSS_SCALE = 1.1  # the elite at the end of a contract (solo)...
BOSS_SCALE_PER_CREW = 0.12  # ...tougher for each extra crew member
CONTRACT_SQUAD_BONUS = 0.5  # stage enemies get half the usual squad-size toughness (the budget grows too)


def contract_enemies(contract_id: str, stage: int, levels: list[int], rng: random.Random,
                     crew_boost: float = 1.0) -> list[Fighter]:
    """Enemies for one stage (0-based) of a city contract. The last stage is led by an elite boss.
    crew_boost: how much tougher NPC crew make it (see game.crew.THREAT)."""
    con = CONTRACTS[contract_id]
    party_level = sum(levels) / len(levels)
    last = stage == len(con["stages"]) - 1
    size = len(levels)
    budget_scale = (STAGE_BUDGET + STAGE_BUDGET_PER_CREW * size) * (1 + 0.1 * stage)  # later stages hit harder
    if not last:
        return pick_enemies(party_level, len(levels), rng, levels, pool_ids=con["enemies"], budget_scale=budget_scale,
                            squad_bonus=CONTRACT_SQUAD_BONUS, toughness=crew_boost)
    boss = next(e for e in ENEMIES if e["id"] == con["boss"])
    gap = party_level - boss["level"]
    scale = (max(0.6, 1 + SCALE_PER_LEVEL * gap) * (1 + SQUAD_BONUS * (size - 1))
             * (BOSS_SCALE + BOSS_SCALE_PER_CREW * (size - 1)) * crew_boost)
    fighters = [Fighter.from_enemy(boss, f"Elite {boss['name']}", scale=round(scale, 2))]
    if len(levels) > 1:  # bigger squads also face the boss's escorts
        escorts = pick_enemies(party_level, len(levels), rng, levels, pool_ids=con["enemies"],
                               budget_scale=budget_scale * 0.5, squad_bonus=CONTRACT_SQUAD_BONUS, toughness=crew_boost)
        fighters += escorts[:size // 2]  # 1 escort for 2-3 crew, 2 for 4
    return fighters


GUARD_TOUGHNESS = 0.45  # a story boss's guards, each this tough next to a solo pilot's ordinary enemy
GUARDED_BOSS = 0.8  # and the boss itself is this much softer when it brings guards


def boss_group(boss_id: str, escorts: list[str], levels: list[int], rng: random.Random,
               level_floor: int = 0, toughness: float = 1.0, escort_from: int = 3,
               guards: int = 0) -> list[Fighter]:
    """A boss fight outside a guild job (an invasion's queen): the boss, scaled to the squad, plus escorts for
    squads of `escort_from` or more. Story quests use `guards` instead: that many escorts whatever the squad's size,
    each sized for one pilot (escorts scaled to the squad made trios lose fights duos won)."""
    party_level = max(level_floor, sum(levels) / len(levels))
    size = len(levels)
    boss = next(e for e in ENEMIES if e["id"] == boss_id)
    gap = party_level - boss["level"]
    scale = (max(0.6, 1 + SCALE_PER_LEVEL * gap) * (1 + SQUAD_BONUS * (size - 1))
             * (BOSS_SCALE + BOSS_SCALE_PER_CREW * (size - 1))) * toughness * (GUARDED_BOSS if guards else 1)
    fighters = [Fighter.from_enemy(boss, boss["name"], scale=round(scale, 2))]
    for _ in range(guards):  # light guards: the boss stays the fight
        fighters += pick_enemies(party_level, 1, rng, [round(party_level)], pool_ids=escorts,
                                 toughness=toughness * GUARD_TOUGHNESS)[:1]
    if size >= escort_from:  # trios and bigger also face an escort
        fighters += pick_enemies(party_level, size, rng, levels, pool_ids=escorts, budget_scale=0.35 * toughness,
                                 squad_bonus=CONTRACT_SQUAD_BONUS)[:(size - 1) // 2]
    return fighters


def contract_ap(contract_id: str) -> int:
    return CONTRACTS[contract_id]["ap"]


def ready_for_next_stage(players: list[Fighter]) -> None:
    """Between stages: HP, knock-outs and status effects stay, but ability cooldowns reset."""
    for f in players:
        f.cooldowns.clear()


def use_supply(f: Fighter, item_id: str) -> str:
    """Apply a supply item to a fighter between contract stages. Returns a log line."""
    item = ITEMS[item_id]
    use = item["use"]
    parts = []
    if use.get("cleanse"):
        bad = [e for e in f.effects if not e.get("good")]
        f.effects = [e for e in f.effects if e.get("good")]
        parts.append(f"cleared {', '.join(e['name'] for e in bad)}" if bad else "nothing to clear")
    if use.get("heal_pct"):
        was_down = not f.alive
        amt = min(f.max_hp - f.hp, max(1, round(f.max_hp * use["heal_pct"])))
        f.hp += amt
        parts.append(("back on their feet, " if was_down else "") + f"+{amt} HP")
    if use.get("status"):
        add_status(None, f, use["status"])
        e = f.effect(use["status"])
        parts.append(f"**{e['name']}** for {e['rounds']} turns")
    return f"🧪 {f.name} uses {item['name']}: {'; '.join(parts)}"
