"""Parties: up to MAX players who fly and fight together.

A player invites another; the invitee accepts (after a warning if the route to the leader runs through low or
null-sec) and their autopilot flies them to the leader. From then on the members follow the leader: when the
leader jumps to another system they're sent after them, and when the leader starts a fight every member who has
caught up is pulled into it automatically. Fights start straight away; there's no lobby to join.

Members can leave whenever they like; the leader can kick members or disband the party. A party whose leader does
nothing for IDLE_MINUTES is disbanded.

The state is shared world state: {leader_id: {"leader", "members": [ids, leader first], "invites": {uid: until},
"active": time}}, saved in the database's world table. Everything here works on ids and the time, so it can be
tested without Discord.
"""
import time

MAX = 4
IDLE_MINUTES = 20
INVITE_MINUTES = 10

DB = None  # the game database (set by attach; None in tests: kept in memory)
_STATE: dict | None = None
NEWS: dict[int, str] = {}  # uid -> a note to show them next time (kicked, disbanded...)


def attach(db) -> None:
    global DB, _STATE
    DB = db
    raw = db.world("parties") or {}
    _STATE = {int(k): dict(v, members=[int(m) for m in v["members"]],
                           invites={int(u): t for u, t in v.get("invites", {}).items()}) for k, v in raw.items()}


def _parties() -> dict:
    global _STATE
    if _STATE is None:
        _STATE = {}
    return _STATE


def _save() -> None:
    if DB is not None:
        DB.set_world("parties", {str(k): dict(v, invites={str(u): t for u, t in v["invites"].items()})
                                 for k, v in _parties().items()})


def reset() -> None:
    """Forget every party (tests)."""
    global _STATE
    _STATE = {}
    NEWS.clear()


def expire(now: float | None = None) -> list[dict]:
    """Disband parties whose leader went quiet, and drop old invites. Returns the parties disbanded."""
    now = time.time() if now is None else now
    gone = []
    for lid, p in list(_parties().items()):
        p["invites"] = {u: t for u, t in p["invites"].items() if t > now}
        if now - p["active"] > IDLE_MINUTES * 60:
            gone.append(_parties().pop(lid))
            for uid in p["members"][1:]:
                NEWS[uid] = f"👥 The party broke up: its leader was idle for {IDLE_MINUTES} minutes."
            NEWS[lid] = f"👥 Your party broke up: you were idle for {IDLE_MINUTES} minutes."
        elif len(p["members"]) == 1 and not p["invites"]:
            _parties().pop(lid)  # a party of one with nobody invited is no party
    if gone:
        _save()
    return gone


def party_of(uid: int, now: float | None = None) -> dict | None:
    """The party this player is in (as leader or member), or None."""
    expire(now)
    for p in _parties().values():
        if uid in p["members"]:
            return p
    return None


def leader_of(uid: int, now: float | None = None) -> int | None:
    p = party_of(uid, now)
    return p["leader"] if p else None


def is_leader(uid: int, now: float | None = None) -> bool:
    p = party_of(uid, now)
    return bool(p) and p["leader"] == uid


def followers(uid: int, now: float | None = None) -> list[int]:
    """The members who follow this player (empty unless they lead a party)."""
    p = party_of(uid, now)
    return list(p["members"][1:]) if p and p["leader"] == uid else []


def invites_for(uid: int, now: float | None = None) -> list[int]:
    """Leaders who have invited this player, newest party first."""
    expire(now)
    return [lid for lid, p in _parties().items() if uid in p["invites"]]


def touch(uid: int, now: float | None = None) -> None:
    """The leader did something: keep the party alive."""
    p = _parties().get(uid)
    if p:
        p["active"] = time.time() if now is None else now


def invite(leader: int, target: int, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    if target == leader:
        return False, "You can't invite yourself."
    mine = party_of(leader, now)
    if mine and mine["leader"] != leader:
        return False, "Only your party's leader can invite. Leave the party to start your own."
    if party_of(target, now):
        return False, "They're already in a party."
    p = mine or _parties().setdefault(leader, {"leader": leader, "members": [leader], "invites": {}, "active": now})
    if len(p["members"]) + len(p["invites"]) >= MAX and target not in p["invites"]:
        return False, f"A party holds {MAX} players, invites included."
    p["invites"][target] = now + INVITE_MINUTES * 60
    p["active"] = now
    _save()
    return True, f"Invite sent. It lasts {INVITE_MINUTES} minutes."


def accept(uid: int, leader: int, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    p = _parties().get(leader)
    if not p or uid not in p["invites"] or p["invites"][uid] <= now:
        return False, "That invite has expired."
    if party_of(uid, now):
        return False, "You're already in a party. Leave it first."
    if len(p["members"]) >= MAX:
        return False, "That party is full."
    del p["invites"][uid]
    p["members"].append(uid)
    _save()
    return True, "You joined the party."


def decline(uid: int, leader: int) -> tuple[bool, str]:
    p = _parties().get(leader)
    if p and uid in p["invites"]:
        del p["invites"][uid]
        _save()
    return True, "Invite declined."


def leave(uid: int, now: float | None = None) -> tuple[bool, str]:
    p = party_of(uid, now)
    if not p:
        return False, "You're not in a party."
    if p["leader"] == uid:
        return disband(uid)
    p["members"].remove(uid)
    NEWS[p["leader"]] = "👥 A member left your party."
    if len(p["members"]) == 1 and not p["invites"]:
        _parties().pop(p["leader"], None)
    _save()
    return True, "You left the party."


def kick(leader: int, uid: int, now: float | None = None) -> tuple[bool, str]:
    p = _parties().get(leader)
    if not p or uid not in p["members"] or uid == leader:
        return False, "They're not in your party."
    p["members"].remove(uid)
    p["active"] = time.time() if now is None else now
    NEWS[uid] = "👥 You were removed from the party."
    if len(p["members"]) == 1 and not p["invites"]:
        _parties().pop(leader, None)
    _save()
    return True, "Removed from the party."


def disband(leader: int) -> tuple[bool, str]:
    p = _parties().pop(leader, None)
    if not p:
        return False, "You're not leading a party."
    for uid in p["members"][1:]:
        NEWS[uid] = "👥 Your party's leader disbanded the party."
    _save()
    return True, "Party disbanded."


def news(uid: int) -> str | None:
    """A party note waiting for this player (shown once)."""
    return NEWS.pop(uid, None)


# ---------------------------------------------------------------- following the leader
def risky_systems(c, dest: str) -> list[str]:
    """Low and null-sec systems on the autopilot route from here to dest (the warning before following)."""
    from . import universe as U
    from .data import SYSTEMS
    if c.location not in SYSTEMS or dest not in SYSTEMS:
        return []
    return [s for s in (U.route(c.location, dest) or []) if SYSTEMS[s]["sec"] < 0.5]


def fly_to(c, leader, now: float, rng=None) -> tuple[bool, str]:
    """Set the follower's autopilot for the leader's system (nothing to do if they're already there)."""
    from . import universe as U
    if c.location == leader.location:
        return True, "You're in the same system as your leader."
    if U.in_wormhole(leader):
        return False, "Your leader is in wormhole space: there's no autopilot route there."
    if U.in_wormhole(c):
        return False, "You're in wormhole space: scan your way out, then follow."
    return U.travel(c, leader.location, now, rng)


def catch_up(c, leader, foot: bool) -> str | None:
    """Put a follower beside the leader for a fight: docked at the leader's station (on foot) or at the leader's
    site in space (ship fights). Returns why they can't come, or None (and c has moved)."""
    from . import universe as U
    if c.location != leader.location:
        return "still on the way"
    if c.ambush:
        return "fighting pirates of their own"
    why = U.busy_reason(c)
    if why:
        return "busy"
    if foot:
        if not leader.docked:
            return "the fight is on foot"
        c.docked, c.site = leader.docked, None
    else:
        if not U.active_ship(c):
            return "no ship"
        c.docked, c.site = None, leader.site
    return None
