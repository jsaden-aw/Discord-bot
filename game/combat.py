"""Auto-battle engine. Pure Python with no Discord code, so it can be tested on its own."""
import random
from dataclasses import dataclass, field

from .character import Character
from .data import ABILITIES, ENEMIES

MAX_ROUNDS = 30
BASE_CRIT = 0.05


@dataclass
class Fighter:
    name: str
    side: str  # "players" or "enemies"
    stats: dict
    abilities: list[str]
    passives: dict = field(default_factory=dict)
    hp: int = 0
    cooldowns: dict = field(default_factory=dict)
    user_id: int | None = None
    enemy_id: str | None = None

    def __post_init__(self):
        self.max_hp = self.stats["hp"]
        self.hp = self.max_hp

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @classmethod
    def from_character(cls, c: Character) -> "Fighter":
        return cls(c.name, "players", c.stats(), c.abilities(), c.passives(), user_id=c.user_id)

    @classmethod
    def from_enemy(cls, e: dict, label: str | None = None) -> "Fighter":
        return cls(label or e["name"], "enemies", dict(e["stats"]), list(e["abilities"]), enemy_id=e["id"])


@dataclass
class BattleResult:
    winner: str | None  # "players", "enemies", or None for a draw
    log: list[str]
    rounds: int
    fighters: list[Fighter]
    hp_after_round: list[list[int]] = field(default_factory=list)  # HP of each fighter, per round


def pick_enemies(party_level: float, party_size: int, rng: random.Random) -> list[Fighter]:
    """Pick an enemy group that fits the party's average level and size."""
    pool = [e for e in ENEMIES if e["level"] <= party_level + 1] or ENEMIES[:1]
    pool.sort(key=lambda e: e["level"])
    pool = pool[-4:]  # the strongest few the party can handle
    count = min(4, max(1, party_size + rng.choice([0, 0, 1])))
    picks = [rng.choice(pool) for _ in range(count)]
    # Number duplicates: "Goblin A", "Goblin B"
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
        fighters.append(Fighter.from_enemy(e, label))
    return fighters


def _choose_action(actor: Fighter, allies: list[Fighter], foes: list[Fighter]):
    """Simple AI: heal if needed, area attack if useful, else the strongest hit."""
    ready = [a for a in actor.abilities if actor.cooldowns.get(a, 0) == 0]
    heals = [a for a in ready if ABILITIES[a]["kind"] == "heal"]
    hurt = [f for f in allies if f.hp < f.max_hp * 0.5]
    if heals and hurt:
        return max(heals, key=lambda a: ABILITIES[a]["power"])
    aoe = [a for a in ready if ABILITIES[a]["kind"] == "damage" and ABILITIES[a]["target"] == "all"]
    if aoe and len(foes) >= 2:
        return max(aoe, key=lambda a: ABILITIES[a]["power"])
    single = [a for a in ready if ABILITIES[a]["kind"] == "damage" and ABILITIES[a]["target"] == "single"]
    if single:
        return max(single, key=lambda a: ABILITIES[a]["power"])
    return "attack"


def _damage(actor: Fighter, target: Fighter, ab: dict, rng: random.Random) -> tuple[int, bool]:
    power = ab["power"]
    if ab is not ABILITIES["attack"]:
        power *= 1 + actor.passives.get("spell_power", 0)
    raw = actor.stats[ab["stat"]] * power - target.stats["def"] * 0.5
    raw *= rng.uniform(0.9, 1.1)
    if actor.passives.get("berserk") and actor.hp < actor.max_hp * 0.3:
        raw *= 1 + actor.passives["berserk"]
    crit = rng.random() < BASE_CRIT + actor.passives.get("crit", 0)
    if crit:
        raw *= 1.5
    return max(1, round(raw)), crit


def _heal_amount(actor: Fighter, ab: dict, rng: random.Random) -> int:
    power = ab["power"] * (1 + actor.passives.get("spell_power", 0))
    return max(1, round(actor.stats[ab["stat"]] * power * rng.uniform(0.9, 1.1)))


def run_battle(players: list[Fighter], enemies: list[Fighter], seed: int | None = None) -> BattleResult:
    rng = random.Random(seed)
    everyone = players + enemies
    log: list[str] = []
    snapshots: list[list[int]] = []

    def side_alive(side):
        return [f for f in everyone if f.side == side and f.alive]

    for rnd in range(1, MAX_ROUNDS + 1):
        log.append(f"**— Round {rnd} —**")
        order = sorted((f for f in everyone if f.alive), key=lambda f: (f.stats["spd"], rng.random()), reverse=True)
        for actor in order:
            if not actor.alive:
                continue
            foes = side_alive("enemies" if actor.side == "players" else "players")
            if not foes:
                break
            allies = side_alive(actor.side)

            regen = actor.passives.get("regen")
            if regen and actor.hp < actor.max_hp:
                amt = min(actor.max_hp - actor.hp, max(1, round(actor.max_hp * regen)))
                actor.hp += amt
                log.append(f"🌿 {actor.name} regenerates {amt} HP")

            ab_id = _choose_action(actor, allies, foes)
            ab = ABILITIES[ab_id]
            if ab["cooldown"]:
                actor.cooldowns[ab_id] = ab["cooldown"] + 1  # +1: it ticks down at the end of this turn

            if ab["kind"] == "heal":
                targets = allies if ab["target"] == "all" else [min(allies, key=lambda f: f.hp / f.max_hp)]
                for t in targets:
                    amt = min(t.max_hp - t.hp, _heal_amount(actor, ab, rng))
                    t.hp += amt
                    log.append(f"💚 {actor.name} uses {ab['name']} on {t.name} (+{amt} HP)")
            else:
                targets = foes if ab["target"] == "all" else [rng.choice(foes)]
                verb = "attacks" if ab_id == "attack" else f"uses {ab['name']} on"
                for t in targets:
                    dmg, crit = _damage(actor, t, ab, rng)
                    t.hp = max(0, t.hp - dmg)
                    line = f"{'💥' if crit else '⚔️'} {actor.name} {verb} {t.name} for {dmg}{' (crit!)' if crit else ''}"
                    if not t.alive:
                        line += f", ☠️ {t.name} falls!"
                    log.append(line)

            for k in list(actor.cooldowns):
                actor.cooldowns[k] = max(0, actor.cooldowns[k] - 1)

        snapshots.append([f.hp for f in everyone])
        if not side_alive("enemies"):
            return BattleResult("players", log, rnd, everyone, snapshots)
        if not side_alive("players"):
            return BattleResult("enemies", log, rnd, everyone, snapshots)

    return BattleResult(None, log, MAX_ROUNDS, everyone, snapshots)


def rewards_for(enemies: list[Fighter]) -> tuple[int, int]:
    """Total XP and gold for beating this enemy group (each player gets the full amount)."""
    by_id = {e["id"]: e for e in ENEMIES}
    xp = sum(by_id[f.enemy_id]["xp"] for f in enemies)
    gold = sum(by_id[f.enemy_id]["gold"] for f in enemies)
    return xp, gold
