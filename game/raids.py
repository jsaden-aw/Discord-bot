"""Structure defenses and Sleeper raids.

Defenses: structures have defense slots (Outpost 2, Citadel 5, Fortress 10) and rig slots (1/2/3). You fit:
- 🔫 Sleeper-Grade Battery: weapons. Every volley burns Ember Haze from the structure hangar.
- 🛡️ Shield Generator: shield HP. Boosting the shields burns Hollow Gas.
- 🔋 Capacitor Array: capacitor, which every action draws on.
and rigs (+damage, +shields, +capacitor, -fuel). Gas in the hangar powers it all: no gas, no guns, no shield boosts.

Raids: Sleeper packs roam J-space. Every few days a raid targets each structure (harder in higher classes, bigger
for bigger structures). The owner gets a ping: **a raid hits within 24 hours.** They can fly to the structure and
start the defense whenever they're ready (the 🛡️ raid mini-game: manage shields, weapons and capacitor against the
waves). If nobody starts it by the deadline, the structure defends itself: it only wins with a full defense (every
defense and rig slot filled) and enough gas. A lost fight **reinforces** the structure: its add-ons go offline and the
Sleepers dig in for REINFORCE_HOURS. The owner can fight them off in that time; otherwise the structure is destroyed,
leaving a wreck with part of its hangar and modules (pilots' station storage is moved to safety: see destroy()).

Everything here is plain dicts and functions of time and seeded randomness, so it can be tested without Discord.
"""
import hashlib
import random

from . import jspace as J
from . import pos as P
from .data import COMMODITIES

# ---------------------------------------------------------------- defenses
DEFENSES = {
    "battery": {"name": "Sleeper-Grade Battery", "item": "def_battery", "emoji": "🔫",
                "desc": "+60 damage a volley (burns Ember Haze)"},
    "shield": {"name": "Shield Generator", "item": "def_shield", "emoji": "🛡️",
               "desc": "+1,500 shield HP; boosts restore more (burn Hollow Gas)"},
    "capacitor": {"name": "Capacitor Array", "item": "def_capacitor", "emoji": "🔋",
                  "desc": "+100 capacitor and +20 recharge a turn"},
}
RIGS = {
    "damage": {"name": "Weapon Rig", "item": "rig_struct_damage", "emoji": "🎯", "desc": "+20% weapon damage"},
    "shield": {"name": "Shield Rig", "item": "rig_struct_shield", "emoji": "🧱", "desc": "+20% shields and boosts"},
    "capacitor": {"name": "Capacitor Rig", "item": "rig_struct_cap", "emoji": "⚡", "desc": "+25% capacitor and recharge"},
    "fuel": {"name": "Fuel Rig", "item": "rig_struct_fuel", "emoji": "⛽", "desc": "-25% fuel use"},
}
HULL_HP = {"outpost": 2000, "citadel": 6000, "fortress": 15000}
BASE_CAP, BASE_REGEN = 100, 30
BATTERY_DMG, SHIELD_HP, SHIELD_BOOST = 60, 1500, 500
CAP_PER_ARRAY, REGEN_PER_ARRAY = 100, 25
AMMO, AMMO_GAS = 2, "ember_haze"  # Ember Haze per battery per volley
BOOST_GAS_PER_GEN, BOOST_GAS = 3, "hollow_gas"
CAP_FIRE, CAP_OVERLOAD, CAP_BOOST, CAP_HARDEN = 5, 15, 10, 25  # capacitor per battery / per generator / flat


def defenses(t: dict) -> list[str]:
    return t.get("defenses", [])


def rigs(t: dict) -> list[str]:
    return t.get("rigs", [])


def full_defense(t: dict) -> bool:
    s = P.size(t)
    return len(defenses(t)) >= s["defense"] and len(rigs(t)) >= s["rigs"]


def stats(t: dict) -> dict:
    """What the structure brings to a fight."""
    d = defenses(t)
    r = rigs(t)
    n_bat, n_gen, n_cap = d.count("battery"), d.count("shield"), d.count("capacitor")
    dmg_mult = 1 + 0.2 * r.count("damage")
    sh_mult = 1 + 0.2 * r.count("shield")
    cap_mult = 1 + 0.25 * r.count("capacitor")
    return {"batteries": n_bat, "generators": n_gen,
            "dmg": round(n_bat * BATTERY_DMG * dmg_mult),
            "shield": round(n_gen * SHIELD_HP * sh_mult), "boost": round(n_gen * SHIELD_BOOST * sh_mult),
            "hull": HULL_HP[t.get("size", "outpost")],
            "cap": round((BASE_CAP + n_cap * CAP_PER_ARRAY) * cap_mult),
            "regen": round((BASE_REGEN + n_cap * REGEN_PER_ARRAY) * cap_mult)}


def fuel_mult(t: dict) -> float:
    return 1 - 0.25 * rigs(t).count("fuel")


def fit(c, t: dict, kind: str, key: str) -> tuple[bool, str]:
    """Fit a defense module or a rig from your hold (or this station's hangar)."""
    table, slots, field = ((DEFENSES, P.size(t)["defense"], "defenses") if kind == "def"
                           else (RIGS, P.size(t)["rigs"], "rigs"))
    info = table.get(key)
    if not info:
        return False, "No such module."
    if len(t.get(field, [])) >= slots:
        return False, f"All {slots} {'defense' if kind == 'def' else 'rig'} slots are full."
    item = info["item"]
    if c.cargo.get(item, 0) > 0:
        c.cargo[item] -= 1
        if not c.cargo[item]:
            del c.cargo[item]
    elif c.docked and c.stash.get(c.docked, {}).get(item, 0) > 0:
        c.stash[c.docked][item] -= 1
        if not c.stash[c.docked][item]:
            del c.stash[c.docked][item]
    else:
        return False, f"You need a **{COMMODITIES[item]['name']}** in your hold."
    t[field] = t.get(field, []) + [key]
    rig_note = " Rigs are permanent: removing one destroys it." if kind == "rig" else ""
    return True, f"{info['emoji']} Fitted a **{info['name']}**.{rig_note}"


def unfit(t: dict, kind: str, key: str) -> tuple[bool, str]:
    field = "defenses" if kind == "def" else "rigs"
    have = t.get(field, [])
    if key not in have:
        return False, "That isn't fitted."
    have.remove(key)
    t[field] = have
    if kind == "def":
        item = DEFENSES[key]["item"]
        t["hangar"][item] = t["hangar"].get(item, 0) + 1
        return True, f"Removed a **{DEFENSES[key]['name']}**: it's in the structure hangar."
    return True, f"Pulled the **{RIGS[key]['name']}** out. Rigs don't survive that: it's scrap."


# ---------------------------------------------------------------- raids: when, how big
RAID_GAP_DAYS = (2.0, 5.0)  # a new raid is announced this long after the last one ends
WARNING_HOURS = 24
REINFORCE_HOURS = 24
FIRST_RAID_DAYS = 3.0  # grace period after anchoring
CLASS_WAVES = {"1": 3, "2": 3, "3": 3, "4": 3, "5": 3, "6": 3}
CLASS_HP = {"1": 1.0, "2": 1.1, "3": 1.2, "4": 1.25, "5": 1.3, "6": 1.35}  # Sleeper toughness by class
CLASS_DMG = {"1": 1.0, "2": 1.3, "3": 1.6, "4": 2.0, "5": 2.4, "6": 2.8}  # and how hard they hit
RAID_HP = 150  # Sleeper HP per wave, before class and size
RAID_DMG = 100  # Sleeper damage per volley, before class and size
SIZE_HP = {"outpost": 1.0, "citadel": 2.6, "fortress": 4.0}  # bigger structures draw bigger raids
SIZE_DMG = {"outpost": 1.15, "citadel": 2.2, "fortress": 3.4}


def _rng(*key) -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256(":".join(map(str, key)).encode()).digest()[:8], "big"))


def raid_plan(t: dict) -> dict:
    """How strong the coming raid is: waves of Sleepers scaled by wormhole class and structure size."""
    j = J.JSYS[t["system"]]
    size = t.get("size", "outpost")
    return {"waves": CLASS_WAVES.get(j["cls"], 3), "hp": round(RAID_HP * CLASS_HP.get(j["cls"], 1) * SIZE_HP[size]),
            "dmg": round(RAID_DMG * CLASS_DMG.get(j["cls"], 1) * SIZE_DMG[size]), "level": j["level"], "cls": j["cls"]}


def schedule(t: dict, now: float) -> list[str]:
    """Moves a structure's raid clock along. Returns events: "announced", "auto_won", "auto_lost", "destroyed"."""
    r = t.get("raid")
    if r is None:
        t["raid"] = {"state": "quiet", "next": now + FIRST_RAID_DAYS * 86400, "n": 0}
        return []
    events = []
    if r["state"] == "quiet" and now >= r["next"]:
        r.update(state="warned", announced=r["next"], due=r["next"] + WARNING_HOURS * 3600, plan=raid_plan(t))
        events.append("announced")
    if r["state"] == "warned" and now >= r["due"]:
        P.settle(t, max(r["due"], t["updated"]))
        won = auto_defend(t, r["plan"], r["n"])
        if won:
            _quiet(t, r["due"])
            events.append("auto_won")
        else:
            r.update(state="reinforced", until=r["due"] + REINFORCE_HOURS * 3600)
            events.append("auto_lost")
    if r.get("state") == "reinforced" and now >= r["until"]:
        r["state"] = "destroyed"
        events.append("destroyed")
    return events


def _quiet(t: dict, now: float) -> None:
    r = t["raid"]
    n = r.get("n", 0) + 1
    gap = _rng(t.get("id"), n, "gap").uniform(*RAID_GAP_DAYS)
    t["raid"] = {"state": "quiet", "next": now + gap * 86400, "n": n}


def can_start(t: dict) -> bool:
    return t.get("raid", {}).get("state") in ("warned", "reinforced")


def reinforced(t: dict) -> bool:
    return t.get("raid", {}).get("state") == "reinforced"


# ---------------------------------------------------------------- the fight (shared by the mini-game and auto-defense)
ACTIONS = {
    "fire": ("🔫", "Fire batteries", "Full volley. Costs capacitor and Ember Haze."),
    "overload": ("💥", "Overload", "Double damage for triple capacitor. Overheats: no overload next turn."),
    "boost": ("🛡️", "Boost shields", "Restore shields. Costs capacitor and Hollow Gas."),
    "harden": ("🧱", "Harden", "Take half damage this turn. Costs capacitor."),
    "recharge": ("🔋", "Recharge", "Hold fire and recharge capacitor at double speed."),
}
INTENTS = ("volley", "volley", "salvo", "neut")  # what the Sleepers do next; shown a turn ahead
INTENT_TEXT = {"volley": "Sleepers lining up a volley", "salvo": "⚠️ Sleepers charging a HEAVY SALVO (×2.5)",
               "neut": "Sleepers spinning up energy neutralizers (drains capacitor)"}
MAX_TURNS = 30


def new_fight(t: dict, plan: dict, seed) -> dict:
    s = stats(t)
    f = {"seed": str(seed), "turn": 0, "wave": 1, "waves": plan["waves"], "enemy_hp": plan["hp"], "enemy_max": plan["hp"],
         "dmg": plan["dmg"], "shield": s["shield"], "shield_max": s["shield"], "hull": s["hull"], "hull_max": s["hull"],
         "cap": s["cap"], "cap_max": s["cap"], "regen": s["regen"], "heat": 0, "log": [], "over": None}
    f["intent"] = _intent(f)
    return f


def _intent(f: dict) -> str:
    rng = _rng(f["seed"], f["turn"], f["wave"], "intent")
    return rng.choice(INTENTS)


def _gas(t: dict, gas: str) -> int:
    return t["hangar"].get(gas, 0)


def _burn(t: dict, gas: str, n: int) -> None:
    t["hangar"][gas] = t["hangar"].get(gas, 0) - n
    if t["hangar"][gas] <= 0:
        t["hangar"].pop(gas, None)


def step(t: dict, f: dict, action: str) -> dict:
    """One turn: your action, then the Sleepers'. Updates f (and burns gas from t's hangar)."""
    if f["over"]:
        return f
    s = stats(t)
    log = []
    harden = False
    regen = f["regen"]
    if action in ("fire", "overload"):
        if action == "overload" and f["heat"]:
            action = "fire"
            log.append("🌡️ Batteries still overheated: normal volley.")
        mult = 2 if action == "overload" else 1
        cap = (CAP_OVERLOAD if action == "overload" else CAP_FIRE) * s["batteries"]
        ammo = AMMO * s["batteries"]
        if not s["batteries"]:
            log.append("❌ No batteries fitted.")
        elif f["cap"] < cap:
            log.append("❌ Not enough capacitor to fire.")
        elif _gas(t, AMMO_GAS) < ammo:
            log.append("❌ Out of Ember Haze: the batteries are dry.")
        else:
            f["cap"] -= cap
            _burn(t, AMMO_GAS, ammo)
            dmg = s["dmg"] * mult
            f["enemy_hp"] -= dmg
            log.append(f"{'💥' if mult > 1 else '🔫'} Hit the Sleepers for **{dmg:,}**.")
            f["heat"] = 2 if mult > 1 else max(0, f["heat"] - 1)
    elif action == "boost":
        cap, gas = CAP_BOOST * max(1, s["generators"]), BOOST_GAS_PER_GEN * s["generators"]
        if not s["generators"]:
            log.append("❌ No shield generators fitted.")
        elif f["cap"] < cap:
            log.append("❌ Not enough capacitor to boost.")
        elif _gas(t, BOOST_GAS) < gas:
            log.append("❌ Out of Hollow Gas: the shields can't recharge.")
        else:
            f["cap"] -= cap
            _burn(t, BOOST_GAS, gas)
            got = min(s["boost"], f["shield_max"] - f["shield"])
            f["shield"] += got
            log.append(f"🛡️ Shields up **{got:,}**.")
    elif action == "harden":
        if f["cap"] < CAP_HARDEN:
            log.append("❌ Not enough capacitor to harden.")
        else:
            f["cap"] -= CAP_HARDEN
            harden = True
            log.append("🧱 Hardened.")
    elif action == "recharge":
        regen *= 2
        log.append("🔋 Recharging.")
    if action != "overload":
        f["heat"] = max(0, f["heat"] - 1) if action != "fire" else f["heat"]
    # the wave dies?
    if f["enemy_hp"] <= 0:
        if f["wave"] >= f["waves"]:
            f["over"] = "won"
            log.append("🏆 **The last wave breaks off. Raid beaten.**")
            f["log"] = log
            return f
        f["wave"] += 1
        f["enemy_hp"] = f["enemy_max"] = round(f["enemy_max"] * 1.15)
        f["dmg"] = round(f["dmg"] * 1.1)
        log.append(f"🌊 Wave {f['wave'] - 1} down. **Wave {f['wave']}/{f['waves']}** warps in.")
    else:
        intent = f["intent"]
        if intent == "neut":
            drained = min(f["cap"], round(f["cap_max"] * 0.35))
            f["cap"] -= drained
            hit = round(f["dmg"] * 0.5)
            log.append(f"⚡ Neutralizers drain **{drained}** capacitor.")
        else:
            hit = round(f["dmg"] * (2.5 if intent == "salvo" else 1))
        if harden:
            hit //= 2
        to_shield = min(f["shield"], hit)
        f["shield"] -= to_shield
        f["hull"] -= hit - to_shield
        log.append(f"{'☄️' if intent == 'salvo' else '💢'} Sleepers hit for **{hit:,}**"
                   + (f" ({hit - to_shield:,} to the hull)" if hit > to_shield else "") + ".")
        if f["hull"] <= 0:
            f["over"] = "lost"
            f["hull"] = 0
            log.append("💀 **The structure's defenses collapse.**")
    f["cap"] = min(f["cap_max"], f["cap"] + regen)
    f["turn"] += 1
    if not f["over"] and f["turn"] >= MAX_TURNS:
        f["over"] = "lost"
        log.append("⌛ The Sleepers outlast your defenses.")
    f["intent"] = _intent(f)
    f["log"] = log
    return f


def autopilot(t: dict, f: dict) -> str:
    """What the structure does on its own: a sensible, not clever, choice."""
    s = stats(t)
    if f["intent"] == "salvo" and f["cap"] >= CAP_HARDEN and f["shield"] < f["dmg"] * 2.5:
        return "harden"
    if s["generators"] and f["shield"] < f["shield_max"] * 0.4 and f["cap"] >= CAP_BOOST * s["generators"] \
            and _gas(t, BOOST_GAS) >= BOOST_GAS_PER_GEN * s["generators"]:
        return "boost"
    if s["batteries"] and f["cap"] >= CAP_FIRE * s["batteries"] and _gas(t, AMMO_GAS) >= AMMO * s["batteries"]:
        return "fire"
    return "recharge"


def auto_defend(t: dict, plan: dict, n: int) -> bool:
    """The structure defends itself (nobody started the fight). Needs a full defense to have a chance."""
    if not full_defense(t) or not P.online(t):
        return False
    f = t.pop("fight", None) or new_fight(t, plan, f"{t.get('id')}:{n}:auto")  # takes over a fight left open
    while not f["over"]:
        step(t, f, autopilot(t, f))
    return f["over"] == "won"


def finish(t: dict, f: dict, now: float) -> None:
    """After a fight the owner played: a win ends the raid, a loss reinforces (or keeps it reinforced)."""
    r = t["raid"]
    if f["over"] == "won":
        _quiet(t, now)
    elif r["state"] == "warned":
        r.update(state="reinforced", until=now + REINFORCE_HOURS * 3600)
    t.pop("fight", None)


# ---------------------------------------------------------------- losing a structure
WRECK_SHARE = 0.5


def wreck_items(t: dict, rng: random.Random) -> dict:
    """What floats in the wreck: about half of the hangar, and some of the fitted modules and add-ons."""
    items = {}
    for k, n in t["hangar"].items():
        k_n = int(n * rng.uniform(0.3, 0.7))
        if k_n:
            items[k] = k_n
    for key in P.addons(t):
        if rng.random() < WRECK_SHARE:
            item = P.ADDONS[key]["item"]
            items[item] = items.get(item, 0) + 1
    for key in defenses(t):
        if rng.random() < WRECK_SHARE:
            item = DEFENSES[key]["item"]
            items[item] = items.get(item, 0) + 1
    return items


STRUCT_WRECK_HOURS = 48


def destroy(db, t: dict, now: float) -> dict:
    """The Sleepers win: the structure is gone. Its wreck keeps part of the hangar and modules; what pilots stored
    inside is moved to their home stations; anyone docked is thrown into space."""
    wreck = db.add_wreck({"system": t["system"], "name": f"Wreck of {P.name(t)}",
                          "items": wreck_items(t, _rng(t.get("id"), "wreck")),
                          "expires": now + STRUCT_WRECK_HOURS * 3600})
    db.evacuate(P.station_id(t))
    db.delete_tower(t["id"])
    return wreck


def _when(ts: float) -> str:
    return f"<t:{int(ts)}:R> (<t:{int(ts)}:f>)"


def event_text(t: dict, event: str) -> str:
    j = J.JSYS[t["system"]]
    where = f"**{P.name(t)}** ({P.size(t)['name']}) in **{j['name']}** (Class {j['cls']})"
    r = t.get("raid", {})
    if event == "announced":
        plan = r["plan"]
        return (f"⚠️ **Sleeper raid incoming.** {plan['waves']} waves are massing on your {where}. They hit "
                f"{_when(r['due'])}.\nFly there and press 🛡️ **Defend** on the structure whenever you're ready. "
                "If nobody defends it in time it fights alone, and it only holds with **every defense and rig slot "
                "filled** and gas in its hangar (Ember Haze for weapons, Hollow Gas for shields).")
    if event == "auto_won":
        return f"🛡️ Your {where} beat off a Sleeper raid on its own. It burned gas: check its hangar."
    if event == "auto_lost":
        return (f"🚨 Sleepers broke the defenses of your {where}. It's **reinforced**: add-ons and services are "
                f"offline. Get there and win the fight before {_when(r['until'])}, or it's destroyed.")
    return (f"💀 Your {where} was destroyed by Sleepers. Its wreck floats there for {STRUCT_WRECK_HOURS} hours with "
            "part of its hangar and modules. Anything pilots stored inside was moved to their home stations.")


def run_clock(db, now: float) -> list[tuple[int, str]]:
    """Moves every structure's raid clock to now. Returns (owner id, message) pings to send."""
    pings = []
    for t in db.all_towers():
        before = repr(t.get("raid"))
        events = schedule(t, now)
        if "destroyed" in events:
            pings.append((t["owner"], event_text(t, "destroyed")))
            destroy(db, t, now)
            continue
        if repr(t.get("raid")) != before:
            db.save_tower(t)
        pings += [(t["owner"], event_text(t, e)) for e in events]
    return pings
