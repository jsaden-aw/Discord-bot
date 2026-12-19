"""📖 Story and quests: long arcs of 10-15 steps, written as data (data/quests/*.json).

Every arc has a quest giver ({"giver": {"name", "station"}}): you start it by docking at that station. An arc
unlocks by finishing another arc (or Juno's Last Run), level, faction standing or profession rank. Each step
has some story text and one goal:

  talk        nothing to do: read it and carry on
  dock        dock at a station                        {"station"}
  visit       fly into a system                        {"system"}
  fight_ship  a fight that shows up in your warp list   {"system", "name", "level", "pool"?, "boss"?, "guards"?, "toughness"?}
  fight_foot  a fight on foot from a station            {"station", "name", "level", "enemies", "boss"?, "guards"?, "toughness"?}
             a boss comes with `guards` (default 1) from the pool/enemies, each sized for one pilot
  practice    do a profession's work (rank practice)   {"prof", "amount"}
  rank        reach a profession rank                  {"prof", "rank"}
  have        hand goods in at a station               {"item", "qty", "station"}

Fights are won like any other fight (your party can come along); every other goal is turned in from the journal
with Continue. Steps pay as they're done and the arc pays a big reward at the end.

State: c.flags["quests"] = {arc_id: {"step": i, "base": practice xp when the step began, "done": True once over}}.
"""
import json
import os

from .data import BLUEPRINTS, COMMODITIES, ENEMIES, FACTIONS, HULLS, STATIONS, SYSTEMS

QUEST_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "quests")
GROUPS = [("story", "📖 Story"), ("faction", "⚖️ Factions"), ("alien", "👽 Aliens"), ("profession", "🛠️ Professions")]
SITE_PAY = 1.5  # quest fights in space pay this times a combat site's credits and LP
GOALS = ("talk", "dock", "visit", "fight_ship", "fight_foot", "practice", "rank", "have", "try")
# "try" goals: do something once (or a few times) after the step begins. The game calls note() where it happens.
TRIES = {"secm": "finish a security mission", "sell": "sell goods at a station market", "skill": "unlock a Skill board node",
         "refine": "refine ore", "build": "start a build job in Industry", "party": "be in a party",
         "scan": "scan with probes", "colony": "claim a planet colony", "wormhole": "jump into a wormhole"}


def note(c, what: str, n: int = 1) -> None:
    """Count something a pilot did, for "try" quest goals (and the story moves on by itself)."""
    tried = c.flags.setdefault("tried", {})
    tried[what] = tried.get(what, 0) + n


def _tries(c, what: str) -> int:
    if what == "party":  # being in one counts, whoever invited whom
        from . import party as PARTY
        return 1 if PARTY.party_of(c.user_id) else 0
    return c.flags.get("tried", {}).get(what, 0)


def _load() -> dict[str, dict]:
    arcs = {}
    if not os.path.isdir(QUEST_DIR):
        return arcs
    for name in sorted(os.listdir(QUEST_DIR)):
        if name.endswith(".json"):
            with open(os.path.join(QUEST_DIR, name), encoding="utf-8") as f:
                arc = json.load(f)
            arcs[arc["id"]] = arc
    return dict(sorted(arcs.items(), key=lambda kv: (kv[1].get("order", 99), kv[0])))


ARCS: dict[str, dict] = _load()


# ---------------------------------------------------------------- state
def book(c) -> dict:
    return c.flags.setdefault("quests", {})


def state(c, arc_id: str) -> dict | None:
    return book(c).get(arc_id)


def done(c, arc_id: str) -> bool:
    if arc_id == "juno":
        return bool(c.flags.get("rustwing"))
    s = state(c, arc_id)
    return bool(s and s.get("done"))


def active(c) -> list[str]:
    return [a for a, s in book(c).items() if a in ARCS and not s.get("done")]


def step(c, arc_id: str) -> dict | None:
    s = state(c, arc_id)
    if not s or s.get("done"):
        return None
    return ARCS[arc_id]["steps"][s["step"]]


def _xp(c, pid: str) -> float:
    return (c.prof.get(pid) or {}).get("xp", 0)


# ---------------------------------------------------------------- unlocking
def locked_reason(c, arc_id: str) -> str | None:
    """Why an arc can't be started yet, or None."""
    from . import universe as U  # imported here: universe is a heavy module
    from .professions import PROF_INFO, prof
    need = ARCS[arc_id].get("unlock", {})
    after = need.get("after")
    if after and not done(c, after):
        name = "Juno's Last Run" if after == "juno" else ARCS[after]["name"]
        return f"Finish **{name}** first"
    if c.level < need.get("level", 0):
        return f"Level {need['level']} needed"
    for f, v in need.get("standing", {}).items():
        if U.standing(c, f) < v:
            return f"{FACTIONS[f]['short']} standing {v:+g} needed (you have {U.standing(c, f):+.2f})"
    for pid, r in need.get("rank", {}).items():
        if prof(c, pid)["level"] < r:
            return f"{PROF_INFO[pid]['name']} rank {r} needed"
    return None


def start(c, arc_id: str) -> tuple[bool, str]:
    if arc_id not in ARCS:
        return False, "No such quest."
    if state(c, arc_id):
        return False, "You've already started this one."
    why = locked_reason(c, arc_id)
    if why:
        return False, why + "."
    giver = ARCS[arc_id].get("giver")
    if giver and c.docked != giver["station"]:
        return False, f"{where_to_start(arc_id)} to start it."
    book(c)[arc_id] = {"step": 0}
    c.flags["quest_focus"] = arc_id  # the main screens' green 📖 Story button opens this one now
    _begin_step(c, arc_id)
    return True, f"📖 **{ARCS[arc_id]['name']}** begins."


def where_to_start(arc_id: str) -> str:
    """'Talk to Sister Vael at the Ashen Cathedral (Pyre)'."""
    g = ARCS[arc_id].get("giver")
    if not g:
        return "Start it from the journal"
    st = STATIONS[g["station"]]
    return f"Talk to **{g['name']}** at **{st['name']}** ({SYSTEMS[st['system']]['name']})"


def offered_here(c) -> list[str]:
    """Arcs you could start at the station you're docked at."""
    return [a for a, arc in ARCS.items() if arc.get("giver", {}).get("station") == c.docked and c.docked
            and not state(c, a) and not locked_reason(c, a)]


def _begin_step(c, arc_id: str) -> None:
    s, st = state(c, arc_id), step(c, arc_id)
    s.pop("base", None)
    if st and st["goal"]["type"] == "practice":
        s["base"] = _xp(c, st["goal"]["prof"])
    if st and st["goal"]["type"] == "try" and st["goal"]["what"] != "party":
        s["base"] = _tries(c, st["goal"]["what"])


# ---------------------------------------------------------------- goals
def progress(c, arc_id: str) -> tuple[bool, str]:
    """(ready to turn in, a line on where the current goal stands)."""
    from . import universe as U
    from .professions import PROF_INFO, prof
    st = step(c, arc_id)
    if not st:
        return False, ""
    g = st["goal"]
    t = g["type"]
    if t == "talk":
        return True, "Read on."
    if t == "dock":
        name = STATIONS[g["station"]]["name"]
        return c.docked == g["station"], f"Dock at **{name}** ({SYSTEMS[STATIONS[g['station']]['system']]['name']})."
    if t == "visit":
        return c.location == g["system"], f"Fly to **{SYSTEMS[g['system']]['name']}**."
    if t == "fight_ship":
        return False, (f"⚔️ Warp to **{g['name']}** in **{SYSTEMS[g['system']]['name']}** and win the fight "
                       f"(enemy ships around level {fight_level(c, g)}).")
    if t == "fight_foot":
        st_name = STATIONS[g["station"]]["name"]
        return False, f"⚔️ Dock at **{st_name}** and fight **{g['name']}** on foot: press ⚔️ **Fight** on the 📖 Story page."
    if t == "practice":
        info = PROF_INFO[g["prof"]]
        have = _xp(c, g["prof"]) - state(c, arc_id).get("base", 0)
        how = info["jobs"].split(" · ")[-1]
        return have >= g["amount"], (f"{info['emoji']} {info['name']} work: **{min(have, g['amount']):g}/"
                                     f"{g['amount']:g}** practice ({how}).")
    if t == "try":
        have = _tries(c, g["what"]) - state(c, arc_id).get("base", 0)
        n = g.get("amount", 1)
        return have >= n, f"🎯 {g.get('hint') or TRIES[g['what']].capitalize()}" + (f" (**{min(have, n)}/{n}**)." if n > 1 else ".")
    if t == "rank":
        info = PROF_INFO[g["prof"]]
        r = prof(c, g["prof"])["level"]
        return r >= g["rank"], f"{info['emoji']} Reach **{info['name']} rank {g['rank']}** (you're {r})."
    if t == "have":
        where = g.get("station")
        here = c.docked == where if where else bool(c.docked)
        got = c.cargo.get(g["item"], 0) + (U.stored(c, c.docked, g["item"]) if c.docked else 0)
        place = STATIONS[where]["name"] if where else "any station"
        return (here and got >= g["qty"]), (f"📦 Bring **{g['qty']:,} {COMMODITIES[g['item']]['name']}** to "
                                            f"**{place}** (you have {got:,} here)." if c.docked else
                                            f"📦 Bring **{g['qty']:,} {COMMODITIES[g['item']]['name']}** to "
                                            f"**{place}**.")
    return False, ""


def fight_level(c, g: dict) -> int:
    from . import universe as U
    return max(g.get("level", 1), U.danger_floor(SYSTEMS[g["system"]]) if g.get("system") else 0)


def turn_in(c, arc_id: str) -> tuple[bool, str]:
    """Hand in a finished non-fight goal: pay the step, move on (and finish the arc after its last step)."""
    from . import universe as U
    st = step(c, arc_id)
    if not st:
        return False, "Nothing to turn in."
    if st["goal"]["type"].startswith("fight"):
        return False, "Win the fight to move on."
    ok, line = progress(c, arc_id)
    if not ok:
        return False, line
    g = st["goal"]
    if g["type"] == "have":  # from the hold first, then this station's storage
        need = g["qty"]
        take = min(need, c.cargo.get(g["item"], 0))
        if take:
            c.cargo[g["item"]] -= take
            if not c.cargo[g["item"]]:
                del c.cargo[g["item"]]
        if need - take:
            U.store_take(c, c.docked, g["item"], need - take)
    return True, advance(c, arc_id)


def skip(c, arc_id: str) -> tuple[bool, str]:
    """Skip a step marked "skip": true (something not everyone can do yet). Its unlocks still come; its pay doesn't."""
    st = step(c, arc_id)
    if not st or not st.get("skip"):
        return False, "This step can't be skipped."
    unlocks = st.get("reward", {}).get("unlock", [])
    if unlocks:
        pay(c, {"unlock": unlocks})
    return True, advance(c, arc_id, paid=False)


def advance(c, arc_id: str, paid: bool = True) -> str:
    """Pay the current step and move to the next (or finish). Returns what happened."""
    c.flags["quest_focus"] = arc_id
    arc, s = ARCS[arc_id], state(c, arc_id)
    st = arc["steps"][s["step"]]
    lines = [f"✅ **{st['title']}**" + (f": {pay(c, st.get('reward', {}))}" if st.get("reward") and paid
                                        else " (skipped)" if not paid else "")]
    s["step"] += 1
    if s["step"] >= len(arc["steps"]):
        s["done"] = True
        s.pop("base", None)
        lines.append(f"🏆 **{arc['name']} complete!** {pay(c, arc.get('reward', {}), arc['id'])}")
        if arc.get("outro"):
            lines.append(f"> {arc['outro']}")
    else:
        _begin_step(c, arc_id)
        nxt = arc["steps"][s["step"]]
        lines.append(f"📖 **Next ({s['step'] + 1}/{len(arc['steps'])}): {nxt['title']}**")
        lines.append(f"> {nxt['text']}")
        lines.append(f"🎯 {directions(c, arc_id)}")
    return "\n".join(lines)


AUTO = ("dock", "visit", "practice", "rank", "try")  # goals that finish themselves: no button to press


def auto(c) -> str | None:
    """Move on every story step that's done and needs no button (you reached the place, did the work). Called each
    time your menu loads, so arriving in the right system is enough. Returns what happened, or None."""
    out = []
    for arc_id in active(c):
        for _ in range(len(ARCS[arc_id]["steps"])):
            st = step(c, arc_id)
            if not st or st["goal"]["type"] not in AUTO or not progress(c, arc_id)[0]:
                break
            out.append(f"📖 **{ARCS[arc_id]['name']}**\n" + advance(c, arc_id))
    return "\n\n".join(out) or None


def directions(c, arc_id: str) -> str:
    """The current goal and how to get there from where you are: which gate, how many jumps, which button."""
    from . import universe as U
    st = step(c, arc_id)
    if not st:
        return ""
    g = st["goal"]
    ready, line = progress(c, arc_id)
    if g["type"] == "talk":
        return "Press ➡️ **Continue** on the 📖 Story page to read on."
    if ready and g["type"] == "have":
        return line + " Press ✅ **Turn in** on the 📖 Story page."
    system = g.get("system") or (STATIONS[g["station"]]["system"] if g.get("station") else None)
    if system and system != c.location and c.location in SYSTEMS:
        path = U.route(c.location, system)
        if path:
            n = len(path)
            line += (f" It's **{n} jump{'s' if n != 1 else ''}** away: take the **{SYSTEMS[path[0]]['name']} gate** "
                     "(marked 📖), or press 🚀 **Fly there** on the 📖 Story page.")
    elif system == c.location:
        if g["type"] == "fight_ship":
            line += " You're in the right system: it's in your warp list, marked 📖."
        elif g["type"] in ("dock", "fight_foot", "have") and c.docked != g["station"]:
            line += f" You're in the right system: warp to **{STATIONS[g['station']]['name']}** and dock."
    return line


def current(c) -> str | None:
    """The story you're working on: the one you last opened or moved on, else the first active one."""
    act = active(c)
    last = c.flags.get("quest_focus")
    return last if last in act else (act[0] if act else None)


def button_label(c, arc_id: str) -> str:
    s = state(c, arc_id)
    return f"Story: {ARCS[arc_id]['name']} ({s['step'] + 1}/{len(ARCS[arc_id]['steps'])})"[:80]


def destination(c, arc_id: str) -> str | None:
    """The system the current goal is in, if it's somewhere else you can fly to."""
    from . import universe as U
    g = (step(c, arc_id) or {}).get("goal", {})
    system = g.get("system") or (STATIONS[g["station"]]["system"] if g.get("station") else None)
    if system and system != c.location and c.location in SYSTEMS and U.route(c.location, system):
        return system
    return None


def fly_target(c, arc_id: str) -> tuple[str, str] | None:
    """Where 🚀 Fly there should take you for this arc: (travel arg, place name). A station is "st:<id>" (the
    autopilot docks there); a system with no station is just its id. None when you're already there."""
    from . import universe as U
    s = state(c, arc_id)
    if s and s.get("done"):
        return None
    if s:
        g = (step(c, arc_id) or {}).get("goal", {})
        sid = g.get("station")
    else:
        sid = (ARCS[arc_id].get("giver") or {}).get("station")
    if sid in STATIONS:
        if c.docked == sid or c.location not in SYSTEMS:
            return None
        if STATIONS[sid]["system"] != c.location and not U.route(c.location, STATIONS[sid]["system"]):
            return None
        return f"st:{sid}", STATIONS[sid]["name"]
    dest = destination(c, arc_id) if s else None
    return (dest, SYSTEMS[dest]["name"]) if dest else None


def gates_toward(c) -> dict[str, str]:
    """{gate system id: arc name} for story goals in other systems (the space screen marks those gates)."""
    from . import universe as U
    out = {}
    if c.location not in SYSTEMS:
        return out
    for arc_id in active(c):
        g = (step(c, arc_id) or {}).get("goal", {})
        system = g.get("system") or (STATIONS[g["station"]]["system"] if g.get("station") else None)
        if system and system != c.location:
            path = U.route(c.location, system)
            if path:
                out.setdefault(path[0], ARCS[arc_id]["name"])
    return out


def banner(c, limit: int = 2) -> list[str]:
    """A line per active arc for the station and space screens: where it's at and where to go."""
    act = active(c)
    first = current(c)
    order = ([first] if first else []) + [a for a in act if a != first]
    return [f"📖 **{ARCS[a]['name']}** ({state(c, a)['step'] + 1}/{len(ARCS[a]['steps'])}) · "
            f"**{step(c, a)['title']}**: {directions(c, a)}" for a in order[:limit]]


def pay(c, r: dict, arc_id: str | None = None) -> str:
    """Hand out a reward. Returns a short line."""
    from . import universe as U
    parts = []
    if r.get("sp"):
        c.gain_sp(r["sp"])
        parts.append(f"+{r['sp']:,} SP")
    if r.get("lp"):
        c.gain_lp(r["lp"])
        parts.append(f"+{r['lp']:,} LP")
    if r.get("pp"):
        c.pp += r["pp"]
        from . import crew
        crew.earn(c, r["pp"])
        parts.append(f"+{r['pp']:,} PP")
    if r.get("cr"):
        c.gold += r["cr"]
        parts.append(f"+{r['cr']:,} Cr")
    for f, v in r.get("standing", {}).items():
        parts += U.work_for(c, f, v)
    home = c.docked or (c.clone or {}).get("station")
    for item, n in r.get("items", {}).items():
        aboard = 0 if c.docked else U.add_cargo(c, item, n)
        if n - aboard and home:
            U.store_add(c, home, item, n - aboard)
        parts.append(f"{n:,} {COMMODITIES[item]['name']}")
    for bp in r.get("blueprints", []):
        parts.append(U.grant_blueprint(c, (bp, "bpc", 5), shout=False).strip())
    if r.get("ship"):
        hull = f"q_{arc_id}" if f"q_{arc_id}" in HULLS else r["ship"]  # an arc's end reward: its unique ship
        ship = U.new_ship(hull, r.get("ship_name"))
        ship["at"] = home
        c.ships.append(ship)
        where = STATIONS[home]["name"] if home in STATIONS else "your clone station"
        parts.append(f"🚀 a **{ship['name']}** ({HULLS[hull]['class']}), parked at {where}")
        if HULLS[hull].get("quest"):
            parts.append("🔓 it's now for sale at shipyards, if you ever lose it")
    if r.get("sidekick") or r.get("crew"):  # 🧑‍🤝‍🧑 someone joins you on foot, free
        from . import crew as CREW
        sk = r.get("sidekick") or "auto"
        sk = sk if isinstance(sk, dict) else {"cls": sk}
        cls = CREW.COMPLEMENT.get(c.cls) if sk.get("cls") in (None, "auto") else sk["cls"]
        ok, msg = CREW.recruit_sidekick(c, cls, name=sk.get("name"))
        parts.append(msg if ok else f"🧑‍🤝‍🧑 {msg}")
    for spec in r.get("shipcrew", []):  # 🛸 specialists join your ship crew
        from . import crew as CREW
        spec = spec if isinstance(spec, dict) else {"role": spec}
        ok, msg = CREW.recruit_crew(c, spec.get("role"), name=spec.get("name"), rank=spec.get("rank", 1))
        parts.append(msg if ok else f"🛸 {msg}")
    if r.get("unlock"):  # 🔓 menu buttons this pilot can now see (see game/unlocks.py)
        from . import unlocks as UL
        got = c.flags.setdefault("unlocked", [])
        new = [f for f in r["unlock"] if f not in got]
        got += new
        if new:
            parts.append("🔓 **New:** " + ", ".join(UL.FEATURES[f][1] + UL.WHERE.get(f, "") for f in new))
    if r.get("title"):
        titles = c.flags.setdefault("titles", [])
        if r["title"] not in titles:
            titles.append(r["title"])
        parts.append(f"🎖️ the title **{r['title']}**")
    return " · ".join(parts)


# ---------------------------------------------------------------- fights
def _site(c, arc_id: str, st: dict) -> dict:
    g = st["goal"]
    base = {"quest": arc_id, "quest_step": state(c, arc_id)["step"], "name": f"📖 {g['name']}",
            "level": fight_level(c, g), "pay": SITE_PAY, "kind": "combat"}
    if g.get("boss"):
        base["boss"] = g["boss"]
        base["escort_from"] = 99  # no squad-sized escorts (they made trios lose fights duos won)...
        base["guards"] = g.get("guards", 1)  # ...just its guards, each sized for one pilot
    if g.get("toughness"):  # a finale can hit harder than its level alone
        base["toughness"] = g["toughness"]
    if g["type"] == "fight_ship":
        base.update(id=f"quest:{arc_id}:{base['quest_step']}")
        if g.get("pool"):
            base["ship_pool"] = g["pool"]
        return base
    return dict(base, id=f"questfoot:{arc_id}:{base['quest_step']}", foot=True, station=g["station"],
                enemies=g["enemies"])


def sites_here(c) -> list[dict]:
    """Your quest fights in space in this system (only you see them; your party can join you)."""
    out = []
    for arc_id in active(c):
        st = step(c, arc_id)
        if st and st["goal"]["type"] == "fight_ship" and st["goal"]["system"] == c.location:
            out.append(_site(c, arc_id, st))
    return out


def foot_site(c, arc_id: str) -> tuple[dict | None, str]:
    """The on-foot fight for this arc's current step, if you're where it happens."""
    st = step(c, arc_id)
    if not st or st["goal"]["type"] != "fight_foot":
        return None, "There's no fight on foot in this step."
    if c.docked != st["goal"]["station"]:
        return None, f"Dock at **{STATIONS[st['goal']['station']]['name']}** first."
    return _site(c, arc_id, st), ""


def fight_won(c, site: dict) -> str:
    """A quest fight was won: if it's still this pilot's step, pay it and move on."""
    arc_id = site.get("quest")
    s = state(c, arc_id) if arc_id else None
    if not s or s.get("done") or s["step"] != site.get("quest_step"):
        return ""
    return advance(c, arc_id)


def ready(c) -> list[str]:
    """Arcs whose current step can be turned in now (for a reminder on the station screen)."""
    return [a for a in active(c) if progress(c, a)[0]]


# ---------------------------------------------------------------- checks (used by the tests)
def problems() -> list[str]:
    """Every broken reference in the quest data."""
    from .professions import PROF_INFO
    enemies = {e["id"]: e for e in ENEMIES}
    out = []
    for aid, arc in ARCS.items():
        if arc.get("group") not in dict(GROUPS):
            out.append(f"{aid}: group")
        if arc.get("giver", {}).get("station") not in STATIONS or not arc["giver"].get("name"):
            out.append(f"{aid}: giver needs a name and a real station")
        after = arc.get("unlock", {}).get("after")
        if after and after != "juno" and after not in ARCS:
            out.append(f"{aid}: unlock after {after}")
        for f in arc.get("unlock", {}).get("standing", {}):
            if f not in FACTIONS:
                out.append(f"{aid}: faction {f}")
        for i, st in enumerate(arc["steps"]):
            g, where = st["goal"], f"{aid} step {i + 1}"
            if g["type"] not in GOALS:
                out.append(f"{where}: goal {g['type']}")
            if "station" in g and g["station"] not in STATIONS:
                out.append(f"{where}: station {g['station']}")
            if "system" in g and g["system"] not in SYSTEMS:
                out.append(f"{where}: system {g['system']}")
            if "prof" in g and g["prof"] not in PROF_INFO:
                out.append(f"{where}: prof {g['prof']}")
            if "item" in g and g["item"] not in COMMODITIES:
                out.append(f"{where}: item {g['item']}")
            if g["type"] == "try" and g.get("what") not in TRIES:
                out.append(f"{where}: try {g.get('what')}")
            from .unlocks import FEATURES
            for f in st.get("reward", {}).get("unlock", []):
                if f not in FEATURES:
                    out.append(f"{where}: unlock {f}")
            for e in g.get("enemies", []) + g.get("pool", []) + ([g["boss"]] if g.get("boss") else []):
                if e not in enemies:
                    out.append(f"{where}: enemy {e}")
            if g["type"] == "fight_foot" and (not g.get("enemies") or any(enemies[e].get("ship") for e in
                                                                           g["enemies"] if e in enemies)):
                out.append(f"{where}: foot fights need foot enemies")
            if g["type"] == "fight_ship" and any(not enemies[e].get("ship") for e in g.get("pool", [])
                                                 if e in enemies):
                out.append(f"{where}: ship fights need ship enemies")
            if g["type"] == "fight_ship" and g.get("boss") and not enemies.get(g["boss"], {}).get("ship"):
                out.append(f"{where}: ship boss must be a ship")
            if g["type"] == "fight_foot" and g.get("boss") and enemies.get(g["boss"], {}).get("ship"):
                out.append(f"{where}: foot boss must be on foot")
            for r in (st.get("reward", {}), arc.get("reward", {}) if i == 0 else {}):
                for item in r.get("items", {}):
                    if item not in COMMODITIES:
                        out.append(f"{where}: reward item {item}")
                for bp in r.get("blueprints", []):
                    if bp not in BLUEPRINTS:
                        out.append(f"{where}: reward blueprint {bp}")
                if r.get("ship") and r["ship"] not in HULLS:
                    out.append(f"{where}: reward ship {r['ship']}")
                for f in r.get("standing", {}):
                    if f not in FACTIONS:
                        out.append(f"{where}: reward faction {f}")
        if not 10 <= len(arc["steps"]) <= 15:
            out.append(f"{aid}: {len(arc['steps'])} steps (10-15 wanted)")
    return out
