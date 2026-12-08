"""Juno's Last Run: three story fights at Port Calder with Juno Kade fighting at your side.

Talk to Juno at any level to start. Each chapter is one fight (a squad can come along). Clearing chapter N moves
every crew member who was on chapter N to the next one. In the third fight Juno is killed, and her ship, the
Rustwing, becomes yours: that opens the Reach.

The fights are tuned for a level 10 pilot and scaled to the squad's level, so they're about as hard at any level.
"""
import random

from game.character import STARTER_CAP, Character
from game.combat import Fighter, contract_enemies
from game.data import CONTRACTS, ENEMIES
from game.port_art import PILOT_SPRITE
from game import universe as U

CHAPTERS = ("juno_1", "juno_2", "juno_3")  # contract ids, in order
FLAG = "juno"  # c.flags[FLAG] = chapters cleared (0-3)


def done(c: Character) -> int:
    return int(c.flags.get(FLAG, 0))


def chapter(c: Character) -> str | None:
    """The chapter this pilot can play next, or None once the Rustwing is theirs."""
    if c.flags.get("rustwing"):
        return None
    return CHAPTERS[min(done(c), len(CHAPTERS) - 1)]


def number(cid: str) -> int:
    """1, 2 or 3."""
    return CHAPTERS.index(cid) + 1


def ally(level: float) -> Fighter:
    """Juno as a gunner at the squad's level, drawn as herself."""
    j = Character.new(0, "Juno", "gunner")
    j.level = max(1, round(level))
    f = Fighter.from_character(j)
    f.user_id = None
    f.sprite = dict(PILOT_SPRITE)
    return f


def _power(level: float) -> float:
    """How strong a pilot is at this level (a gunner's HP), to scale story enemies with."""
    j = Character.new(0, "Juno", "gunner")
    j.level = max(1, round(level))
    return j.stats()["hp"]


def enemies(cid: str, levels: list[int], rng: random.Random) -> list[Fighter]:
    """The chapter's boss (with the usual escorts for bigger squads), plus its fixed story escorts, as for a level
    10 squad and then scaled to the squad's real level. Juno doesn't count toward the squad size: the escorts are
    what make each chapter harder than the last."""
    by_id = {e["id"]: e for e in ENEMIES}
    k = _power(sum(levels) / len(levels)) / _power(STARTER_CAP) * CONTRACTS[cid].get("difficulty", 1.0)
    group = contract_enemies(cid, 0, [STARTER_CAP] * len(levels), rng)
    group += [Fighter.from_enemy(by_id[e], scale=s) for e, s in CONTRACTS[cid].get("escorts", [])]
    return [Fighter.from_enemy(by_id[f.enemy_id], f.name, scale=round(f.scale * k, 3)) for f in group]


def clear(c: Character, cid: str) -> bool:
    """Marks a chapter cleared for this pilot. True if it was their chapter; on the last one they get the Rustwing."""
    if chapter(c) != cid:
        return False
    c.flags[FLAG] = number(cid)
    if number(cid) == len(CHAPTERS):
        U.grant_rustwing(c)
    return True
