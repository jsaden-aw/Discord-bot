"""Station services: cloning bay, star map and wormholes, market, mining and refining, industry, hangar and
profession boards. Every screen is private to the player who opened it and redraws in place.
"""
import random
import time

import discord
from discord.ext import commands

from cogs.common import NavButton, NavSelect, action, embed_screen, image_screen, nav_view, show
from game.character import INSURANCE, Character
from game.data import ABILITIES, BLUEPRINTS, COMMODITIES, FACTIONS, HULLS, ITEMS, PARTS, STATIONS, SYSTEMS, WORMHOLE
from game.professions import (MAX_RANK, PROF_INFO, PROF_TREE, SHIP_TREE, next_rank_text, prof, prof_available,
                              prof_price, prof_rank_held, prof_ranks, rank_needed, ship_available, ship_price,
                              ship_rank, ship_ranks, unlock_prof, unlock_ship)
from game.render import render_grid
from game.station_art import render_starmap
from game import security as SEC
from game import universe as U

TEAL = discord.Color.from_rgb(90, 220, 210)
GOLD = discord.Color.from_rgb(255, 200, 110)
VIOLET = discord.Color.from_rgb(190, 150, 255)
BACK = dict(label="Back to station", emoji="⬅️")


RIDING: dict[int, int] = {}  # user id -> the trip id a live transit updater (cogs/menu.ride) is following


def load(bot, user_id: int) -> tuple[Character | None, str | None]:
    """Loads a character and settles anything time-based (a wormhole that collapsed while you were away)."""
    c = bot.db.get(user_id)
    if not c:
        return None, None
    now = time.time()
    from game import freight as FR  # 🚚 freight pays out when you dock where it's going
    from game import missions as MS  # imported here: missions imports a lot
    from game import expeditions as EX  # an expedition you can no longer get back to ends (keeps your haul)
    from game import planets as PL  # 🌍 colonies deliver what they made since last time
    before = {k: v["since"] for k, v in PL.colonies(c).items()} if c.flags.get("colonies") else {}
    notes = [c.flags.pop("notice", None), U.check_collapse(c, now), EX.strand_check(c), PL.settle(c, now)] \
        + U.settle_orders(c, now) + MS.expire(c, now) + FR.settle(c, now)
    delivered = any(PL.colonies(c)[k]["since"] != t for k, t in before.items() if k in PL.colonies(c))
    if c.transit and RIDING.get(user_id) != c.transit["id"]:  # nobody's watching this trip: move it along here
        web = bool(c.transit.get("web"))  # 🌐 a trip set from the website: camps on the way still catch you
        notes.append(U.transit_tick(c, now, camps=web))
        notes.append(U.hold_ambush(c))
    from game import quests as QUESTS  # 📖 story steps you've already done (got there, did the work) move on now
    notes.append(QUESTS.auto(c))
    note = join(*notes)
    if note or delivered:
        bot.db.save(c)
    return c, note


def join(*notes: str | None) -> str | None:
    text = "\n".join(n for n in notes if n)
    return text or None


async def with_char(interaction: discord.Interaction, build):
    """Run build(c, note) for the presser's character, or send them to the title screen."""
    bot = interaction.client
    c, note = load(bot, interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return await show(interaction, lambda: hub_screen(bot, interaction.user))
    await show(interaction, lambda: build(c, note))


def act(interaction: discord.Interaction, fn, screen):
    """Do fn(c) -> (ok, msg), save, then show screen(c, note)."""
    async def run():
        bot = interaction.client
        c, note = load(bot, interaction.user.id)
        if not c:
            return await with_char(interaction, lambda c, n: None)
        ok, msg = fn(c)
        story = None
        if ok:
            from game import quests as QUESTS  # 📖 e.g. this jump or dock was a story step
            story = QUESTS.auto(c)
            bot.db.save(c)
        await show(interaction, lambda: screen(c, join(note, ("✅ " if ok else "❌ ") + msg, story)))
    return run()


def needs_ship(c: Character) -> str | None:
    if not c.flags.get("rustwing"):
        return "🔒 You don't have a ship yet. Talk to 🚀 **Juno** at Port Calder and finish **Juno's Last Run**."
    return None


def ship_line(c: Character) -> str:
    ship = U.active_ship(c)
    if not ship:
        return "No ship."
    h = HULLS[ship["hull"]]
    hull = U.hull_integrity(ship)
    return (f"🛸 **{ship['name']}** ({h['class']}) · {'🔧' if hull < 1 else '🛡️'} hull **{hull:.0%}**"
            + (" ⚠️" if hull < 0.4 else "")
            + (f" · 🔥 module wear **{U.heat(ship)}/{U.MAX_HEAT}**" + (" (burnt out: repair)" if U.heat(ship) >= U.MAX_HEAT
                                                                     else "") if U.heat(ship) else "")
            + f" · cargo **{U.cargo_volume(c):,.0f}/{U.cargo_capacity(c):,} m³** "
            f"· mining ×{U.mining_power(c):.2f} · scan ×{U.scan_strength(c):.2f}")


# ================================================================ cargo: ship holds and station storage
def _stack(item: str, n: int) -> str:
    info = COMMODITIES[item]
    return f"**{info['name']}** ×{n:,} · {info['vol'] * n:,.0f} m³ · ~{round(info['price'] * n):,} Cr"


def cargo_screen(bot, c: Character, note: str | None = None) -> dict:
    """Your ship's hold, your other ships' holds, and what you keep in station storage (here and elsewhere)."""
    lock = needs_ship(c)
    ship = U.active_ship(c)
    lines = [ship_line(c)]
    if ship:
        lines += ["", f"🛸 **Hold · {ship['name']}**"]
        lines += [f"• {_stack(i, n)}" for i, n in sorted(c.cargo.items())] or ["-# Empty."]
    parked = [s for s in c.ships if s is not ship and U.ship_hold(c, s)]
    if parked:
        lines += ["", "🚀 **Your other ships' holds** (switch ships in the 🛸 Hangar to use them)"]
        lines += [f"• {s['name']}: " + ", ".join(f"{n:,} {COMMODITIES[i]['name']}" for i, n in U.ship_hold(c, s).items())
                  for s in parked]
    here = c.stash.get(c.docked or "", {})
    if c.docked:
        lines += ["", f"🏬 **Storage at {STATIONS[c.docked]['name']}**"]
        lines += [f"• {_stack(i, n)}" for i, n in sorted(here.items())] or ["-# Empty."]
    elsewhere = [(sid, items) for sid, items in c.stash.items() if items and sid != c.docked and sid in STATIONS]
    if elsewhere:
        lines += ["", "🗺️ **Stored at other stations** (fly there to load it)"]
        lines += [f"• {STATIONS[sid]['name']} ({SYSTEMS[STATIONS[sid]['system']]['name']}): "
                  + ", ".join(f"{n:,} {COMMODITIES[i]['name']}" for i, n in items.items()) for sid, items in elsewhere]
    lines.append("\n-# Station storage is safe and stays at that station. What's in your hold goes down with your "
                 "ship. Each ship keeps its own hold. Values are base prices: check the 📈 Market for today's.")

    def opts(stock: dict, verb: str):
        return [discord.SelectOption(label=f"{verb} {COMMODITIES[i]['name']} ×{n:,}"[:100], value=i,
                                     description=f"{COMMODITIES[i]['vol'] * n:,.0f} m³"[:100])
                for i, n in sorted(stock.items(), key=lambda kv: -COMMODITIES[kv[0]]["vol"] * kv[1])][:25]
    items: list[discord.ui.Item] = []
    if not lock and c.docked:
        if c.cargo:
            items.append(NavSelect("cg_store", opts(c.cargo, "Store"), placeholder="Store a stack at this station…", row=0))
        if here:
            items.append(NavSelect("cg_load", opts(here, "Load"), placeholder="Load a stack into your ship…", row=1))
        items += [NavButton("cg_store", "all", label="Store everything", emoji="🏬", row=2, disabled=not c.cargo),
                  NavButton("cg_load", "all", label="Load everything", emoji="📦", row=2, disabled=not here)]
    elif not lock and c.cargo and not c.transit:
        items.append(NavSelect("cg_jet", opts(c.cargo, "Jettison"), placeholder="Jettison a stack (it's gone)…", row=0))
    items += [NavButton("hangar", label="Hangar", emoji="🛸", row=2),
              NavButton("hub", label="Back", emoji="⬅️", row=2)]
    return embed_screen("📦 Cargo", "\n".join(lines), nav_view(*items), join(lock, note), TEAL)


@action("cargo")
async def _cargo(interaction, arg):
    bot = interaction.client
    await with_char(interaction, lambda c, n: cargo_screen(bot, c, n))


def _cargo_move(fn):
    async def run(interaction, arg):
        bot = interaction.client
        item = None if arg in ("", "all") else arg
        if item is not None and item not in COMMODITIES:
            item = "?"
        await act(interaction, lambda c: fn(c, item) if item != "?" else (False, "Unknown item."),
                  lambda c, n: cargo_screen(bot, c, n))
    return run


action("cg_store")(_cargo_move(U.store_cargo))
action("cg_load")(_cargo_move(U.load_cargo))
action("cg_jet")(_cargo_move(lambda c, item: U.jettison(c, item) if item else (False, "Pick a stack.")))


# ================================================================ cloning bay
def insurance_price(c: Character, cost: int) -> int:
    st = U.station(c)
    if st and st["owner"] == "concord" and U.good_standing(c, "concord"):
        return cost // 2  # the Concord looks after its friends
    return cost


def clone_screen(c: Character, note: str | None = None) -> dict:
    here = U.has_service(c, "clone")
    cl = c.clone
    clone_where = (f"your tower's clone bay ({cl['pos']['system']})" if cl.get("pos") else
                   (STATIONS.get(cl.get("station")) or STATIONS["port_calder"])["name"])
    lines = [
        f"**{c.name}** · Level **{c.level}** · 🧠 **{c.sp:,} SP** unspent",
        f"🧬 Your clone waits at **{clone_where}**.",
        (f"🛡️ Insured for **{c.insured:,} SP**." if c.insured else "🛡️ **No insurance.**")
        + (f" ⚠️ **{c.at_risk():,} SP** would be lost if you died now." if c.at_risk() else
           " Nothing at risk right now."),
    ]
    body = "\n".join(lines) + (
        "\n\n**How it works**\n"
        "> Your **level** and every node on the 🧠 Skill board are yours for good. Dying only costs **unspent SP**, "
        "so spend it on the board, or insure it.\n"
        "> **Insurance** protects up to a set amount of unspent SP when you die. One death uses it up; buy a bigger "
        "policy any time to replace a smaller one.\n"
        "> **Move your clone here** (free) to wake up at this station when you die.")
    st = U.station(c)
    if st and st["owner"] == "concord" and U.good_standing(c, "concord"):
        body += "\n🔷 Concord friend discount: insurance is half price."
    if not here:
        body += ("\n\n❌ No cloning bay here." + (" The Covenant considers cloning an abomination."
                                                 if (U.station(c) or {}).get("owner") == "covenant" else ""))
        near = U.nearest_clone(c)
        if near:
            body += f"\n🧬 Nearest one: **{near[0]['name']}** in {SYSTEMS[near[0]['system']]['name']} ({_jumps(near[1])})."
    options = [discord.SelectOption(
        label=f"Insure {cover:,} SP · {insurance_price(c, cost):,} Cr"[:100], value=str(i), emoji="🛡️",
        description=("Your current policy" if cover == c.insured else "Smaller than your policy" if cover < c.insured
                     else f"Keeps up to {cover:,} unspent SP when you die (one death)")[:100])
        for i, (cover, cost) in enumerate(INSURANCE)]
    items = []
    if here:
        items.append(NavSelect("insure", options, placeholder="Buy clone insurance…", row=0))
    if not here:
        items.append(NavButton("clone_near", label="Find a cloning bay", emoji="🧭", style=discord.ButtonStyle.success,
                               row=0))
    items += [NavButton("clone_up", label="Move clone here (free)", emoji="🧬", style=discord.ButtonStyle.primary,
                        disabled=not here or (cl.get("station") == c.docked and not cl.get("pos")), row=1),
              NavButton("grid", label="Skill board", emoji="🧠", row=1),
              NavButton("hub", **BACK, row=1)]
    return embed_screen("🧬 Halcyon Biotech · Cloning Bay", body, nav_view(*items), note, VIOLET)


@action("clone")
async def _clone(interaction, arg):
    await with_char(interaction, clone_screen)


def _jumps(path: list[str]) -> str:
    return "this system" if not path else f"{len(path)} jump{'s' if len(path) != 1 else ''}"


def clone_finder_screen(c: Character, note: str | None = None) -> dict:
    """Every cloning bay, nearest first, with a button to set course for the closest."""
    cl = c.clone
    where = (f"your tower's clone bay ({cl['pos']['system']})" if cl.get("pos") else
             (STATIONS.get(cl.get("station")) or STATIONS["port_calder"])["name"])
    lines = [f"🧬 Your clone waits at **{where}**. Move it (free) at any cloning bay to wake up there when you die.",
             "-# Cloning bays are marked 🧬 on the 🌌 Star map and in station lists. The Ashen Covenant has none.", ""]
    items: list[discord.ui.Item] = []
    if U.in_wormhole(c):
        lines.append("🌀 There are no cloning bays in wormhole space, except a **Clone Bay** add-on on your own "
                     "structure. Find a way back to known space first.")
    else:
        bays = []
        for st in U.clone_bays():
            path = [] if st["system"] == c.location else U.route(c.location, st["system"])
            if path is not None:
                bays.append((len(path), st, path))
        bays.sort(key=lambda b: (b[0], b[1]["name"]))
        for n, st, path in bays[:10]:
            sec = SYSTEMS[st["system"]]["sec"]
            mark = "🟢" if sec >= 0.5 else "🟠" if sec > 0 else "🔴"
            lines.append(f"{mark} **{st['name']}** · {SYSTEMS[st['system']]['name']} · {_jumps(path)}"
                         + (f" · {U.fmt_duration(U.route_seconds(c, path))}" if path else "")
                         + (" · 🧬 **your clone**" if st["id"] == cl.get("station") and not cl.get("pos") else ""))
        if len(bays) > 10:
            lines.append(f"-# …and {len(bays) - 10} more further out.")
        if bays:
            n, st, path = bays[0]
            if c.docked == st["id"]:
                items.append(NavButton("clone", label="Open the cloning bay here", emoji="🧬",
                                       style=discord.ButtonStyle.success, row=0))
            elif path and not needs_ship(c):
                items.append(NavButton("travel", st["system"], label=f"Set course: {st['name']}"[:80], emoji="🚀",
                                       style=discord.ButtonStyle.success, row=0))
            elif not path:
                lines.append(f"\n📍 **{st['name']}** is in this system: warp to it and dock.")
    items += [NavButton("map", label="Star map", emoji="🌌", row=1), NavButton("hub", row=1, **BACK)]
    return embed_screen("🧬 Find a cloning bay", "\n".join(lines), nav_view(*items), note, VIOLET)


@action("clone_near")
async def _clone_near(interaction, arg):
    await with_char(interaction, clone_finder_screen)


@action("insure")
async def _insure(interaction, arg):
    def fn(c):
        if not U.has_service(c, "clone"):
            return False, "There's no cloning bay here."
        if not arg.isdigit() or int(arg) >= len(INSURANCE):
            return False, "Pick a policy."
        cover, cost = INSURANCE[int(arg)]
        return c.buy_insurance(cover, insurance_price(c, cost))
    await act(interaction, fn, clone_screen)


@action("clone_up")
async def _clone_up(interaction, arg):
    def fn(c):
        if not U.has_service(c, "clone"):
            return False, "There's no cloning bay here."
        return c.move_clone(c.docked)
    await act(interaction, fn, clone_screen)


# ================================================================ star map, travel and wormholes
def map_screen(bot, c: Character, note: str | None = None, sel: str | None = None) -> dict:
    from game import jspace as J
    now = time.time()
    lock = needs_ship(c)
    inside = U.in_wormhole(c)
    known = J.known(c, now)
    here = c.location
    path = U.route(here, sel) if sel in SYSTEMS and not inside else None
    control = {sid: U.controller(bot.db.influence(sid)) for sid in SYSTEMS}
    items: list[discord.ui.Item] = []
    if not lock and not inside:
        opts = []
        for sid, s in SYSTEMS.items():
            if sid == here:
                continue
            r = U.route(here, sid) or []
            opts.append(discord.SelectOption(
                label=(f"{s['name']} · {len(r)} jump{'s' if len(r) != 1 else ''} · "
                       f"{U.fmt_duration(U.route_seconds(c, r))} · {U.jump_cost(c) * len(r)} Cr"),
                value=sid, description=(f"sec {s['sec']:.1f} · {U.owner_name(control[sid]).split(' ', 1)[-1]} space · "
                                        + {"home": "🏠 friendly · ", "hostile": "⚠️ hostile · "}.get(U.territory(c, sid), "")
                                        + ", ".join(st['name'] + (" 🧬" if "clone" in st.get("services", []) else "")
                                                    for st in s['stations']))[:100],
                emoji="🟢" if s["sec"] >= 0.5 else "🟠" if s["sec"] > 0 else "🔴"))
        opts.sort(key=lambda o: len(U.route(here, o.value) or []))  # nearest first; Discord shows at most 25
        items.append(NavSelect("travel", opts[:25], placeholder="Set destination and jump…", row=0))
        stops = []  # 🛰️ or pick a station: jump, warp to it and dock
        for st in STATIONS.values():
            if st.get("pos_id") or st["id"] == c.docked or st["system"] not in SYSTEMS:
                continue
            r = U.route(here, st["system"]) or []
            if st["system"] != here and not r:
                continue
            s = SYSTEMS[st["system"]]
            stops.append((len(r), discord.SelectOption(
                label=f"{st['name']} · {SYSTEMS[st['system']]['name']}"[:100], value=f"st:{st['id']}",
                description=(("in this system" if not r else f"{len(r)} jump{'s' if len(r) != 1 else ''} · "
                              f"{U.fmt_duration(U.route_seconds(c, r))}") + f" · sec {s['sec']:.1f}"
                             + (" · 🧬 clone bay" if "clone" in st.get("services", []) else ""))[:100],
                emoji="🟢" if s["sec"] >= 0.5 else "🟠" if s["sec"] > 0 else "🔴")))
        stops.sort(key=lambda t: (t[0], t[1].label))
        if stops:
            items.append(NavSelect("travel_st", [o for _, o in stops[:25]], placeholder="…or fly to a station and dock",
                                   row=1))
    if not lock:
        items.append(NavButton("scan", label=f"Launch probe ({J.probes(c)} left)", emoji="📡",
                               style=discord.ButtonStyle.primary, row=2, disabled=not J.probes(c) or bool(c.docked)))
    if not inside:
        items.append(NavButton("clone_near", label="Cloning bays", emoji="🧬", row=2))
    items.append(NavButton("web", "map", label="Open in browser", emoji="🌐", row=2))
    items.append(NavButton("hub", row=2, **BACK))
    s = U.system(c)
    exits = "\n".join(f"🌀 To {J.label(w['to'])} · collapses <t:{int(w['end'])}:R>" + (" ⚠️ end of life" if J.eol(w, now) else "")
                      for w in known)
    if inside:
        text = (f"🌀 **{s['name']}**, Class {s['wh_class']} wormhole space. No gates, no map, no local. Sleepers around "
                f"level {s['level']}; contracts here pay ×{U.WORMHOLE_REWARD:g}. Gas clouds and moons hold what known "
                f"space doesn't have.\n" + (f"**Your bookmarks here:**\n{exits}" if exits else
                                           "⚠️ You know no way out. Launch probes to find one."))
        if J.stranded(c, now):
            text += "\n🆘 No probes either: you're stranded. From space, send a distress call or self-destruct."
        hidden = U.hidden_sigs(c, now)
        if hidden:
            text += f"\n📡 {hidden} unresolved signature{'s' if hidden > 1 else ''} in this system."
    else:
        ctl = control.get(here)
        text = (f"📍 **{s['name']}** · sec {s['sec']:.1f} · controlled by {U.owner_name(ctl)}\n"
                f"-# Autopilot drops you at the destination's gate, in space. Jumps cost **{U.jump_cost(c)} Cr** fuel "
                f"each and take 20s to 3 minutes depending on your hull and the gates "
                f"(🚀 warp modules and rigs speed them up{f'; yours: -{U.warp_bonus(c):.0%}' if U.warp_bonus(c) else ''}). 🟢 highsec is safe-ish; 🟠 lowsec and 🔴 nullsec pay more, hit harder and have gate camps. Losing "
                "a ship fight costs your ship. 🧬 marks stations with a cloning bay. ◌ systems have wormholes into the 30 systems of J-space: launch probes "
                "(scanner probes, sold at markets) in space, then warp to what you find.")
        if exits:
            text += f"\n**Wormholes you've found here:**\n{exits}"
        elif U.hidden_sigs(c, now):
            text += f"\n📡 Something is out there: {U.hidden_sigs(c, now)} unresolved signature(s)."
    return image_screen(render_starmap(here if not inside else "teshra", path, len(known), inside, control),
                        nav_view(*items), note=join(lock, note), text=text, filename="starmap.png")


@action("map")
async def _map(interaction, arg):
    bot = interaction.client
    await with_char(interaction, lambda c, n: map_screen(bot, c, n))


@action("travel_st")
async def _travel_station(interaction, arg):
    await _travel(interaction, arg if arg.startswith("st:") else "st:" + arg)


@action("travel")
@action("assets_fly")  # the 📋 All my stuff dropdown
@action("freight_fly")  # the 🚚 Freight dropdown
async def _travel(interaction, arg):
    from cogs.minigames import resolve  # imported here to avoid a circular import
    bot = interaction.client
    c, note = load(bot, interaction.user.id)
    if not c:
        return await with_char(interaction, lambda c, n: None)
    from cogs.menu import SQUAD_HOLD, in_squad  # imported here to avoid a circular import
    if in_squad(bot, interaction.user.id):
        return await show(interaction, lambda: map_screen(bot, c, join(note, "❌ " + SQUAD_HOLD)))
    if arg.startswith("st:"):  # 🛰️ a station: jump there, warp to it and dock
        from cogs.minigames import extras  # imported here to avoid a circular import
        ok, msg = U.fly_to_station(c, arg[3:], time.time(), random.Random(), **extras(bot, c))
        dest = (STATIONS.get(arg[3:]) or {}).get("system", "")
    else:
        ok, msg = U.travel(c, arg, time.time(), random.Random())
        dest = arg
    if not ok:
        return await show(interaction, lambda: map_screen(bot, c, join(note, "❌ " + msg)))
    if c.transit and c.transit.get("kind") != "warp":  # party members who were with you follow you
        from cogs.party import follow_leader  # imported here to avoid a circular import
        msg = join(msg, *follow_leader(bot, c, dest, time.time()))
    await resolve(interaction, c, join(note, msg))  # shows the in-transit screen
    from cogs.menu import start_ride  # imported here to avoid a circular import
    start_ride(bot, interaction, c)


@action("scan")
async def _scan(interaction, arg):
    bot = interaction.client

    def fn(c):
        found, msg = U.scan(c, time.time(), random.Random())
        return found != [] or msg.startswith("📡"), msg
    await act(interaction, fn, lambda c, n: map_screen(bot, c, n))


@action("wh_enter")
async def _wh_enter(interaction, arg):
    bot = interaction.client
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    await act(interaction, lambda c: U.enter_wormhole(c, arg, time.time()),
              lambda c, n: hub_screen(bot, interaction.user, n))


# ================================================================ market
# ================================================================ mining and refining
def mining_screen(c: Character, note: str | None = None) -> dict:
    lock = needs_ship(c)
    s = U.system(c)
    now = time.time()
    lines = [ship_line(c), ""]
    at = U.here(c, now) if not c.docked else None
    belts = [x for x in U.sites(c, now) if x["kind"] in ("belt", "ore")]
    if belts:
        lines.append("**Belts in this system** (warp to one from space to mine it)")
        for x in belts:
            ore = x["ore"]
            tag = " · ⭐ ×2 yield today" if x["kind"] == "ore" else f" · {U.belt_note(c.location, ore, now)}"
            lock_note = "" if U.licensed(c, ore) else " · 🔒 needs a Mining license node"
            lines.append(f"{'📍' if at and at['id'] == x['id'] else '🪨'} **{x['name']}** · base "
                         f"{COMMODITIES[ore]['price']} Cr/unit{tag}{lock_note}")
    else:
        lines.append("No asteroid belts in this system.")
    if c.docked:
        lines += ["", "🛬 You're docked." + (" The refinery here turns ore into minerals." if U.has_service(c, "refinery")
                                            else " No refinery at this station.")]
    lines += ["", "-# Mining is hands-on: warp to a belt and press **Mine here** to work the rock face. Ore runs in "
                  "veins, gas pockets burn laser cycles, and in low security pirates notice miners who stay too long. "
                  "Every belt holds a set amount of ore a day, shared by everyone: strip it and it regrows at midnight "
                  "UTC (bigger belts in low and null-sec). "
                  "Refine ore (batches of 10) at a station refinery, or sell it raw."]
    items: list[discord.ui.Item] = []
    if not lock and at and at["kind"] in ("belt", "ore"):
        items.append(NavButton("mine_go", label=f"Mine {COMMODITIES[at['ore']]['name']}", emoji="⛏️",
                               style=discord.ButtonStyle.success, row=0, disabled=not U.licensed(c, at["ore"])))
    ores = [o for o, n in c.cargo.items() if n >= 10 and "refine" in COMMODITIES.get(o, {})]
    if ores and U.has_service(c, "refinery"):
        items.append(NavSelect("refine", [discord.SelectOption(
            label=f"Refine {c.cargo[o] // 10 * 10:,} {COMMODITIES[o]['name']}", value=o, emoji="🔥",
            description=" + ".join(f"{n} {COMMODITIES[m]['name']}" for m, n in COMMODITIES[o]["refine"].items())
            + " per 10") for o in ores], placeholder="Refine ore at the station refinery…", row=1))
    items.append(NavButton("hub", row=2, label="Back", emoji="⬅️"))
    return embed_screen(f"⛏️ Mining · {s['name']}", "\n".join(lines), nav_view(*items), join(lock, note), GOLD)


@action("mine")
async def _mine(interaction, arg):
    await with_char(interaction, mining_screen)


@action("refine")
async def _refine(interaction, arg):
    await act(interaction, lambda c: U.refine(c, arg), mining_screen)


# ================================================================ industry
def _mats_text(c: Character, bp_id: str, lvl: int = 0) -> str:
    return ", ".join(f"{n:,} {COMMODITIES[m]['name']}" + ("" if U.mats_on_hand(c, m) >= n else "❗")
                     for m, n in U.job_mats(c, bp_id, lvl).items())


def _station_name(st: str | None) -> str:
    return STATIONS.get(st, {}).get("name", "somewhere")


def _job_line(j: dict) -> str:
    kind = j.get("kind") or ("research" if j.get("research") else "build")
    what = {"build": "🏭 Building", "copy": "📄 Copying", "research": "🔬 Researching", "invent": "🧪 Inventing"}[kind]
    return f"{what} {U.product_name(j['bp'])} at {_station_name(j.get('station'))} · ready <t:{int(j['done_at'])}:R>"


def industry_screen(c: Character, note: str | None = None) -> dict:
    lock = needs_ship(c)
    here = U.has_service(c, "industry")
    science = U.research_jobs(c)
    lines = [f"🏭 Build slots **{len(U.build_jobs(c))}/{U.job_slots(c)}** · 🔬 science slots (copy, research, invent) "
             f"**{len(science)}/{U.research_slots(c)}** · 💰 **{c.gold:,} Cr** · "
             f"🧬 {c.cargo.get('data_cores', 0)} Data Cores aboard"]
    lines += [_job_line(j) for j in c.jobs]
    mine = U.bps_here(c)
    if mine:
        lines += ["", "**Your blueprints** (usable at any industry office)"]
        for b in sorted(mine, key=lambda b: (b["kind"], U.product_name(b["bp"]))):
            bp = BLUEPRINTS[b["bp"]]
            lock_note = " · 🔒 needs an Industry license node" if bp.get("needs") and not U.perk(c, bp["needs"]) else ""
            busy = " · ⏳ busy" if U.bp_busy(c, b["uid"]) else ""
            if b["kind"] == "bpo":
                fee, minutes, runs = U.copy_cost(c, b)
                lines.append(f"{U.bp_label(b)} · copy: {runs} runs, {fee:,} Cr, {minutes:.0f} min{busy}")
            else:
                t2 = " · 🧪 can invent Tech II" if U.t2_of(b["bp"]) else ""
                lines.append(f"{U.bp_label(b)} · {U.job_minutes(c, b['bp'], b['lvl']):.0f} min · fee {U.job_fee(c, bp['fee']):,} Cr · "
                             f"{_mats_text(c, b['bp'], b['lvl'])}{lock_note}{t2}")
    if not c.bps:
        lines += ["", "You don't have any blueprints yet. Buy an original at a station with an industry office."]
    if not here:
        lines += ["", "❌ No industry office here: jobs elsewhere keep running, but you can't start or buy new ones."]
    lines.append("\n-# 📘 **Originals** can't build: **copy** one into a 📄 **copy** with a few runs, then build from the "
                 "copy (each build uses a run). 🔬 Research an original (up to level "
                 f"{U.research_cap(c)}) for {U.RESEARCH_ME:.0%} fewer materials and {U.RESEARCH_TE:.0%} less time a "
                 "level; its copies keep the level. Blueprints are yours anywhere, but materials and products stay "
                 "at a station: materials come from this station's storage and your hold, and finished jobs go into the storage of "
                 "the station they ran at. 🧪 **Invention** turns one run of a Tech I copy plus "
                 f"{U.INVENT_CORES} Data Cores into a chance (about {U.INVENT_BASE:.0%}, more for researched copies) at a "
                 "Tech II copy with a run or two: the only way to get Tech II plans besides rare drops. Building Tech II "
                 "needs Advanced Industry. ❗ = not enough here.")
    items: list[discord.ui.Item] = []
    if here and not lock:
        copies = [b for b in mine if b["kind"] == "bpc"]
        if copies:
            items.append(NavSelect("job_go", [discord.SelectOption(
                label=f"Build: {U.product_name(b['bp'])} ({b['runs']} run{'s' if b['runs'] != 1 else ''} left)"[:100],
                value=str(b["uid"]), emoji="🏭", description=_mats_text(c, b["bp"], b["lvl"])[:100])
                for b in copies][:25], placeholder="Build from a copy…", row=0))
        sci = []
        for b in (b for b in mine if b["kind"] == "bpo" and not U.bp_busy(c, b["uid"])):
            fee, minutes, runs = U.copy_cost(c, b)
            sci.append(discord.SelectOption(label=f"Copy: {U.product_name(b['bp'])}"[:100], value=f"cp.{b['uid']}",
                                            emoji="📄", description=f"{runs} runs · {fee:,} Cr · {minutes:.0f} min"[:100]))
            if b["lvl"] < U.research_cap(c):
                cr, cores, mins = U.research_cost(c, b)
                sci.append(discord.SelectOption(label=f"Research: {U.product_name(b['bp'])} → level {b['lvl'] + 1}"[:100],
                                                value=f"rs.{b['uid']}", emoji="🔬",
                                                description=f"{cr:,} Cr · {cores} Data Cores · {mins:.0f} min"[:100]))
        for b in (b for b in mine if b["kind"] == "bpc" and U.t2_of(b["bp"])):
            t2, fee, cores, mins, chance, runs = U.invent_cost(c, b)
            sci.append(discord.SelectOption(label=f"Invent: {U.product_name(t2)} ({chance:.0%})"[:100],
                                            value=f"iv.{b['uid']}", emoji="🧪",
                                            description=f"1 run of your copy · {fee:,} Cr · {cores} Data Cores · "
                                                        f"{mins:.0f} min · {runs} run{'s' if runs != 1 else ''} if it works"[:100]))
        if sci:
            items.append(NavSelect("sci_go", sci[:25], placeholder="Copy, research or invent…", row=1))

        def offered(b):  # capital plans: only from a faction that counts you as a friend
            made = HULLS.get(BLUEPRINTS[b]["makes"][1]) if BLUEPRINTS[b]["makes"][0] == "hull" else None
            return not (made and made.get("crafted") and not U.good_standing(c, made["faction"]))

        def capital(b):
            return BLUEPRINTS[b]["makes"][0] == "hull" and HULLS[BLUEPRINTS[b]["makes"][1]].get("crafted")
        def big(b):  # high and mid slot modules: the second menu (low slot, rigs and ships: Ship & structure plans)
            kind, pid, _ = BLUEPRINTS[b]["makes"]
            return kind == "part" and U.part_slot(pid) in ("high", "mid")
        sold = [b for b in BLUEPRINTS if offered(b) and not BLUEPRINTS[b].get("invented_from") and not BLUEPRINTS[b].get("drop_only")
                and not structure_plan(b) and BLUEPRINTS[b]["makes"][0] != "hull" and not low_plan(b)]
        shop = [b for b in sold if not big(b)]
        caps = [b for b in sold if big(b)]
        if shop:
            items.append(NavSelect("bp_buy", [discord.SelectOption(
                label=f"Original: {U.product_name(b)} · {BLUEPRINTS[b]['price']:,} Cr"[:100], value=b, emoji="📘",
                description=(("Needs Advanced Industry · " if BLUEPRINTS[b].get("needs") == "bp_tier2" else
                              "Needs Ship Construction · " if BLUEPRINTS[b].get("needs") else "")
                             + f"copies of {U.copy_runs(b)} runs · " + _mats_text(c, b))[:100]) for b in shop][:25],
                placeholder="Buy plans: gear, supplies, goods, charges…", row=2))
        if caps:  # ship modules and rigs
            def about(b):
                pid = BLUEPRINTS[b]["makes"][1]
                return (f"{U.part_slot(pid).title()} {'' if PARTS[pid]['type'] == 'rig' else 'slot '}· copies of "
                        f"{U.copy_runs(b)} runs · " + _mats_text(c, b))
            items.append(NavSelect("cap_buy", [discord.SelectOption(
                label=f"Original: {U.product_name(b)} · {BLUEPRINTS[b]['price']:,} Cr"[:100], value=b,
                emoji=U.SLOT_ICON[U.part_slot(BLUEPRINTS[b]["makes"][1])],
                description=about(b)[:100]) for b in caps][:25],
                placeholder="Buy high and mid slot module plans…", row=3))
        items.append(NavButton("struct_bps", label="Ship & structure plans", emoji="🚀", row=4))
    if c.docked:
        items.append(NavButton("storage", label="Station storage", emoji="📦", row=4))
        items.append(NavButton("exchange", label="Exchange", emoji="🏪", row=4))
    items.append(NavButton("industry", label="Refresh", emoji="🔄", row=4))
    items.append(NavButton("hub", row=4, **BACK))
    return embed_screen("🏭 Industry", "\n".join(lines), nav_view(*items), join(lock, note), discord.Color.from_rgb(150, 200, 255))


async def _industry_open(interaction, extra=None):
    bot = interaction.client
    c, note = load(bot, interaction.user.id)
    if not c:
        return await with_char(interaction, lambda c, n: None)
    done = U.collect_jobs(c, time.time())
    if done:
        bot.db.save(c)
    await show(interaction, lambda: industry_screen(c, join(note, extra, *done)))


@action("industry")
async def _industry(interaction, arg):
    await _industry_open(interaction)


@action("job_go")
async def _job_go(interaction, arg):
    await act(interaction, lambda c: U.start_job(c, arg, time.time()), industry_screen)


@action("sci_go")
@action("rs_go")
async def _sci_go(interaction, arg):
    kind, _, uid = arg.partition(".")
    fn = {"cp": U.start_copy, "iv": U.start_invent}.get(kind, U.start_research)
    await act(interaction, lambda c: fn(c, uid, time.time()), industry_screen)


@action("bp_buy")
@action("cap_buy")
async def _bp_buy(interaction, arg):
    await act(interaction, lambda c: U.buy_blueprint(c, arg), industry_screen)


def structure_plan(b: str) -> bool:
    kind, pid, _ = BLUEPRINTS[b]["makes"]
    return kind == "goods" and COMMODITIES[pid]["cat"] == "structure"


def structure_plans_screen(c: Character, note: str | None = None) -> dict:
    """Plans for wormhole structures: kits, add-ons, defenses and structure rigs. Built in Industry like anything
    else; they need Advanced Industry and wormhole materials."""
    plans = [b for b in BLUEPRINTS if structure_plan(b)]
    mine = {b["bp"] for b in c.bps if b["kind"] == "bpo"}

    def offered(b):  # capital plans: only from a faction that counts you as a friend
        made = HULLS[BLUEPRINTS[b]["makes"][1]]
        return not (made.get("crafted") and not U.good_standing(c, made["faction"]))
    ships = [b for b in BLUEPRINTS if BLUEPRINTS[b]["makes"][0] == "hull" and not BLUEPRINTS[b].get("invented_from") and not BLUEPRINTS[b].get("drop_only")
             and offered(b)]
    lines = ["**🚀 Ship plans:** " + (", ".join(f"{U.product_name(b)}{' ✅' if b in mine else ''}" for b in ships)
                                     or "none for you yet (capital plans need friendly faction standing)"), "",
             "Plans for your own structures in wormhole space. Each is a **📘 original**: copy it, then build from the "
             "copy in 🏭 Industry. All need **Advanced Industry** and wormhole materials (gas, moon materials, Sleeper "
             "salvage).", ""]
    groups = (("🏰 Kits", "kit"), ("🧩 Add-ons", "addon_"), ("🛡️ Defenses", "def_"), ("🔧 Structure rigs", "rig_struct"))
    for title, key in groups:
        got = [b for b in plans if BLUEPRINTS[b]["makes"][1].startswith(key) or
               (key == "kit" and BLUEPRINTS[b]["makes"][1].endswith("_kit"))]
        if got:
            lines.append(f"**{title}:** " + ", ".join(
                f"{U.product_name(b)}{' ✅' if b in mine else ''}" for b in got))
    lines.append(f"\n💰 {c.gold:,} Cr")
    options = [discord.SelectOption(
        label=f"{U.product_name(b)} · {BLUEPRINTS[b]['price']:,} Cr"[:100], value=b, emoji="🏰",
        description=(f"{'You own this · ' if b in mine else ''}{BLUEPRINTS[b]['minutes'] / 60:.1f} h build · "
                     f"fee {U.job_fee(c, BLUEPRINTS[b]['fee']):,} Cr · " + _mats_text(c, b))[:100]) for b in plans]
    items = []
    if not needs_ship(c) and U.has_service(c, "industry"):
        if ships:
            items.append(NavSelect("shp_buy", [discord.SelectOption(
                label=f"Original: {U.product_name(b)} · {BLUEPRINTS[b]['price']:,} Cr"[:100], value=b,
                emoji="👑" if HULLS[BLUEPRINTS[b]["makes"][1]].get("crafted") else "🚀",
                description=(f"{'You own this · ' if b in mine else ''}{HULLS[BLUEPRINTS[b]['makes'][1]]['class']} · "
                             f"{U.job_minutes(c, b) / 60:.1f} h build · fee {U.job_fee(c, BLUEPRINTS[b]['fee']):,} Cr")[:100])
                for b in ships][:25], placeholder="Buy a ship plan…", row=0))
        items.append(NavSelect("st_buy", options[:25], placeholder="Buy a structure plan…", row=1))
        lows = [b for b in BLUEPRINTS if low_plan(b) and not BLUEPRINTS[b].get("invented_from") and not BLUEPRINTS[b].get("drop_only")]
        items.append(NavSelect("low_buy", [discord.SelectOption(
            label=f"Original: {U.product_name(b)} · {BLUEPRINTS[b]['price']:,} Cr"[:100], value=b,
            emoji=U.SLOT_ICON[U.part_slot(BLUEPRINTS[b]["makes"][1])],
            description=(f"{U.part_slot(BLUEPRINTS[b]['makes'][1]).title()} · copies of {U.copy_runs(b)} runs · "
                         + _mats_text(c, b))[:100]) for b in lows][:25], placeholder="Buy low slot module and rig plans…",
            row=2))
    items += [NavButton("industry", label="Industry", emoji="🏭", row=3), NavButton("hub", row=3, **BACK)]
    return embed_screen("🚀 Ship & structure plans", "\n".join(lines), nav_view(*items), note,
                        discord.Color.from_rgb(150, 200, 255))


def low_plan(b: str) -> bool:
    """Low slot module and rig plans: sold on the Ship & structure plans screen."""
    kind, pid, _ = BLUEPRINTS[b]["makes"]
    return kind == "part" and U.part_slot(pid) in ("low", "rig")


@action("struct_bps")
async def _struct_bps(interaction, arg):
    await with_char(interaction, structure_plans_screen)


@action("st_buy")
async def _st_buy(interaction, arg):
    await act(interaction, lambda c: U.buy_blueprint(c, arg), structure_plans_screen)


@action("shp_buy")
async def _shp_buy(interaction, arg):
    await act(interaction, lambda c: U.buy_blueprint(c, arg), structure_plans_screen)


@action("low_buy")
async def _low_buy(interaction, arg):
    await act(interaction, lambda c: U.buy_blueprint(c, arg), structure_plans_screen)


# ================================================================ station storage
def storage_screen(c: Character, note: str | None = None) -> dict:
    lock = needs_ship(c)
    lines = []
    if not c.docked:
        lines.append("Dock at a station to see what's stored there.")
    else:
        box = c.store.get(c.docked, {})
        parts = [(k, n) for k, n in box.items() if k in PARTS]
        gear = [(k, n) for k, n in box.items() if k in ITEMS]
        parked = [s for s in c.ships if s.get("at") == c.docked]
        goods = c.stash.get(c.docked, {})
        bps = []  # blueprints aren't kept at a station any more: see 🏭 Industry
        lines.append(f"Everything you keep at **{_station_name(c.docked)}**. Things stay at the station where you left "
                     "them, bought them or built them.")
        if parts:
            lines += ["", "🔧 **Ship parts** (fit them in 🛸 Hangar): "
                      + ", ".join(f"{PARTS[k]['name']}" + (f" ×{n}" if n > 1 else "") for k, n in parts)]
        if gear:
            lines += ["", "🎒 **Gear and supplies** (take them into your gear below): "
                      + ", ".join(f"{ITEMS[k]['name']}" + (f" ×{n}" if n > 1 else "") for k, n in gear)]
        if bps:
            lines += ["", "📘 **Blueprints** (use them in 🏭 Industry): " + ", ".join(U.bp_label(b) for b in bps)]
        if parked:
            lines += ["", "🛸 **Parked ships**: " + ", ".join(f"{s['name']} ({HULLS[s['hull']]['class']})" for s in parked)]
        if goods:
            lines += ["", f"📦 **Goods**: {len(goods)} kind{'s' if len(goods) != 1 else ''} in the station hangar "
                          "(move them with 📦 Cargo)"]
        if not (parts or gear or bps or parked or goods):
            lines += ["", "Nothing stored here."]
    places = {}
    for st, box in c.store.items():
        places.setdefault(st, 0)
        places[st] += sum(box.values())
    for s in c.ships:
        if s.get("at"):
            places[s["at"]] = places.get(s["at"], 0) + 1
    others = [(st, n) for st, n in places.items() if st != c.docked and n]
    if others:
        lines += ["", "**Elsewhere:** " + ", ".join(f"{_station_name(st)} ({n} thing{'s' if n != 1 else ''})"
                                                   for st, n in others)]
    items: list[discord.ui.Item] = []
    gear_here = [k for k in c.store.get(c.docked, {}) if k in ITEMS] if c.docked else []
    if gear_here and not lock:
        items.append(NavSelect("take_item", [discord.SelectOption(
            label=f"Take: {ITEMS[k]['name']}"[:100], value=k, emoji="🎒",
            description=ITEMS[k].get("desc", "")[:100] or None) for k in gear_here][:25],
            placeholder="Take gear or supplies into your gear…", row=0))
    items += [NavButton("assets", label="All my stuff (every station)", emoji="📋", row=1),
              NavButton("hangar", label="Hangar", emoji="🛸", row=2),
              NavButton("industry", label="Industry", emoji="🏭", row=2),
              NavButton("exchange", label="Sell on the Exchange", emoji="🏪", row=1),
              NavButton("ptrade", label="Trade with a pilot", emoji="🤝", row=1),
              NavButton("hub", row=2, **BACK)]
    return embed_screen(f"📦 Station storage", "\n".join(lines), nav_view(*items), join(lock, note),
                        discord.Color.from_rgb(170, 160, 140))


@action("storage")
async def _storage(interaction, arg):
    await with_char(interaction, storage_screen)


def _names(d: dict, table: dict) -> str:
    return ", ".join(f"{table[k]['name']}" + (f" ×{n:,}" if n > 1 else "") for k, n in
                     sorted(d.items(), key=lambda kv: -kv[1]))


def assets_screen(c: Character, note: str | None = None) -> dict:
    """📋 Everything you own, at every station, nearest first."""
    ship = U.active_ship(c)
    lines = []
    if ship:
        where = _station_name(c.docked) if c.docked else U.system(c)["name"]
        hold = {k: n for k, n in c.cargo.items() if n > 0 and k in COMMODITIES}
        lines.append(f"🚀 **{ship['name']}** ({HULLS[ship['hull']]['class']}, your ship) at **{where}**"
                     + (f"\n> Hold: {_names(hold, COMMODITIES)}" if hold else " · hold empty"))
    rows = U.assets(c)
    if not rows:
        lines.append("\nNothing stored at any station yet.")
    for p in rows:
        far = "here" if p["station"] == c.docked else f"{p['jumps']} jump{'s' if p['jumps'] != 1 else ''}"
        lines.append(f"\n🛰️ **{p['name']}** · {p['system']} · {far}")
        if p["ships"]:
            lines.append("> 🛸 " + ", ".join(f"{s['name']} ({HULLS[s['hull']]['class']})" for s in p["ships"]))
        if p["goods"]:
            lines.append(f"> 📦 {_names(p['goods'], COMMODITIES)} (≈{p['value']:,} Cr)")
        if p["parts"]:
            lines.append(f"> 🔧 {_names(p['parts'], PARTS)}")
        if p["gear"]:
            lines.append(f"> 🎒 {_names(p['gear'], ITEMS)}")
    text = "\n".join(lines)
    if len(text) > 3900:
        text = text[:3900].rsplit("\n", 1)[0] + "\n\n-# …and more: see 📋 All my stuff on the website for the full list."
    away = [p for p in rows if p["station"] != c.docked]
    items: list[discord.ui.Item] = []
    if away and ship:
        items.append(NavSelect("assets_fly", [discord.SelectOption(
            label=f"Fly to {p['name']}"[:100], value=f"st:{p['station']}", emoji="🚀",
            description=f"{p['system']} · {p['jumps']} jump{'s' if p['jumps'] != 1 else ''} · autopilot docks you there"[:100])
            for p in away][:25], placeholder="🚀 Autopilot to one of these stations…", row=0))
    items += [NavButton("web", "assets", label="Full list (browser)", emoji="🌐", row=1),
              NavButton("auto", label="Sell from afar (AFK)", emoji="🤖", row=1),
              NavButton("hub", row=1, **BACK)]
    return embed_screen("📋 All my stuff", text, nav_view(*items), note, discord.Color.from_rgb(170, 160, 140))


@action("assets")
async def _assets(interaction, arg):
    await with_char(interaction, assets_screen)


@action("take_item")
async def _take_item(interaction, arg):
    await act(interaction, lambda c: U.take_stored(c, arg), storage_screen)


# ================================================================ hangar and fitting
def hangar_screen(c: Character, note: str | None = None) -> dict:
    lock = needs_ship(c)
    ship = U.active_ship(c)
    lines = []
    if ship:
        h = HULLS[ship["hull"]]
        st = U.ship_combat(c)
        moves = ", ".join(ABILITIES[a]["name"] for a in U.ship_abilities(c)) or "none"
        fire, mix, vs = U.weapon_mix(ship)
        fam = {"laser": "🔴 lasers", "gun": "🟡 guns", "missile": "🟢 missiles"}
        weapons = " + ".join(f"{fam[f]} {m:.0%}" for f, m in sorted(mix.items(), key=lambda x: -x[1]))
        used, base = U.slots_used(ship), h["slots"]

        def slot_line(kind: str) -> str:
            have = [PARTS[p]["name"] for p in ship["upgrades"] if U.part_slot(p) == kind]
            return (f"{U.SLOT_ICON[kind]} {kind.title()} {used[kind]}/{base[kind]}: " + (", ".join(have) or "empty"))
        lines += [f"**{ship['name']}** · {h['class']}", f"> {h['desc']}", ship_line(c),
                  f"⚔️ **In space this ship is the fighter** · rated **level {U.ship_level(c)}** (fair fights: "
                  f"missions and sites around that level · your own level and gear only count on foot)"
                  + (f" · 💰 fights pay **×{U.hull_pay(c):g}** in this hull" if U.hull_pay(c) > 1 else ""),
                  f"🔵 Shields **{st['shield']:,}** · 🟠 Armor **{st['armor']:,}** · 🔴 Hull **{st['hull']:,}** · "
                  f"⚡ Capacitor **{st['cap']}** (+{st['cap_regen']}/turn) · ATK **{st['str']:,}** · DEF {st['def']}",
                  f"🔫 Weapons: " + (f"{weapons} · firepower {fire:.0%} of {U.hardpoints(ship['hull'])} hardpoint"
                                    f"{'s' if U.hardpoints(ship['hull']) > 1 else ''} · vs shields ×{vs['s']:.2f}, "
                                    f"armor ×{vs['a']:.2f}, hull ×{vs['h']:.2f}" if fire else "none (no damage in ship fights)"),
                  f"✨ Ship abilities (from what's fitted): {moves}",
                  f"{U.SHIP_STYLES[ship.get('style', 'balanced')][0]} Fight style: "
                  f"{U.SHIP_STYLES[ship.get('style', 'balanced')][1]}",
                  *([f"🏳️ {HULLS[ship['hull']]['faction'].title()} hull: "
                     f"{U.FACTION_SHIP_BONUS[HULLS[ship['hull']]['faction']]['text']}"]
                    if HULLS[ship["hull"]].get("faction") in U.FACTION_SHIP_BONUS else []),
                  *([f"🎖️ Role bonus: {HULLS[ship['hull']]['role_text']}"] if HULLS[ship["hull"]].get("role_text") else []),
                  *([f"⭐ {HULLS[ship['hull']]['class']} (fight level {U.flagship_level(c, ship['hull'])}/"
                     f"{HULLS[ship['hull']]['grow'][1]}): {HULLS[ship['hull']]['signature_text']}"]
                    if HULLS[ship["hull"]].get("flagship") else []),
                  *([f"{HULLS[ship['hull']]['signature_text']} (your rank: "
                     f"{prof(c, HULLS[ship['hull']]['prof'])['level']})"]
                    if HULLS[ship["hull"]].get("prof_perks") else []),
                  slot_line("high"), slot_line("mid"), slot_line("low"),
                  f"🔩 Rigs ({len(ship['rigs'])}/{U.slot_count(c, ship, 'rig')}): "
                  + (", ".join(PARTS[p]["name"] for p in ship["rigs"]) or "none"),
                  f"💠 Charges: " + (", ".join(PARTS[p]["name"] for p in ship.get("charges", []))
                                    or "none (optional: one per weapon family, never runs out)")]
        if U.perk(c, "extra_upgrade"):
            lines.append(f"-# License board: +{int(U.perk(c, 'extra_upgrade'))} flexible slot(s), for a mid or a low module.")
    here = U.ships_here(c)
    if len(c.ships) > 1:
        lines += ["", "**Your ships**"] + [f"{'▶️' if i == c.active_ship else '▫️' if i in here else '🅿️'} {s['name']} "
                                           f"({HULLS[s['hull']]['class']})" + f" · rated Lv {U.ship_level(c, s)}"
                                           + (f" · hull {U.hull_integrity(s):.0%}" if s.get("dmg") else "")
                                           + ("" if i in here else f" · parked at {_station_name(s.get('at'))}")
                                           for i, s in enumerate(c.ships)]
    spare = U.parts_here(c)
    if spare:
        box = c.store[c.docked]
        lines += ["", "**Spare parts stored here:** " + ", ".join(PARTS[p]["name"] + (f" ×{box[p]}" if box[p] > 1 else "")
                                                                for p in spare)]
    lines.append("\n-# Ships and spare parts stay at the station where you leave them. Modules and charges can be swapped any time while docked. Rigs are permanent: pulling one out destroys it. "
                 "Hull damage (fights, gas pockets) stays until you repair it at a station, and you start every "
                 "ship fight with the hull you have.")
    items: list[discord.ui.Item] = []
    if not lock:
        if len(here) > 1:
            items.append(NavSelect("ship_use", [discord.SelectOption(
                label=f"Fly the {c.ships[i]['name']}"[:100], value=str(i),
                emoji="🛸" if U.can_fly(c, c.ships[i]["hull"])[0] else "🔒", default=i == c.active_ship,
                description=f"{HULLS[c.ships[i]['hull']]['class']} · cargo {U.cargo_capacity(c, c.ships[i]):,} m³"[:100])
                for i in here][:25], placeholder="Switch to a ship parked here…", row=0))
        parts = []
        if spare and ship:
            parts += [discord.SelectOption(
                label=f"Fit {PARTS[p]['name']}"[:100], value=f"fit.{p}", emoji=U.SLOT_ICON[U.part_slot(p)],
                description=PARTS[p]["desc"][:100]) for p in spare]
        if ship:
            parts += [discord.SelectOption(
                label=f"Remove {PARTS[p]['name']}" + (" (destroys it)" if PARTS[p]["type"] == "rig" else ""),
                value=f"unfit.{p}", emoji="🗑️" if PARTS[p]["type"] == "rig" else "📤", description=PARTS[p]["desc"][:100])
                for p in dict.fromkeys(ship["upgrades"] + ship["rigs"] + ship.get("charges", []))]
        if parts:
            items.append(NavSelect("part_do", parts[:25], placeholder="Fit or remove a part…", row=1))
        if U.has_service(c, "shipyard"):
            hulls = []
            for k, h in HULLS.items():
                if not (h.get("shipyard") and h.get("price") and U.sold_here(c, k)):
                    continue
                flyable = U.can_fly(c, k)[0] and (not h.get("faction") or U.good_standing(c, h["faction"]))
                hulls.append(discord.SelectOption(label=f"{h['name']} ({h['class']}) · {h['price']:,} Cr"[:100],
                                                  value=f"hull.{k}", emoji="🚀" if flyable else "🔒",
                                                  description=h["desc"][:100]))
            if hulls:
                items.append(NavSelect("hull_buy", hulls[:25], placeholder="Buy a ship…", row=2))
        if U.has_service(c, "shipyard") or U.has_service(c, "outfit"):
            items.append(NavButton("modshop", label="Buy modules", emoji="🛒", style=discord.ButtonStyle.primary, row=3))
        items.append(NavButton("web", "ships", label="Ships in browser", emoji="🌐", row=3))
        if ship:
            icon, _ = U.SHIP_STYLES[ship.get("style", "balanced")]
            items.append(NavButton("ship_style", label=f"Fight style: {ship.get('style', 'balanced').title()}",
                                   emoji=icon, row=3))
    if ship and c.docked and not lock and U.insurance(ship)[0]:
        premium, payout = U.insurance(ship)
        cover = U.insured(ship, time.time())
        lines.append(f"📜 Insurance: " + (f"✅ covered until it's destroyed, then pays **{payout:,} Cr**" if cover else
                                          f"**not insured**. Pay {premium:,} Cr once and it's covered until it's "
                                          f"destroyed, then pays {payout:,} Cr"))
        if not cover:
            items.append(NavButton("ship_insure", label=f"Insure · {premium:,} Cr", emoji="📜", row=4))
    repair = sum(U.repair_cost(c.ships[i], c) for i in here if U.needs_repair(c.ships[i]))
    if repair and c.docked and not lock:
        items.append(NavButton("repair", label=f"Repair all · {repair:,} Cr", emoji="🔧",
                               style=discord.ButtonStyle.success, row=4))
    items += [NavButton("ship_board", label="License board (LP)", emoji="🚀", style=discord.ButtonStyle.primary, row=4)]
    if c.docked:
        items.append(NavButton("storage", label="Storage", emoji="📦", row=4))
    items.append(NavButton("hub", row=4, **BACK))
    return embed_screen("🛸 Hangar", "\n".join(lines) or "Your hangar is empty.", nav_view(*items),
                        join(lock, note), discord.Color.from_rgb(220, 150, 90))


@action("hangar")
async def _hangar(interaction, arg):
    await with_char(interaction, hangar_screen)


@action("repair")
async def _repair(interaction, arg):
    await act(interaction, U.repair_ships, hangar_screen)


@action("ship_insure")
async def _ship_insure(interaction, arg):
    await act(interaction, lambda c: U.insure_ship(c, time.time()), hangar_screen)


def market_tabs(c: Character, current: str, row: int = 4) -> list:
    """The Market's tabs: goods, ship modules, ships and on-foot gear, whichever this station sells."""
    tabs = []
    if U.has_service(c, "market"):
        tabs.append(("market", "Goods", "📦"))
    if U.has_service(c, "shipyard") or U.has_service(c, "outfit"):
        tabs.append(("modshop", "Modules & rigs", "🔧"))
    if U.has_service(c, "shipyard"):
        tabs.append(("shipyard", "Ships", "🚀"))
    if U.has_service(c, "outfit"):
        tabs.append(("shop", "Gear", "🎒"))
    if len(tabs) < 2:
        return []
    return [NavButton(k, label=label, emoji=emoji, row=row,
                      style=discord.ButtonStyle.primary if k == current else discord.ButtonStyle.secondary,
                      disabled=k == current) for k, label, emoji in tabs]


def shipyard_screen(c: Character, note: str | None = None) -> dict:
    """Every ship this shipyard sells. Picking one shows it in full, with a Confirm button."""
    lock = needs_ship(c)
    lines = ["Pick a ship to see its full stats before you buy. It goes into this station's hangar.",
             "🔒 needs a License board node or better faction standing first. Ships not listed are built by "
             "players (🏭 Industry) or bought on the 🏪 Exchange.", ""]
    opts = []
    if U.has_service(c, "shipyard"):
        sold = sorted((k for k, h in HULLS.items() if h.get("shipyard") and h.get("price") and U.sold_here(c, k)),
                      key=lambda k: HULLS[k]["price"])
        for k in sold:
            h = HULLS[k]
            flyable = U.can_fly(c, k)[0] and (not h.get("faction") or U.good_standing(c, h["faction"]))
            lines.append(f"{'🚀' if flyable else '🔒'} **{h['name']}** · {h['class']} · fight level "
                         f"{U.hull_level(k)} · {h['price']:,} Cr")
            opts.append(discord.SelectOption(label=f"{h['name']} ({h['class']}) · {h['price']:,} Cr"[:100],
                                             value=f"hull.{k}", emoji="🚀" if flyable else "🔒",
                                             description=h["desc"][:100]))
    else:
        lines.append("There's no shipyard at this station.")
    lines.append(f"\n💰 {c.gold:,} Cr")
    items: list[discord.ui.Item] = []
    if opts and not lock:
        items.append(NavSelect("hull_buy", opts[:25], placeholder="Look at a ship to buy…", row=0))
    items += [NavButton("web", "ships", label="Compare in browser", emoji="🌐", row=3),
              NavButton("hangar", label="Hangar", emoji="🛸", row=3), NavButton("hub", row=3, **BACK)]
    items += market_tabs(c, "shipyard")
    return embed_screen("🚀 Ships for sale", "\n".join(lines)[:4000], nav_view(*items), join(lock, note),
                        discord.Color.from_rgb(120, 170, 255))


@action("shipyard")
async def _shipyard(interaction, arg):
    await with_char(interaction, shipyard_screen)


def modshop_screen(c: Character, note: str | None = None) -> dict:
    """Ship modules for sale here, a menu for each kind of slot (Discord menus hold 25 options)."""
    def fits(k):
        return not PARTS[k].get("license") or bool(U.perk(c, PARTS[k]["license"]))
    sold = [k for k, p in PARTS.items() if p.get("price") and not p.get("crafted")]
    lines = ["Tech I modules. Tech II ones are built by players (🏭 Industry) or bought on the 🏪 Exchange. "
             "🔒 needs a License board node first.",
             "🔴 **High:** weapons, miners, neutralizers, Nosferatus, remote repairers, drones",
             "🔵 **Mid:** shields, capacitor, propulsion, targeting, electronic warfare, webs",
             "🟠 **Low:** armor, damage and cargo upgrades · 💠 **Charges** (ammo for your weapons)",
             "🔩 **Rigs:** permanent upgrades in your ship's rig slots: shield, armor, hull, capacitor, targeting, "
             "cargo, mining and warp. Advanced rigs are built, not bought.",
             "Bought modules go into this station's storage: fit them from the 🛸 Hangar. Sell spares on the 🏪 Exchange.",
             f"\n💰 {c.gold:,} Cr"]
    groups = (("high", ("high",), "Buy a high slot module…"), ("mid", ("mid",), "Buy a mid slot module…"),
              ("low", ("low", "charge"), "Buy a low slot module or charge…"), ("rig", ("rig",), "Buy a rig…"))
    items: list[discord.ui.Item] = []
    if not needs_ship(c) and (U.has_service(c, "shipyard") or U.has_service(c, "outfit")):
        for row, (key, slots, ph) in enumerate(groups):
            ks = sorted((k for k in sold if U.part_slot(k) in slots), key=lambda k: (not fits(k), PARTS[k]["price"]))
            if ks:
                items.append(NavSelect(f"buy_{key}", [discord.SelectOption(
                    label=f"{PARTS[k]['name']} · {PARTS[k]['price']:,} Cr"[:100], value=f"part.{k}",
                    emoji=("⛏️" if PARTS[k].get("role") == "miner" else U.SLOT_ICON[U.part_slot(k)]) if fits(k) else "🔒",
                    description=PARTS[k]["desc"][:100]) for k in ks][:25], placeholder=ph, row=row))
    tabs = market_tabs(c, "modshop")
    buttons = [NavButton("hangar", label="Hangar", emoji="🛸", row=4), NavButton("hub", row=4, **BACK)]
    items += tabs + buttons[-(5 - len(tabs)):]  # one row of 5: tabs first, then Back (and Hangar if it fits)
    return embed_screen("🔧 Ship modules, rigs and charges", "\n".join(lines), nav_view(*items), note, discord.Color.from_rgb(120, 170, 255))


@action("modshop")
async def _modshop(interaction, arg):
    await with_char(interaction, modshop_screen)


async def _buy_module(interaction, arg):
    await act(interaction, lambda c: U.buy_part(c, arg.split(".", 1)[1]) if arg.startswith("part.") else (False, "?"),
              modshop_screen)


for _k in ("high", "mid", "low", "rig"):
    action(f"buy_{_k}")(_buy_module)


@action("ship_style")
async def _ship_style(interaction, arg):
    def fn(c):
        ship = U.active_ship(c)
        if not ship:
            return False, "No ship."
        order = list(U.SHIP_STYLES)
        ship["style"] = order[(order.index(ship.get("style", "balanced")) + 1) % len(order)]
        return True, f"{U.SHIP_STYLES[ship['style']][0]} {U.SHIP_STYLES[ship['style']][1]}"
    await act(interaction, fn, hangar_screen)


@action("ship_use")
async def _ship_use(interaction, arg):
    await act(interaction, lambda c: U.switch_ship(c, int(arg) if arg.isdigit() else -1), hangar_screen)


@action("part_fit")
async def _part_fit(interaction, arg):
    await act(interaction, lambda c: U.fit_part(c, arg), hangar_screen)


@action("part_unfit")
async def _part_unfit(interaction, arg):
    await act(interaction, lambda c: U.unfit_part(c, arg), hangar_screen)


@action("part_do")
async def _part_do(interaction, arg):
    verb, _, part = arg.partition(".")
    await act(interaction, lambda c: U.fit_part(c, part) if verb == "fit" else U.unfit_part(c, part), hangar_screen)


@action("hull_buy")
async def _hull_buy(interaction, arg):
    """Picking a ship from the shipyard menu shows it in full first; the Confirm button there buys it."""
    from cogs.shipcatalog import ship_screen  # imported here to avoid a circular import
    hull = arg.partition(".")[2]
    if hull not in HULLS:
        return await with_char(interaction, hangar_screen)
    await with_char(interaction, lambda c, n: ship_screen(c, hull, n, buying=True))


# ================================================================ License board (LP)
SHIP_REGIONS = ("🎯 **Piloting**: gunnery, accuracy, speed, evasion, HP and armour in ship fights · "
                "🛡️ **Concord**: lasers, armor and remote repair · 🔥 **Covenant**: autocannons, drones, raw damage "
                "and crits · 🪽 **Compact**: missiles, shields and speed · each faction also has a ranked skill per "
                "hull size (Frigate to Titan) that boosts its specialities in those hulls · 🔧 **Modules** and 🔩 "
                "**Rigs**: one node per part, T1 → ranked skill → T2 → T3 · ⛏️ **Industry** and 🛰️ **Exploration**: "
                "barges, haulers, gas ships, scanning")
KIND_ICON = {"ability": "✴️", "passive": "🌀", "stat": "📈", "keystone": "🏅"}


def pick_nodes(nodes: list[str], tree, region: str | None, limit: int = 25) -> list[str]:
    """What a node dropdown shows (Discord allows 25): one branch's nodes, or with no branch picked a fair mix, the
    cheapest few of every branch in turn, so expensive hulls never fall off the end."""
    if region:
        return [n for n in nodes if tree.nodes[n]["region"] == region][:limit]
    by = {}
    for n in nodes:  # already cheapest first
        by.setdefault(tree.nodes[n]["region"], []).append(n)
    out, i = [], 0
    while len(out) < limit and any(i < len(v) for v in by.values()):
        out += [v[i] for v in by.values() if i < len(v)][:limit - len(out)]
        i += 1
    return out


def region_select(action_name: str, nodes: list[str], tree, region: str | None, names=None, row: int = 1):
    """A dropdown of the board's branches, with how many nodes you can unlock in each."""
    count = {}
    for n in nodes:
        count[tree.nodes[n]["region"]] = count.get(tree.nodes[n]["region"], 0) + 1
    opts = [discord.SelectOption(label=f"All branches ({len(nodes)} to unlock)", value="all", emoji="🗂️",
                                 default=region is None)]
    for rid, r in tree.regions.items():
        name, emoji = (names or {}).get(rid, (r.get("name", rid), r.get("emoji")))
        opts.append(discord.SelectOption(label=f"{name} ({count.get(rid, 0)} to unlock)"[:100], value=rid,
                                         emoji=emoji, default=region == rid))
    return NavSelect(action_name, opts[:25], placeholder="Show one branch…", row=row)


def ship_board_screen(c: Character, note: str | None = None, full: bool = False, region: str | None = None) -> dict:
    owned = set(c.ship_nodes)
    avail = ship_available(c)
    if region not in SHIP_TREE.regions:
        region = None
    opts = []
    for n in pick_nodes(avail, SHIP_TREE, region):
        node = SHIP_TREE.nodes[n]
        region = SHIP_TREE.regions[node["region"]]
        rank = f" {ship_rank(c, n) + 1}/{ship_ranks(n)}" if ship_ranks(n) > 1 else ""
        opts.append(discord.SelectOption(
            label=f"{node['name']}{rank} · {ship_price(c, n):,} LP"[:100], value=n,
            description=f"{region['name']}: {node.get('desc', '')}"[:100],
            emoji=KIND_ICON.get(node["kind"]) if c.ap >= ship_price(c, n) else "🔒"))
    flyable = [h["name"] for k, h in HULLS.items() if h.get("license") and U.can_fly(c, k)[0]]
    text = (f"🚀 **License board** · **{c.ap:,} LP** to spend · {len(owned)}/{len(SHIP_TREE.nodes)} nodes\n"
            f"-# LP comes from ship fights (combat sites, anomalies, ambushes, Sleepers). Every hull and every module "
            f"and rig has its own node ✴️; skills 📈🌀 boost your ship in fights, and ranked skills can be bought 5 "
            f"times (100 to 500 LP a rank). Faction skills only work while you fly that faction's hulls.\n-# {SHIP_REGIONS}\n"
            f"✅ You can fly: {', '.join(flyable)}")
    if len(avail) > len(opts) and not region:
        text += f"\n-# {len(avail)} nodes to unlock: the list shows a few from each branch. Pick a branch to see all of it."
    items = [NavSelect("ship_node", opts or [discord.SelectOption(label="Nothing available", value="none")],
                       placeholder="Pick a node to see it and unlock it…", row=0),
             region_select("ship_region", avail, SHIP_TREE, region, row=1),
             NavButton("ship_board", "zoom" if full else "full", label="Zoom in" if full else "Whole board",
                       emoji="🔍" if full else "🗺️", row=2),
             NavButton("grid", label="Skill board", emoji="🧠", row=2),
             NavButton("web", "licenses", label="Open in browser", emoji="🌐", style=discord.ButtonStyle.primary, row=3)]
    if c.ships:
        items.append(NavButton("hangar", label="Hangar", emoji="🛸", row=2))
    items.append(NavButton("hub", row=2, **BACK))
    png = render_grid(owned, f"{c.name} · License board", full=full, tree=SHIP_TREE)
    return image_screen(png, nav_view(*items), note=note, text=text[:2000], filename="licenses.png")


def ship_node_screen(c: Character, node_id: str, note: str | None = None) -> dict:
    """One License board node in full, with an Unlock button."""
    if node_id not in SHIP_TREE.nodes:
        return ship_board_screen(c, "That node doesn't exist.")
    node = SHIP_TREE.nodes[node_id]
    region = SHIP_TREE.regions[node["region"]]
    owned = set(c.ship_nodes)
    cost = ship_price(c, node_id)
    ranks, have = ship_ranks(node_id), ship_rank(c, node_id)
    kind = "License" if node["kind"] == "ability" else "Ranked skill" if ranks > 1 else "Skill"
    lines = [f"{region['emoji']} {region['name']} · {KIND_ICON.get(node['kind'], '')} {kind}"
             + (f" · rank **{have}/{ranks}**" if ranks > 1 else "") + (f" · **{cost:,} LP**" if cost else ""),
             "", node.get("desc", "")]
    if ranks > 1:
        lines.append("-# Ranks cost " + " / ".join(f"{p:,}" for p in node["rank_cost"]) + " LP.")
    nxt = [SHIP_TREE.nodes[n]["name"] for n in SHIP_TREE.links[node_id]
           if SHIP_TREE.nodes[n].get("parent") == node_id]
    if nxt:
        lines += ["", "🔓 **Opens next:** " + ", ".join(nxt)]
    if node_id in owned and have >= ranks:
        lines += ["", "✅ You own this node." if ranks == 1 else "✅ Fully trained."]
        unlock = None
    else:
        if node_id in owned:
            ok, why = c.ap >= cost, f"You need {cost:,} LP."
        else:
            ok, why = SHIP_TREE.can_unlock(node_id, owned, c.ap, cost)
        lines += ["", f"You have **{c.ap:,} LP**." + ("" if ok else f" {why.replace('AP', 'LP')}")]
        verb = f"Train rank {have + 1}" if ranks > 1 else "Unlock"
        unlock = NavButton("ship_unlock", node_id, label=f"{verb} · {cost:,} LP", emoji="🔓",
                           style=discord.ButtonStyle.success, disabled=not ok)
    items = ([unlock] if unlock else []) + [NavButton("ship_board", label="Back to board", emoji="🚀"),
                                            NavButton("hub", **BACK)]
    return embed_screen(f"🚀 {node['name']}", "\n".join(lines), nav_view(*items), note,
                        discord.Color.from_rgb(*region["color"]))


@action("ship_board")
async def _ship_board(interaction, arg):
    await with_char(interaction, lambda c, n: ship_board_screen(c, n, full=arg == "full"))


@action("ship_region")
async def _ship_region(interaction, arg):
    await with_char(interaction, lambda c, n: ship_board_screen(c, n, full=True, region=None if arg == "all" else arg))


@action("ship_node")
async def _ship_node(interaction, arg):
    await with_char(interaction, lambda c, n: ship_node_screen(c, arg, n))


@action("ship_unlock")
async def _ship_unlock(interaction, arg):
    await act(interaction, lambda c: unlock_ship(c, arg), ship_board_screen)


@action("ship_buy")
async def _ship_buy(interaction, arg):
    kind, _, what = arg.partition(".")
    await act(interaction, lambda c: U.buy_hull(c, what) if kind == "hull" else U.buy_part(c, what), hangar_screen)


# ================================================================ professions
PROF_KIND_ICON = {"ability": "✴️", "passive": "🌀", "stat": "📈", "keystone": "🏅"}


def prof_screen(c: Character, note: str | None = None, full: bool = True, region: str | None = None) -> dict:
    """The 🛠️ Profession board: one board, a slice per profession, one PP pool."""
    owned = set(c.prof_nodes)
    avail = prof_available(c)
    if region not in PROF_TREE.regions:
        region = None
    opts = []
    for n in pick_nodes(avail, PROF_TREE, region):
        node = PROF_TREE.nodes[n]
        info = PROF_INFO[node["region"]]
        ranks = prof_ranks(n)
        tag = f" {prof_rank_held(c, n) + 1}/{ranks}" if ranks > 1 else ""
        gap = rank_needed(c, n)
        ok = not gap and c.pp >= prof_price(c, n)
        opts.append(discord.SelectOption(
            label=f"{node['name']}{tag} · {prof_price(c, n):,} PP"[:100], value=n,
            description=(f"{info['name']}: needs rank {gap[1]} · " if gap else f"{info['name']}: ")
            + node.get("desc", "")[:90],
            emoji=PROF_KIND_ICON.get(node["kind"]) if ok else "🔒"))
    ranks = " · ".join(f"{i['emoji']} {i['name']} {prof(c, pid)['level']}" for pid, i in PROF_INFO.items())
    text = (f"🛠️ **Profession board** · **{c.pp:,} PP** to spend\n"
            f"**Ranks:** {ranks}\n"
            "-# **PP** only comes from jobs you're hired for: 📋 corp jobs (⚔️ Missions → Corp jobs), 🧭 relic hunts "
            "and 🪐 distress calls. Doing the work yourself (mining, building, trading, hacking, scanning, hauling, "
            "salvaging) raises your **rank** in it instead, and the big skills and unlocks need a rank. Ranked skills "
            "📈 can be bought 5 times (100 to 500 PP).")
    if len(avail) > len(opts) and not region:
        text += f"\n-# {len(avail)} nodes to unlock: the list shows a few from each profession. Pick one to see all of it."
    names = {pid: (i["name"], i["emoji"]) for pid, i in PROF_INFO.items()}
    items = [NavSelect("prof_node", opts or [discord.SelectOption(label="Nothing available", value="none")],
                       placeholder="Pick a node to see it and unlock it…", row=0),
             region_select("prof_region", avail, PROF_TREE, region, names, row=1),
             NavButton("prof_howto", "", label="How professions work", emoji="📘",
                       style=discord.ButtonStyle.success, row=2),
             NavButton("prof_ranks", label="Ranks", emoji="🎖️", row=2),
             NavButton("web", "professions", label="Open in browser", emoji="🌐",
                       style=discord.ButtonStyle.primary, row=2),
             NavButton("hub", row=2, **BACK)]
    png = render_grid(owned, f"{c.name} · Profession board", full=full, tree=PROF_TREE)
    return image_screen(png, nav_view(*items), note=join(needs_ship(c), note), text=text[:2000],
                        filename="professions.png")


def prof_ranks_screen(c: Character, note: str | None = None) -> dict:
    """Your rank in each profession, how to raise it, and how close the next rank is."""
    fields = [(f"{i['emoji']} {i['name']} · {next_rank_text(c, pid)}", i["jobs"]) for pid, i in PROF_INFO.items()]
    body = ("Your **rank** in a profession goes up by doing its work, never by spending. The big skills and unlocks "
            f"on the 🛠️ Profession board need a rank (up to {MAX_RANK}). Corp jobs for a profession count too.")
    view = nav_view(NavButton("prof", label="Profession board", emoji="🛠️", style=discord.ButtonStyle.primary),
                    NavButton("hub", **BACK))
    return embed_screen("🎖️ Profession ranks", body, view, note, discord.Color.from_rgb(150, 220, 160), fields)


def prof_node_screen(c: Character, node_id: str, note: str | None = None) -> dict:
    if node_id not in PROF_TREE.nodes:
        return prof_screen(c, "That node doesn't exist.")
    node = PROF_TREE.nodes[node_id]
    info = PROF_INFO.get(node["region"], {"emoji": "🛠️", "name": "Professions", "color": [150, 220, 160]})
    cost, ranks, have = prof_price(c, node_id), prof_ranks(node_id), prof_rank_held(c, node_id)
    kind = {"ability": "Unlock", "passive": "Big skill", "stat": "Ranked skill"}.get(node["kind"], "Start")
    lines = [f"{info['emoji']} {info['name']} · {PROF_KIND_ICON.get(node['kind'], '')} {kind}"
             + (f" · rank **{have}/{ranks}**" if ranks > 1 else "") + (f" · **{cost:,} PP**" if cost else ""),
             "", node.get("desc", "")]
    if ranks > 1:
        lines.append("-# Ranks cost " + " / ".join(f"{p:,}" for p in node["rank_cost"]) + " PP.")
    if node.get("rank"):
        lines.append(f"-# Needs {info['name']} rank {node['rank']} (you're {next_rank_text(c, node['region'])}).")
    unlock = None
    if node_id in c.prof_nodes and have >= ranks:
        lines += ["", "✅ You own this node." if ranks == 1 else "✅ Fully trained."]
    else:
        gap = rank_needed(c, node_id)
        if gap:
            ok, why = False, f"Raise your {info['name']} rank first ({info['jobs'].split(' · ')[-1]})."
        elif node_id in c.prof_nodes:
            ok, why = c.pp >= cost, f"You need {cost:,} PP."
        else:
            ok, why = PROF_TREE.can_unlock(node_id, set(c.prof_nodes), c.pp, cost)
        lines += ["", f"You have **{c.pp:,} PP**." + ("" if ok else f" {why.replace('AP', 'PP')}")]
        verb = f"Train rank {have + 1}" if ranks > 1 else "Unlock"
        unlock = NavButton("prof_unlock", node_id, label=f"{verb} · {cost:,} PP", emoji="🔓",
                           style=discord.ButtonStyle.success, disabled=not ok)
    items = ([unlock] if unlock else []) + [NavButton("prof", label="Back to board", emoji="🛠️"),
                                            NavButton("hub", **BACK)]
    return embed_screen(f"🛠️ {node['name']}", "\n".join(lines), nav_view(*items), note,
                        discord.Color.from_rgb(*info["color"]))


@action("prof")
async def _prof(interaction, arg):
    await with_char(interaction, prof_screen)


@action("prof_board")  # old buttons (one board per profession) open the one board
async def _prof_board(interaction, arg):
    await with_char(interaction, prof_screen)


@action("prof_ranks")
async def _prof_ranks(interaction, arg):
    await with_char(interaction, prof_ranks_screen)


@action("prof_region")
async def _prof_region(interaction, arg):
    await with_char(interaction, lambda c, n: prof_screen(c, n, region=None if arg == "all" else arg))


@action("prof_node")
async def _prof_node(interaction, arg):
    await with_char(interaction, lambda c, n: prof_node_screen(c, arg, n))


def prof_howto_screen(c: Character, pid: str, note: str | None = None) -> dict:
    """📘 How a profession works (pid "" for the overview, with a button for each profession)."""
    from game.profguide import page
    title, text = page(pid)
    if pid in PROF_INFO:
        info = PROF_INFO[pid]
        items = [NavButton("prof", label="Profession board", emoji="🛠️", style=discord.ButtonStyle.primary, row=0),
                 NavButton("prof_howto", "", label="All professions", emoji="📘", row=0)]
        if pid in ("industry", "research"):
            other = "research" if pid == "industry" else "industry"
            items.append(NavButton("prof_howto", other, label=f"How to: {PROF_INFO[other]['name']}",
                                   emoji=PROF_INFO[other]["emoji"], row=0))
        items.append(NavButton("hub", row=0, **BACK))
        color = discord.Color.from_rgb(*info["color"]) if isinstance(info.get("color"), list) else discord.Color.from_rgb(150, 220, 160)
    else:
        items = [NavButton("prof_howto", p, label=info["name"], emoji=info["emoji"], row=i // 3)
                 for i, (p, info) in enumerate(PROF_INFO.items())]
        items += [NavButton("prof", label="Professions", emoji="🛠️", row=3), NavButton("hub", row=3, **BACK)]
        color = discord.Color.from_rgb(150, 220, 160)
    return embed_screen(title, text, nav_view(*items), note, color)


@action("prof_howto")
async def _prof_howto(interaction, arg):
    await with_char(interaction, lambda c, n: prof_howto_screen(c, arg if arg in PROF_INFO else "", n))


@action("prof_unlock")
async def _prof_unlock(interaction, arg):
    await act(interaction, lambda c: unlock_prof(c, arg), lambda c, n: prof_node_screen(c, arg, n))


class StationCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(StationCog(bot))


# ================================================================ security missions (ship fights for the factions)
def security_screen(c: Character, note: str | None = None) -> dict:
    now = time.time()
    gone = SEC.expire(c, now)
    fac = SEC.office(c.docked) if c.docked else None
    lines = []
    if fac:
        f = FACTIONS[fac]
        lines += [f"{f['emoji']} **{f['name']} security office** · your standing {U.standing(c, fac):+.2f}",
                  "Ship fights for the faction. Accept one, undock, warp to the 🎯 site and engage it: squadmates "
                  "in that system can join. Win to collect the faction's pay on top of the fight's own.", ""]
        board = [m for m in SEC.offers(c.docked, now) if not any(x["id"] == m["id"] for x in SEC.active(c))
                 and m["id"] not in c.flags.get("secm_done", [])]
        lines += [SEC.describe(m, c) for m in board] or ["Nothing left on this board. New missions every "
                                                      f"{SEC.BOARD_HOURS} hours."]
    else:
        board = []
        lines.append("No faction security office at this station. Concord, Compact and Covenant stations have one.")
    mine = SEC.active(c)
    lines += ["", f"**Your missions** ({len(mine)}/{SEC.MAX_ACTIVE})"]
    lines += [SEC.describe(m, c) for m in mine] or ["None yet."]
    lines += ["", "-# Level 1: any armed ship · level 2: a frigate · level 3: a battlecruiser or a squad · level 4: "
                  "a battleship. High-sec offices post levels 1-3; low and null-sec ones level 3-4. Level 1 missions are "
                  "shared: once someone takes one it's gone, and a new one turns up at another office. Your ship's "
                  "fight level is on the 🛸 Hangar screen."]
    items: list[discord.ui.Item] = []
    if board:
        items.append(NavSelect("secm_take", [discord.SelectOption(
            label=f"L{m['level']} · {m['name']} · {SYSTEMS[m['system']]['name']}"[:100], value=m["id"], emoji="🎯",
            description=f"{m['credits']:,} Cr + {m['lp']} LP · bring {SEC.RECOMMENDED[m['level']]}"[:100])
            for m in board][:25], placeholder="Accept a mission…", row=0))
    if mine:
        items.append(NavSelect("secm_drop", [discord.SelectOption(
            label=f"Abandon: {m['name']}"[:100], value=m["id"], emoji="🗑️",
            description="Small standing loss with the faction") for m in mine][:25],
            placeholder="Abandon a mission…", row=1))
    items.append(NavButton("hub", row=2, label="Back", emoji="⬅️"))
    return embed_screen("🎯 Security missions", "\n".join(lines), nav_view(*items), join(note, *gone))


@action("secm")
async def _secm(interaction, arg):
    await with_char(interaction, security_screen)


@action("secm_take")
async def _secm_take(interaction, arg):
    await act(interaction, lambda c: SEC.accept(c, arg, time.time()), security_screen)


@action("secm_drop")
async def _secm_drop(interaction, arg):
    await act(interaction, lambda c: SEC.abandon(c, arg), security_screen)


# ---------------------------------------------------------------- 🎮 training simulator
def sim_screen(c: Character, note: str | None = None) -> dict:
    """AFK in a sim pod for slow SP or LP, up to SIM.DAILY_CAP a day."""
    from game import simulator as SIM  # imported here: keeps this module's imports lean
    now = time.time()
    s = SIM.session(c)
    done, cap = SIM.banked_today(c, now), SIM.DAILY_CAP
    filled = round(10 * min(1, (done + SIM.pending(c, now)) / cap))
    bar = "🟩" * filled + "⬛" * (10 - filled)
    lines = [f"Strap into a pod and leave it running: **{SIM.RATE} an hour** of 🧠 **SP** (combat drills on foot) "
             f"or 🚀 **LP** (ship drills). You can bank at most **{cap:,} a day** between them; the day resets "
             f"<t:{SIM.next_reset(now)}:R> (00:00 UTC), so come back daily. While you're in the pod you can still "
             "trade and build here, but you can't undock or fight.", "",
             f"**Today:** {bar} {done:,} banked" + (f" + {SIM.pending(c, now):,} waiting" if s else "")
             + f" / {cap:,}"]
    items = []
    if s:
        m = SIM.MODES[s["mode"]]
        full = SIM.pending(c, now) >= SIM.left_today(c, now)
        lines += ["", f"{m['emoji']} **In the pod: {m['name']}** since <t:{int(s['start'])}:R>."
                  + (" **Today's cap is full**: step out and bank it." if full else "")]
        items.append(NavButton("sim_stop", label=f"Step out and bank {SIM.pending(c, now):,} {m['unit']}",
                               emoji="💾", style=discord.ButtonStyle.success))
    elif SIM.left_today(c, now):
        items += [NavButton("sim_start", "sp", label="Combat drills (SP)", emoji="🧠",
                            style=discord.ButtonStyle.primary),
                  NavButton("sim_start", "lp", label="Flight simulator (LP)", emoji="🚀",
                            style=discord.ButtonStyle.primary)]
    else:
        lines += ["", f"✅ You've banked today's {cap:,}. Back <t:{SIM.next_reset(now)}:R>."]
    items += [NavButton("sim", label="Refresh", emoji="🔄"), NavButton("hub", **BACK)]
    return embed_screen("🎮 Training simulator", "\n".join(lines), nav_view(*items), note,
                        discord.Color.from_rgb(90, 200, 160))


@action("sim")
async def _sim(interaction, arg):
    await with_char(interaction, sim_screen)


@action("sim_start")
async def _sim_start(interaction, arg):
    from game import simulator as SIM
    await act(interaction, lambda c: SIM.start(c, arg), sim_screen)


@action("sim_stop")
async def _sim_stop(interaction, arg):
    from game import simulator as SIM
    await act(interaction, lambda c: SIM.stop(c), sim_screen)
