"""🌐 Fights followed live from the website.

A fight is played once, by the same code whether it was started from Discord or the browser (cogs/battle.py). While
it plays, every turn is also written here, so the website's ⚔️ Fight page can show the same fight live: who's in it,
each turn's log lines and everyone's HP, shields, armor and hull after it. Nothing here changes the fight.
"""
import time

from .data import STATUSES

FEEDS: dict[int, dict] = {}  # fight id (its Discord message id) -> what happened so far
BY_USER: dict[int, int] = {}  # pilot -> the fight they're in, or were in last
KEEP = 20 * 60  # a finished fight stays readable this long


def _prune(now: float) -> None:
    for fid in [f for f, d in FEEDS.items() if d["done"] and now - d["ended"] > KEEP]:
        FEEDS.pop(fid, None)
    for uid in [u for u, f in BY_USER.items() if f not in FEEDS]:
        BY_USER.pop(uid, None)


def open_feed(fid: int, members: list[int], title: str, ship: bool, where: str | None = None) -> None:
    """A fight starts: these pilots can follow it."""
    now = time.time()
    _prune(now)
    FEEDS[fid] = {"id": fid, "title": title, "ship": ship, "where": where, "members": list(members),
                  "started": now, "ended": 0, "done": False, "rosters": [], "frames": [], "notes": {}}
    for uid in members:
        BY_USER[uid] = fid


def _fx(effects: list[dict]) -> dict:
    out = {"st": []}
    for e in effects:
        if e.get("id") == "_layers":
            out["layers"] = {k: e[k] for k in ("s", "a", "h", "s_max", "a_max", "h_max", "cap", "cap_max") if k in e}
            continue
        st = STATUSES.get(e.get("id"), {})
        n = e.get("stacks", 1)
        out["st"].append({"e": st.get("emoji", "•"), "n": e.get("name") or st.get("name", e.get("id")),
                          "x": n if st.get("max", 1) > 1 else 0, "good": bool(st.get("good"))})
    return out


def _spr(spec: dict | None) -> dict:
    """What the website needs to draw this fighter (the same picture Discord's fight image uses)."""
    spec = spec or {}
    col = list(spec.get("color") or [180, 180, 200])[:3]
    return {"shape": str(spec.get("shape") or "drone"), "c": ",".join(str(int(v)) for v in col),
            "z": int(spec.get("size", 1)) if spec.get("ship") else 0}


def roster(fid: int, fighters: list, hp: list[int], effects: list[list[dict]], stage: str | None = None,
           labels: tuple[str, str] = ("SQUAD", "HOSTILES")) -> None:
    """Who's fighting (a contract's next stage brings new hostiles: a new roster)."""
    feed = FEEDS.get(fid)
    if not feed:
        return
    feed["rosters"].append({"stage": stage, "labels": list(labels), "fighters": [
        {"name": f.name, "side": f.side, "max": f.max_hp, "me": f.user_id, "ship": bool(f.layers),
         "color": list((f.sprite or {}).get("color") or [180, 180, 200])[:3], "spr": _spr(f.sprite)} for f in fighters]})
    feed["frames"].append({"r": len(feed["rosters"]) - 1, "round": 0, "actor": None, "lines": [],
                           "hp": list(hp), "fx": [_fx(e) for e in effects]})


def frame(fid: int, turn) -> None:
    """One fighter's turn: what they did and everyone's state after it."""
    feed = FEEDS.get(fid)
    if not feed or not feed["rosters"]:
        return
    feed["frames"].append({"r": len(feed["rosters"]) - 1, "round": turn.round, "actor": turn.actor,
                           "lines": list(turn.lines), "hp": list(turn.hp), "fx": [_fx(e) for e in turn.effects]})


def finish(fid: int, report: dict[int, str] | None, error: str | None = None) -> None:
    feed = FEEDS.get(fid)
    if not feed:
        return
    feed["done"], feed["ended"] = True, time.time()
    feed["notes"] = {str(k): v for k, v in (report or {}).items()}
    feed["error"] = error


def for_user(uid: int, since: int = 0) -> dict | None:
    """The fight this pilot is in (or just finished), with the turns after the first `since`."""
    _prune(time.time())
    feed = FEEDS.get(BY_USER.get(uid, 0))
    if not feed:
        return None
    out = {k: v for k, v in feed.items() if k not in ("frames", "notes", "members")}
    out["frames"] = feed["frames"][since:]
    out["from"] = since
    out["total"] = len(feed["frames"])
    out["note"] = feed["notes"].get(str(uid))
    return out
