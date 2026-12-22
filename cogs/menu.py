"""The button-driven game UI.

- An admin runs /setup_panel once to post a permanent panel with a Play button.
- Clicking Play (or typing /play) opens a private screen only that player can see.
- Every screen is one picture with buttons under it, and pressing a button redraws that same message.
"""
import asyncio
import itertools
import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from cogs.character import card_screen, class_select_screen
from cogs.common import NavButton, NavSelect, NavUserSelect, action, class_color, embed_screen, for_send, image_screen, nav_view, show
from cogs.skilltree import grid_screen
from game import universe as U
from game.character import xp_to_next
from game import expeditions as EXP
from game.data import COMMODITIES, FACTIONS, STATIONS, SYSTEMS
from game.port_art import render_pilot, render_spaceport, render_station, render_story
from game.render import render_title
from cogs.guide import guide_embeds
from cogs.minigames import extras, resolve
import cogs.trade  # noqa: F401  (registers the market and corp job screens)
import cogs.wspace  # noqa: F401  (registers wormhole space: towers, distress calls, self-destruct)
import cogs.priority  # noqa: F401  (registers the combat priority screen)
import cogs.expeditions  # noqa: F401  (registers derelicts and planetary distress calls)
import cogs.unknown  # noqa: F401  (registers ❔ unknown signatures)
import cogs.freight  # noqa: F401  (registers 🚚 freight contracts)
import cogs.auto  # noqa: F401  (registers 🤖 sorties, the daily check-in and remote selling)
import cogs.planets  # noqa: F401  (registers 🌍 planetary colonies)
from game import planets as PL
import cogs.piracy  # noqa: F401  (registers 🏴‍☠️ piracy contacts)
import cogs.xeno  # noqa: F401  (registers 🛸 Xeno beacons and colonies)
import cogs.shipcatalog  # noqa: F401  (registers the ship catalog)
from game import jspace as J
from game import missions as MS
from game import pos as P
from game import security as SEC
from game import juno as JR
from game import beacon as BC
from game import lore as LORE
from game import colony as COL
from game import incursion as INC
from game import invasion as INV
from game.story import INTRO, JUNO_CHAPTERS, JUNO_DEBRIEFS, LAST_RUN, PILOT, SHIP, SHIP_AI, pilot_line

HOW_TO_PLAY = (
    "*You're a cloned mercenary working out of Port Calder, at the edge of Reach space.*\n"
    "-# Just want the list of things to do? Press 🗺️ **What can I do?** below.\n\n"
    "**1. Pick a class.** 🛡️ Vanguard (tank), 💉 Medic (healer), 💻 Hacker (debuffs) or 🎯 Gunner (damage).\n"
    "**Three kinds of points:** 🧠 **SP** from missions on foot (merc contracts, guild runs) buys 🧠 skill board "
    "nodes (class skills and combat stats) or levels you up. ✨ **LP** from ship fights (combat sites, anomalies, "
    "ambushes) buys 🚀 License board nodes: every hull, module and rig, and piloting skills. 🛠️ **PP** is the reward for chores: **corp jobs** (📋 at stations with a corp office: deliver ore, build to "
    "order, research commissions, recover salvage and data), relic hunts, guild jobs and distress "
    "calls. It buys nodes on the one 🛠️ **Profession board** (🏭 Industry). Mining, hacking, building and trading pay "
    "only in what they produce, but doing them raises your 🎖️ **rank** in that profession, which opens its deeper "
    "nodes (🗺️ Help → 📘 Profession guides).\n"
    "**2. Merc contracts** 🪖 are ground missions on station decks and planets: one fight on foot (no ship), pays "
    "**credits and SP**. Your 👥 party and 👥 crew fight with you. Out in space, fights are **ship against ship**: your ship is the "
    "fighter (hull, fitted modules and 🚀 License board; your level, class and gear only count on foot). "
    "🎯 **Security missions** from faction stations come in levels 1-9: 1-3 in high-sec (level 1: a Rustwing will do), "
    "4-6 in low-sec, and 7-9 that low-sec offices send into null-sec. Combat "
    "anomalies and sites each have their own level. Harder fights pay more **credits and LP**. The warp list marks "
    "each one 🟢 fair, 🟡 tough or 🔴 deadly for the ship you're flying (your 🛸 Hangar shows its rating).\n"
    "**3. Guild jobs** 🏛️ are 3-5 fights in a row that pay **SP**. HP and status effects "
    "carry over; between fights you can use 🧪 supplies.\n"
    "**4. Cloning bay** 🧬: if you die (your squad is wiped) you wake up in your clone and lose any **unspent SP**. "
    "Your level and board nodes are never lost. Buy **insurance** there to keep up to 2,500 or 10,000 unspent SP through "
    "one death, and move your clone to the station you want to wake up at.\n"
    "**5. Skill board** 🧠: spend SP on stats, abilities and class licenses. Every SP you spend there also "
    "raises your **level** (and each level gives your class's stat growth). The other classes' licenses sit on the far rim and "
    "take a long walk to reach; each one opens a few rare nodes behind it. You can hold three: a second license takes about a day of play, a third about a week (it costs 10,000 SP more), and the whole board a couple of months. The 🚀 **License board** "
    "takes LP: a node for every hull (faction frigates up to titans, bigger mining, hauling and gas ships), every "
    "module and rig (T1, then T2), and piloting skills (damage, accuracy, speed, tanking). Each faction flies its "
    "own way: Concord has lasers, armor and remote repair, Covenant autocannons, drones and the hardest hits, Compact "
    "missiles, shields and speed, and each has a ranked skill per hull size (Frigate to Titan). "
    "**Ships are sold as bare hulls**: fit modules in the 🛸 Hangar. 🔴 **High slots** take weapons and miners, "
    "🔵 **mid slots** shields, capacitor and propulsion, 🟠 **low slots** armor and damage upgrades, plus 🔧 rigs. "
    "A ship has three layers: 🛡️ **shield** (recharges slowly), 🟧 **armor**, then 🟥 **hull**; lose the hull and "
    "the ship is gone. **Weapons:** 🔆 lasers burn shields but glance off armor and drain ⚡ capacitor; 🟡 guns punch "
    "armor and splash off shields; 🚀 missiles can't be dodged and hit every layer evenly, a bit lighter. Fit one "
    "kind or mix them. 💎 **Charges** (one per weapon kind) add damage for good; T2 charges hit one layer harder. "
    "Shield Boosters and Armor Repairers repair in the fight and cost capacitor. Mid slots also take 📡 electronic "
    "warfare (ECM, painters, disruptors, webs); high slots take neutralizers, remote repairers and drones. Each "
    "faction's hulls get bonuses (🗺️ Help → 🚀 Ship combat); role cruisers (Mender, Whisper, Hollow Choir) are "
    "built from plans for squad roles, and 🌀 Tech III modules come only from plans found in the deepest fights. Fights are automatic: the fit and the ship's 🎛️ fight "
    "style are your plan. Juno's Rustwing and the clone-issue Skiff come with a civilian laser and miner. "
    "🪪 Profile → ⚔️ **Combat priority** sets the order you use your abilities in (abilities have cooldowns of "
    "2-5 of your turns).\n"
    "**6. Outfitter** 🛒: weapons, armor, clothing (head, hands, feet) and supplies. Rare weapons, armor and clothing and their "
    "blueprints drop from fights on foot (about 1 in 70 wins, better pieces from tougher enemies).\n"
    "**7. Juno's Last Run.** Talk to 🚀 **Juno** at Port Calder: three story fights with her at your side "
    "(they scale to your level). "
    "Finish it to get your own ship and open the rest of the Reach.\n\n"
    "**After that:** 🚀 **undock**. Each system has several stations (faction-owned or independent), jump gates, asteroid belts, daily anomalies (combat, rich ore, relic caches) and fixed combat sites. Warp between them from the overview, dock to trade or take jobs, and jump through a gate to reach the next system. 🌌 travel between systems (highsec is safer, lowsec and nullsec pay more), 📈 trade "
    "commodities between station markets, ⛏️ mine and refine ore, 🏭 build gear, ship parts and ships from "
    "blueprints, 🛸 buy ships and fit upgrades and rigs, and 📡 scan down wormholes into 45 systems of J-space (gas, moons, Sleepers; bring probes, they shift and collapse) and 🏰 anchor your own structures there. "
    "🛠️ Professions (Mining, Industry, Trade, Navigation, Hacking, Exploration, Salvaging, Research, Diplomacy) share one Profession board, paid in PP from jobs, with deeper nodes gated by your rank in each. Ship hulls, modules and rigs are on the 🚀 License board (LP from ship fights). 🛡️ Hull damage from fights and gas pockets stays until you repair at a station's 🛸 Hangar.\n\n"
    "**⚖️ Factions:** the Halcyon Concord 🔷, the Vashti Free Compact 🌹 and the Ashen Covenant 🔥 are locked in a triangle: each is at war with the next. Jobs for one raise your standing with it and drop it with its enemy, and shift who holds the system. Good standing unlocks perks and better jobs; bad standing gets you refused at the docks.\n**💀 Death:** lose a ship fight and your ship goes down with its cargo (some may float in the wreck for 2 hours). Die on foot and your ship is flown back to your clone, hold and all. You wake up in your clone wherever you last moved it, and lose any SP you hadn't spent (unless insured). If none of your ships is parked where you wake up, the clone vats issue you a free Calder Skiff.\n**🏴‍☠️ Pirates:** the lower the security, the likelier a gate camp when you jump in, and the faster pirates notice you mining or hacking. When they jump you, press 💨 **Warp off** on the fight for a chance to escape: small hulls align fastest, and an afterburner, a warp accelerator and Navigation training help. Outside high-sec they bring tacklers that **scramble** your warp drive: a 🧲 Warp Core Stabilizer cancels a scram point (Tech II: two). **During a ship fight** the battle has two buttons: 🔥 **Overheat** (+30% damage, +25% SPD for 2 turns; each use wears your modules, and after 3 they need a repair at a Hangar) and 💨 **Warp out** (your escape chance, unless you're scrambled). Orders take effect at the start of the next round. **⛏️ Mining** and **🔐 hacking** are mini-games: follow ore veins, or work your virus toward a relic cache's core. Cracking a core also pays credits (5-10k in high-sec, sometimes a 50k jackpot; ×2 in low-sec, ×3 in null-sec and wormholes).\n**🎖️ Class combos:** hold 2 or 3 class licenses and you go by a combo title (Medic + Warden = Sanctifier).\n**👥 Squads:** bigger squads face more and tougher enemies, and each player is paid more: ×1 solo, ×1.25 in a pair, ×1.5 in a trio, ×1.75 in a full squad of four.\n**📦 Cargo and storage:** each ship has its own hold, and everything else stays at the station where you left, bought or built it: parked ships, spare parts, crafted gear and goods. 📜 Blueprints have no location: they're yours wherever you are. 📦 **Station storage** (Hangar or Industry) shows what's where; 📦 **Cargo** moves goods between your hold and the station; in space you can jettison.\n**🏭 Industry:** a 📘 blueprint original can't build anything. Copy it into a 📄 copy with a few runs, then build from the copy at any station with an industry office. Job fees drop with your standing with the station's owner (5% per point, up to half off). Tech II parts can't be bought anywhere: 🧪 invent a Tech II copy from a Tech I copy and Data Cores (it can fail), then build it with Advanced Industry. Products go into that station's storage, even if you've flown off. 🤝 **Trade with a pilot** (from 📦 Station storage) to hand something straight to another pilot docked at the same station, at a price you type or as a gift. Blueprints drop from ship fights (about 1 in 12) and hacking sites (more often if you crack the core); harder space drops better ones. Ship fights also drop a random 🔧 **Tech II module** about 1 time in 100. Fights in low-sec drop **Plundered Alloys** and **Contraband Isotopes**, null-sec adds **Capital Wreckage** and **Black Box Cores**: worth far more than high-sec salvage, and the alloys and wreckage refine into minerals. A dropped module or loot rides in your ship until you dock, and it's lost if your ship is destroyed first; blueprints go straight to your blueprints and can't be lost.\n**🏪 Exchange:** the player market (from 📈 Market, 🏭 Industry or 📦 Station storage). List anything you have at a station at your price: modules, gear and clothing (stored or carried), supplies, blueprints, parked ships, and goods from your hangar or hold (ore, minerals, salvage, colony goods, kits, fuel); pilots anywhere in the same region (Concord Core, Vashti Expanse, Ashen Marches, the Frontier) can buy them, and what they buy waits in their storage at that station. NPC buyers slowly take what's priced near its crafted value. Advanced gear, Tech II and advanced rigs, and capital ships aren't sold in shops: build them or buy them here.\n**🏰 Structures (wormhole space):** anchor one at any free moon, as many as you like. An **Outpost** (the Control Tower Kit) has a hangar and 1 add-on; a **Citadel** (3 add-ons) or **Fortress** (6) is a real station: dock, keep storage, refine and build there, public (anyone docks) or private (only you). Add-ons are built in 🏭 Industry from wormhole materials: Moon Drill, Gas Siphon, Hangar Bay, Clone Bay, Refinery Array (+15% yield), Manufacturing Array (cheaper, faster jobs; titans are only built at a Citadel or Fortress with one), Research Lab and **🌀 Wormhole Generator**: pick known space or wormhole space (the system is random), and an hour later a wormhole opens at your structure for 16 hours, big enough for freighters (it burns Veil Mist and fuel). Structures burn fuel blocks (160 Cr each: a full Citadel costs about 35k Cr a day, a full Fortress about 70k); out of fuel, add-ons stop.\n**🌌 Deep wormhole space (Classes 4-6):** reached only through Class 3 and deeper wormholes (or a Wormhole Generator). Sleeper Strongholds, and in Classes 5 and 6 the **Sleeper Citadel Core**, a boss for a squad that drops Sleeper Cores and structure plans (each once a day). Its moons and gas hold Voidglass, Neutronium, Dusk Plasma and Aether Vapor, needed for Fortresses, Wormhole Generators and titans.\n**🛡️ Sleeper raids:** every few days Sleepers raid each structure, harder in higher classes and against bigger structures. You get a message a day ahead. Fly there and press **Defend** to fight it yourself: fire, overload, boost shields, harden and recharge, managing capacitor and gas (Ember Haze for weapons, Hollow Gas for shields). Left alone, a structure only holds with every defense and rig slot filled (plans: 🏭 Industry → 🏰 Structure plans). Lose and it's reinforced (offline) for a day: win the fight in that time or it's destroyed, leaving a wreck.\n**🛰️ Derelicts:** there are always 2 small, 2 medium and 2 large derelict ships drifting in highsec, lowsec and nullsec, and an abandoned station in every wormhole system (bigger ones deeper in). Bigger wrecks are tougher: a medium one's enemies are 3 levels above a small one's, a large one's 6, in bigger groups (the warp list shows the level). Warp to one and go aboard on foot: pick a door each room (what you see behind it is usually right) and find loot, gas explosions, pirates stripping the place, or survivors you can help out (they may pay you when you escape, or only thank you) or rob. Your HP carries over; 🧪 supplies heal between rooms. Leave any time with what you found; die and you lose it.\n**🪐 Distress calls:** settlements on planets call for help (📜 Mission log lists them). Fly there, warp to the planet and go down: 3-5 stages where you hold the line, flank through the ruins or evacuate civilians (each group saved raises the pay).\n**🦠 Xeno invasions:** every day or two the Xeno overrun a station somewhere outside Teshra (📰 Newswire says where). Its services are down until pilots dock there and fight them out on foot as a squad: the Corridors, the Hangar, then the Brood Queen in the Reactor. Progress is shared by everyone, every win pays a bounty and Xeno Tissue, and the queen's killers gain standing with the station's faction. Left alone for three days, the navy retakes it and pays nobody.\n**🦠 Xeno incursions:** every day a Xeno war fleet settles on one high-sec and one low-sec system (📰 Newswire says where). Every station there shuts its services until the incursion is broken or moves on at the daily rollover. Break it in space with a 👥 party of 2+: five waves of Xeno warships, then the Broodship. Progress is shared, every wave pays a big bounty, and the Broodship's killers gain standing with the system's holder. High-sec incursions are for battleship parties; low-sec ones for marauders and titans.\n**🛸 Xeno Lure Beacons:** build one in 🏭 Industry (Xeno Tissue, Data Cores, Zydrine, Neutronium), carry it into **null-sec** and press **Light the Xeno Lure Beacon** in space. A **Xeno Leviathan** answers: a titan-class boss with escorts, in that system's warp list for everyone for 2 hours. It takes a 👥 party of 3+, realistically titans. Each killer gets a 60,000 Cr bounty, standing with the system's holder, and a shot at a blueprint, often a **Xeno exotic** plan (Spore Launcher, Carapace Graft, Nerve Link: no license needed, and they drop nowhere else).\n**🪺 Xeno colonies:** build 🪺 **Hive Coordinates** in 🏭 Industry and press **Fly to the Hive Coordinates** in low-sec or null-sec space. A hidden Xeno colony opens in that system's warp list for 3 hours, for anyone there. First clear its orbital defences in your ship; then press **Land and fight** and take the hive **on foot**, down to its Brood Queen (die there and your ship is flown to your clone). The queen's killers get a 25,000 Cr bounty and a good chance of a **Xeno exotic** plan.\n**🧭 Relic hunts:** collectors post hunts at every station (📜 Mission log → Relic hunts). The relic's signal is only visible to you: in its system, each 📡 probe firms up the fix, faster with better scan strength, and fainter signals need a minimum strength. Then dig it out: brush, chisel or brace against tremors. Nobody can hurt you there, but a collapse crushes the relic. Bring it back to the station that posted the hunt; it's lost if your ship is destroyed. Each relic also pays 🏺 **Relic Marks** (2 / 5 / 10 by signal): trade 20 at the relic board's **Collector's Exchange** for a Tech II blueprint copy.\n**❔ Unknown signatures:** most systems hide 0-2 one-off events, new every 4 hours: solar flares, supply crates, escape pods, smuggler stashes, data vaults, drone nests, black-market traders, ancient gate fragments and more. 📡 Probe them down (weak and ghost signals need scan strength 1.2+ and 2.0+), warp to one and pick what to do: some pay out, some hurt your hull, some start a fight. Each pilot gets one go at each.\n**♻️ Reset board:** on the 🧠 Skill board you can pay to refund all your SP and pick a new starting class.\n**Stats, status effects and combos:** 🗺️ Help → 📘 **Combat on foot**.\n"
    "**📖 Story & quests:** 16 long arcs (WREN, each faction, alien threats, every profession), each 10-15 steps with a unique ship at the end: faction flagships and alien relic ships with their own signature attacks that grow with your hull skills, and profession ships whose gear grows with your rank. The station's green 📖 button opens the one you're on and says where to go next; steps finish by themselves when you arrive, dock or do the work.\n"
    "**👥 Crew** (🧑 Character → 👥 Crew): crew aren't hired, they join you. Survivors you carry out of derelicts, settlements you save, haulers you protect from pirates, Xeno colonies you clear and several stories (start with 👥 **Hands on Deck** at Port Calder) bring them. Nobody is ever lost. "
    "🧑‍🤝‍🧑 **Sidekicks** fight beside you on foot: keep up to 4 and bring **one**, who takes an empty party slot (real players first). Each has a class and learns only that class's part of the 🧠 Skill board, at about **half** a pilot's stats; abilities work in full, so bring a healer, a tank or a damage dealer. "
    "🛸 **Ship crew** are specialists (pilot, gunner, shield tech, armor mech, engineer, tactical officer, scanner, quartermaster) who help only aboard the ship they serve on. Hulls carry crew by size: 1 on a frigate, 3 on a cruiser, 4 on a battleship, 6 on a marauder, 10 on a titan. Two of the same role on one ship stack at reduced strength. "
    "20% extra of every SP, LP and PP you earn becomes crew XP to train them all.\n"
    "**🎮 Training simulator:** at any station (⚔️ Missions), leave it running for slow SP or LP, up to 1,000 a day.\n"
    "**🌍 Colonies:** warp to a planet (every system has some) and press Claim. Pick a station in that system and the colony delivers raw materials (or, with a processing plant, a trade good) into your hangar there by itself: ×2 in low-sec, ×3 in null-sec. Restart it every 5 days from 🏭 Industry → 🌍 Colonies. Your claims never affect anyone else's. You get one colony, plus one more at 🏭 Industry ranks 3, 6 and 9.\n"
    "**⚔️ Fight threads:** each pilot's fights play in one private thread that only the pilots in the fight see; it tidies itself away between fights.\n"
    "**👥 Parties:** invite up to 3 players from 👥 Party. When they accept, their autopilot flies them to you (with a warning first if the route crosses low or null-sec). Members follow the leader's jumps and are pulled into every fight the leader starts once they've caught up; fights start straight away. Leave any time; the leader can remove members or disband, and a party breaks up after 20 minutes of the leader doing nothing."
)

SERVICE_LINES = [  # (service, line) shown on the station screen when the station offers it
    ("merc", "🪖 **Merc contracts**: ground missions on foot, pays credits and SP (skill points)"),
    ("guild", "🏛️ **Guild jobs**: 3-5 fights in a row, pays SP (skill points)"),
    ("clone", "🧬 **Cloning bay**: insure your unspent SP and choose where you wake up when you die"),
    ("outfit", "🛒 **Outfitter**: weapons, armor and field supplies"),
    ("market", "📈 **Market**: trade commodities, place orders, read the 📰 Newswire, and the 🏪 Exchange for player goods"),
    ("refinery", "🔥 **Refinery**: turn ore into minerals (🏭 Industry → ⛏️ Mining & Refinery)"),
    ("industry", "🏭 **Industry**: copy blueprint originals, research them, and build from the copies"),
    ("shipyard", "🚀 **Shipyard**: new hulls and parts (in 🛸 Hangar)"),
]


def story_ready(c) -> bool:
    """Juno's Last Run is open from the start until you finish it."""
    return not c.flags.get("rustwing")


STORY_PAGES = {"i": INTRO, "a": JUNO_DEBRIEFS[1], "b": JUNO_DEBRIEFS[2], "l": LAST_RUN}
DEBRIEF = {1: "a", 2: "b", 3: "l"}  # chapter cleared -> its story pages


def story_seen(c) -> int:
    """How many of Juno's chapter stories this pilot has read (old saves: the ending counts as read)."""
    return 3 if c.flags.get("last_run_seen") else int(c.flags.get("juno_seen", 0))


def story_pending(c) -> str | None:
    """The story pages waiting for this pilot (a chapter of Juno's Last Run they cleared but haven't read)."""
    seen = story_seen(c)
    return DEBRIEF[seen + 1] if JR.done(c) > seen else None


SITE_ICON = {"station": "🛰️", "gate": "🌀", "belt": "🪨", "ore": "💎", "combat": "⚔️", "relic": "🔐", "wreck": "⚙️",
             "signature": "🕳️", "moon": "🌕",
             "derelict": "🛰️", "planet": "🪐", "relic_hunt": "🧭", "unknown": "❔", "contact": "🏴‍☠️", "world": "🌍"}
SITE_GROUPS = [("station", "Stations"), ("gate", "Jump gates"), ("belt", "Asteroid belts"), ("ore", "Ore anomalies"),
               ("combat", "Combat sites"), ("relic", "Relic sites"), ("signature", "Wormhole signatures"),
               ("moon", "Moons"), ("wreck", "Wrecks"), ("contact", "Haulers and miners"), ("unknown", "Unknown signatures"), ("derelict", "Derelicts"), ("planet", "Distress calls"),
               ("relic_hunt", "Your relic hunts"), ("world", "Planets")]


def _ship_hp_line(c) -> str:
    """Your ship's layers in space. Shields and armor are always full between fights; hull damage stays until you
    repair it at a station."""
    ship = U.active_ship(c)
    if not ship:
        return "🛸 No ship."
    st = U.ship_combat(c)
    frac = U.hull_integrity(ship)
    now_hull = round(st["hull"] * frac)
    warn = " ⚠️ repair at a station" if frac < 0.4 else " 🔧" if frac < 1 else ""
    return (f"🛸 **{ship['name']}** · 🔵 Shields **{st['shield']:,}** · 🟠 Armor **{st['armor']:,}** · "
            f"🔴 Hull **{now_hull:,}/{st['hull']:,}** ({frac:.0%}){warn} · 📦 {U.cargo_volume(c):,.0f}/"
            f"{U.cargo_capacity(c):,} m³")


def _status_line(c) -> str:
    status = (f"**{c.name}** · {c.title} · Lv **{c.level}** · 💰 **{c.gold:,} Cr** · ✨ **{c.ap:,} LP**")
    if c.sp:
        status += f" · 🧠 **{c.sp:,} SP** to spend on the 🧠 Skill board"
        if c.at_risk():
            status += f" (⚠️ {c.at_risk():,} uninsured)"
    if story_ready(c):
        status += (f"\n📡 **Juno's Last Run** ({JR.done(c)}/3): talk to 🚀 **Juno** at Port Calder.")
    return status


def _standing_text(c, faction: str | None) -> str:
    if not faction:
        return "open to every pilot"
    v = U.standing(c, faction)
    mood = ("banned from docking" if v <= U.DOCK_BAN else "hostile" if v < 0 else
            "trusted" if v >= U.GOOD_STANDING else "neutral")
    return f"your standing {v:+.2f} ({mood})"


def hub_screen(bot, user: discord.abc.User, note: str | None = None) -> dict:
    """Where you are: the station you're docked at, or open space. Returns kwargs for edit_message / message.edit."""
    from cogs.station import load  # imported here to avoid a circular import
    c, event = load(bot, user.id)
    note = "\n".join(n for n in (event, note) if n) or None
    if not c:
        others = bot.db.benched(user.id)
        items = [NavButton("create", label="Create Character", emoji="✨", style=discord.ButtonStyle.success, row=1,
                           disabled=len(others) >= MAX_CHARACTERS),
                 NavButton("how", label="How to Play", emoji="📖", row=1)]
        text = "Port Calder is hiring. Press **Create Character** to sign a merc contract."
        if others:
            items.insert(0, character_select(others))
            text = "Pick one of your characters to play, or make a new one."
        return image_screen(render_title(), nav_view(*items), note=note, filename="title.png", text=text)
    pending = story_pending(c)
    if pending:  # a Juno chapter you cleared but haven't read: it comes first, wherever you open the menu
        return story_screen(0, note, chapter=pending)
    if c.transit:
        return transit_screen(c, note)
    if U.pinned(c):  # 🚨 jumped while flying from the website: the fight waits here
        return ambush_wait_screen(c, note)
    if c.docked:
        if INV.overrun(c.docked):
            return invasion_screen(c, note)
        return _docked_screen(bot, user, c, note)
    return _space_screen(bot, user, c, note)


XENO = discord.Color.from_rgb(120, 230, 90)
_TICK = itertools.count()  # the alert ticker moves on one item every time a station or space screen is drawn


def alerts(now: float) -> list[str]:
    """What's happening in the Reach right now: invasions first, then market news."""
    from game import market as MK
    out = []
    inv = INV.state(now)
    if inv.get("station"):
        sid = inv["station"]
        out.append(f"🦠 **Xeno alert:** {STATIONS[sid]['name']} in {SYSTEMS[STATIONS[sid]['system']]['name']} is overrun "
                   f"({INV.stage(inv)[1]}). Dock there to fight.")
    elif inv.get("news"):
        out.append(inv["news"][0]["text"])
    inc = INC.state(now)
    for band, x in INC.active(inc):
        out.append(INC.describe(band, x))
    if inc.get("news") and not INC.active(inc):
        out.append(inc["news"][0]["text"])
    for e in sorted(MK.events(now), key=lambda e: -e["start"])[:4]:
        out.append(("📈 " if e["kind"] == "shortage" else "📉 ") + e["headline"])
    out.append("🗨️ " + LORE.rumour(random.Random(int(now // 600))))  # a new rumour every 10 minutes
    return out


def ticker_line(now: float | None = None) -> str | None:
    """One alert, a different one each time a screen is drawn: '📰 1/3 · ...'."""
    items = alerts(time.time() if now is None else now)
    if not items:
        return None
    i = next(_TICK) % len(items)
    return f"📰 {i + 1}/{len(items)} · {items[i]}"


def invasion_screen(c, note: str | None = None) -> dict:
    """An overrun station: no services, just the fight to take it back."""
    st = INV.state()
    sid = st["station"]
    key, name, need = INV.stage(st)
    site = INV.site(st)
    s = SYSTEMS[STATIONS[sid]["system"]]
    lines = [f"🦠 **The Xeno hold {STATIONS[sid]['name']}.** Alarms, emergency lights, something moving in the vents. "
             "Every service is down until the station is retaken.", "",
             *INV.describe(st), "",
             f"⚔️ **Next: {name}** · enemies around **level {site['level']}** · pays **{site['bounty']:,} Cr** each, "
             f"SP and Xeno Tissue" + (" · the Brood Queen, with escorts for bigger squads" if key == "reactor" else ""),
             f"-# On foot, as a squad (pilots docked here can join). Every win moves the liberation on for everyone. "
             f"Killing the queen frees the station and raises your standing with its faction. If nobody does it by "
             f"<t:{int(st['fade'])}:f>, the navy will (and pays nobody). A wipe counts as death.",
             f"-# {s['name']} system · security {U.sec_label(s['sec'])}"]
    items = [NavButton("inv_fight", label=f"Fight: {name.split(' ', 1)[1]}"[:80], emoji="⚔️",
                       style=discord.ButtonStyle.danger, row=0)]
    if c.flags.get("rustwing") and U.active_ship(c):
        items.append(NavButton("undock", label="Undock", emoji="🚀", style=discord.ButtonStyle.success, row=0))
    items += [NavButton("mlog", label="Mission log", emoji="📜", row=1),
              NavButton("grp", "pilot", label="Character", emoji="🧑", row=1),
              NavButton("news", label="Newswire", emoji="📰", row=1),
              NavButton("hub", label="Refresh", emoji="🔄", row=1)]
    return embed_screen(f"🦠 {STATIONS[sid]['name']}: OVERRUN", "\n".join(lines), nav_view(*items), note, XENO)


@action("inv_fight")
async def _inv_fight(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    if not c.docked or not INV.overrun(c.docked):
        return await show(interaction, lambda: hub_screen(bot, interaction.user, "❌ This station isn't overrun."))
    site = INV.site(INV.state())
    ok, msg = await bot.get_cog("BattleCog").open_lobby(interaction.channel, interaction.user, interaction,
                                                         menu=True, site=site)
    note = (f"⚔️ The fight for **{site['name']}** is on in {msg}, with any party members docked here."
            if ok else f"❌ {msg}")
    await show(interaction, lambda: hub_screen(bot, interaction.user, note))


log = logging.getLogger(__name__)
_RIDES: set[asyncio.Task] = set()  # keeps the live transit updaters from being garbage collected


def ambush_wait_screen(c, note: str | None = None) -> dict:
    """Pirates caught you while you flew from the website: they're holding you until you fight here."""
    a = c.flags["ambush"]
    body = (f"🚨 **{a['name']}** in {SYSTEMS[c.location]['name']}!\n\n"
            "They caught you while you were flying from the website and have you tackled: you can't warp, dock or "
            "jump until you deal with them. Fights are played here in Discord.")
    return embed_screen("🚨 Tackled", body, nav_view(NavButton("face", label="Fight them", emoji="⚔️",
                                                              style=discord.ButtonStyle.danger, row=0)),
                        note, discord.Color.from_rgb(240, 90, 90))


@action("face")
async def _face(interaction: discord.Interaction, arg: str):
    from cogs.minigames import resolve  # imported here to avoid a circular import
    from cogs.station import load  # imported here to avoid a circular import
    bot = interaction.client
    c, note = load(bot, interaction.user.id)
    if not c or not U.pinned(c):
        return await _hub(interaction, note or "")
    if in_squad(bot, interaction.user.id):
        return await show(interaction, lambda: hub_screen(bot, interaction.user, "❌ " + SQUAD_HOLD))
    c.ambush = c.flags.pop("ambush")
    await resolve(interaction, c, note)


def transit_screen(c, note: str | None = None) -> dict:
    """The autopilot at work: each jump of the trip, the one you're in, and when you get there."""
    t, now = c.transit, time.time()
    if t.get("kind") == "warp":
        ship = U.active_ship(c)
        hull = U.HULLS[ship["hull"]]["name"] if ship else "ship"
        body = (f"🌌 Warping to **{t['name']}** in {SYSTEMS[t['from']]['name']}\n\n"
                f"Landing <t:{int(t['legs'][-1]) + 1}:R>\n"
                f"-# Flying your {hull}. Bigger hulls warp slower; 🚀 warp modules and rigs speed it up. "
                "This screen updates when you land.")
        return embed_screen("🌌 In warp", body, nav_view(NavButton("hub", label="Refresh", emoji="🔄", row=0)), note,
                            class_color(c.class_info))
    names = [SYSTEMS[t["from"]]["name"]] + [SYSTEMS[s]["name"] for s in t["path"]] + (
        [STATIONS[t["station"]]["name"]] if t.get("station") else [])
    lines = []
    for i, end in enumerate(t["legs"]):
        leg = f"{names[i]} → {names[i + 1]}"
        if end <= now:
            lines.append(f"✅ {leg}")
        elif i == 0 or t["legs"][i - 1] <= now:
            lines.append(f"🚀 **{leg}** · in warp, out of the gate <t:{int(end) + 1}:R>")
        else:
            lines.append(f"⏳ {leg}")
    start, arrive = t["id"] / 1000, t["legs"][-1]
    frac = max(0.0, min(1.0, (now - start) / max(1.0, arrive - start)))
    bar = "█" * round(14 * frac) + "░" * (14 - round(14 * frac))
    ship = U.active_ship(c)
    hull = U.HULLS[ship["hull"]]["name"] if ship else "ship"
    warp = f" · warp modules -{U.warp_bonus(c):.0%}" if U.warp_bonus(c) else ""
    body = ("\n".join(lines) + f"\n\n`{bar}` arriving <t:{int(arrive) + 1}:R>\n"
            f"-# Flying your {hull}{warp}. This screen updates after each jump; 🔄 Refresh any time.")
    view = nav_view(NavButton("hub", label="Refresh", emoji="🔄", row=0),
                    NavButton("map", label="Star map", emoji="🗺️", row=0))
    return embed_screen("🚀 In transit", body, view, note, class_color(c.class_info))


async def _quiet_edit(interaction: discord.Interaction, screen: dict) -> None:
    try:
        await interaction.edit_original_response(**screen)
    except discord.HTTPException:  # the player moved on, or the 15-minute edit window closed
        pass


def start_ride(bot, interaction: discord.Interaction, c) -> None:
    """Follow a trip that just started: redraw the transit screen after each jump, then show where you arrived
    (and start the fight if a gate camp was waiting)."""
    if not c.transit:
        return
    task = asyncio.create_task(ride(bot, interaction, c.transit["id"]))
    _RIDES.add(task)
    task.add_done_callback(_RIDES.discard)


async def ride(bot, interaction: discord.Interaction, tid: int) -> None:
    from cogs.station import RIDING  # imported here to avoid a circular import
    uid = interaction.user.id
    RIDING[uid] = tid
    try:
        while True:
            c = bot.db.get(uid)
            if not c or not c.transit or c.transit["id"] != tid:
                return  # switched characters, died, or a later trip took over
            now = time.time()
            nxt = next((end for end in c.transit["legs"] if end > now), None)
            if nxt is None:
                break
            await asyncio.sleep(nxt - now + 0.5)
            c = bot.db.get(uid)
            if not c or not c.transit or c.transit["id"] != tid:
                return
            if c.transit["legs"][-1] > time.time():  # one jump done, more to go
                U.transit_tick(c, time.time())
                bot.db.save(c)
                await _quiet_edit(interaction, transit_screen(c))
        note = U.transit_tick(c, time.time())
        ambush, c.ambush = c.ambush, None
        bot.db.save(c)
    except Exception:
        log.exception("Transit updater failed")
        return
    finally:
        if RIDING.get(uid) == tid:
            RIDING.pop(uid, None)
    if ambush:
        note = "\n".join(n for n in (note, await bot.get_cog("BattleCog").ambush(interaction, ambush)) if n)
    await _quiet_edit(interaction, hub_screen(bot, interaction.user, note))


MAX_CHARACTERS = 3


def character_select(others: list[dict], row: int = 0):
    from game.data import CLASSES
    opts = []
    for o in others:
        info = CLASSES.get(o["cls"], {"emoji": "❔", "name": o["cls"]})
        opts.append(discord.SelectOption(label=o["name"][:100], value=str(o["id"]), emoji=info["emoji"],
                                         description=f"Level {o['level']} {info['name']}"))
    return NavSelect("char_switch", opts, placeholder="Play as…", row=row)


def characters_screen(bot, user, note: str | None = None) -> dict:
    """All your characters (up to 3): switch between them or make a new one."""
    from game.data import CLASSES
    c = bot.db.get(user.id)
    others = bot.db.benched(user.id)
    count = (1 if c else 0) + len(others)
    lines = [f"## 👥 Your characters ({count}/{MAX_CHARACTERS})",
             "-# Each character has its own level, boards, credits, ships and location. Switching is free, "
             "but not in the middle of a fight."]
    if c:
        lines.append(f"▶️ **{c.name}** · Lv {c.level} {c.class_info['emoji']} {c.class_info['name']} · "
                     f"{U.system(c)['name']} · **playing now**")
    for o in others:
        info = CLASSES.get(o["cls"], {"emoji": "❔", "name": o["cls"]})
        lines.append(f"💤 **{o['name']}** · Lv {o['level']} {info['emoji']} {info['name']}")
    if count < MAX_CHARACTERS:
        lines.append(f"-# ✨ You can make {MAX_CHARACTERS - count} more.")
    if note:
        lines += ["", note]
    items = []
    if others:
        items.append(character_select(others))
    items += [NavButton("create", label="New character", emoji="✨", style=discord.ButtonStyle.success, row=1,
                        disabled=count >= MAX_CHARACTERS),
              NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return {"content": "\n".join(lines), "embed": None, "attachments": [], "view": nav_view(*items)}


def _party_button(bot, user, row: int):
    """👥 Party, lit up while you're in one or someone has invited you."""
    from game import party as PARTY
    p = PARTY.party_of(user.id)
    invited = PARTY.invites_for(user.id)
    label = f"Party ({len(p['members'])}/{PARTY.MAX})" if p else "Party invite!" if invited else "Party"
    return NavButton("party", label=label, emoji="👥", row=row,
                     style=discord.ButtonStyle.success if p or invited else discord.ButtonStyle.secondary)


GROUPS = {  # the station screen's group buttons: (label, emoji, what the group screen says)
    "missions": ("Missions", "⚔️", "Fights and jobs at this station, and everything you've signed up for."),
    "trade": ("Trade", "📈", "Buy, sell and swap: with the station, the player market, or a pilot right here."),
    "industry": ("Industry", "🏭", "Build, research, mine and refine, and your 🛠️ Profession board."),
    "ships": ("Ships", "🛸", "Your ships, what's in their holds and in storage here, the 🚀 License board, and every "
                            "ship in the game."),
    "pilot": ("Character", "🧑", "You on foot: your skills, gear and crew, your profile and your party."),
    "help": ("Help", "🗺️", "What there is to do, the full rules, and every guide."),
}


def character_buttons() -> list:
    """🧑 Character: you on foot (the 👥 Party button is added by group_screen)."""
    return [NavButton("grid", label="Skill board", emoji="🧠", style=discord.ButtonStyle.primary),
            NavButton("gear", label="My gear", emoji="🎒", style=discord.ButtonStyle.primary),
            NavButton("crew", label="Crew", emoji="👥", style=discord.ButtonStyle.primary),
            NavButton("card", label="Profile", emoji="🪪"),
            NavButton("standings", label="Factions", emoji="⚖️"),
            NavButton("auto", label="AFK & daily", emoji="🤖", style=discord.ButtonStyle.success)]


def afk_button(c, row: int):
    """🤖 The AFK screen (daily bonus, sorties, selling from afar): green when there's something to collect."""
    import cogs.auto as AUTO
    news = AUTO.has_news(c, time.time())
    return NavButton("auto", label="AFK & daily" + (" ✨" if news else ""), emoji="🤖", row=row,
                     style=discord.ButtonStyle.success if news else discord.ButtonStyle.primary)


def help_buttons() -> list:
    """🗺️ Help: every guide in one place."""
    return [NavButton("guide", label="What can I do?", emoji="🗺️", style=discord.ButtonStyle.primary),
            NavButton("roster", label="Who's active", emoji="🕒"),
            NavButton("earn", label="How to earn", emoji="💰", style=discord.ButtonStyle.primary),
            NavButton("how", label="How to play", emoji="📖"),
            NavButton("statguide", label="Combat on foot", emoji="📘"),
            NavButton("shipguide", label="Ship combat", emoji="🚀"),
            NavButton("prof_howto", "", label="Profession guides", emoji="📘"),
            NavButton("prof_howto", "industry", label="Blueprints & invention", emoji="📘"),
            NavButton("codex", label="Codex of the Reach", emoji="📜"),
            NavButton("web", "leaders", label="Leaderboards (browser)", emoji="🏆")]


def _station_groups(c, st, svc, has_ship, tried: set[str] | None = None) -> dict[str, list]:
    """The buttons inside each station group, only what this station offers (and, for newer pilots, only what
    they've unlocked: see game/unlocks.py)."""
    from game import unlocks as UL
    ok = lambda f: UL.shown(c, f, tried)  # noqa: E731
    pilot = ("WREN", "🤖") if c.flags.get("rustwing") else ("Juno", "🚀")
    missions = [NavButton("quests", label="Story & quests", emoji="📖", style=discord.ButtonStyle.success)]
    if "merc" in svc:
        here = U.system(c)
        floor, band = U.danger_floor(here), U.band_pay(here)
        tag = (f" · LV {max(c.level, floor)} · ×{band:g} pay" if band > 1 else "")  # low/null-sec: tougher, richer
        missions.append(NavButton("deploy", label=f"Merc contract{tag}", emoji="⚔️", style=discord.ButtonStyle.danger))
    if "guild" in svc:
        missions.append(NavButton("contracts", label="Guild jobs", emoji="🏛️", style=discord.ButtonStyle.danger))
    if ok("sim"):
        missions.append(NavButton("sim", label="Training simulator" + (" (running)" if c.flags.get("sim") else ""),
                                  emoji="🎮", style=discord.ButtonStyle.success if c.flags.get("sim")
                                  else discord.ButtonStyle.secondary))
    if c.docked and SEC.office(c.docked):
        missions.append(NavButton("secm", label="Security missions", emoji="🎯", style=discord.ButtonStyle.danger))
    if ok("corp_jobs") and (MS.corps_at(st["id"]) or any(m["to"] == st["id"] for m in c.missions)):
        missions.append(NavButton("jobs", label="Corp jobs", emoji="📋", style=discord.ButtonStyle.primary))
    if ok("relics"):
        missions.append(NavButton("relics", label="Relic hunts", emoji="🧭", style=discord.ButtonStyle.primary))
    missions.append(NavButton("mlog", label="Mission log", emoji="📜"))
    if ok("duel"):
        missions.append(NavButton("duel", label="Duel", emoji="🤺"))
    missions.append(NavButton("pilot", label=pilot[0], emoji=pilot[1]))
    trade = []
    if has_ship and "market" in svc:
        trade.append(NavButton("market", label="Market: goods, modules, ships", emoji="📈", style=discord.ButtonStyle.primary))
    elif has_ship and ("shipyard" in svc or "outfit" in svc):
        trade.append(NavButton("modshop", label="Market: modules, ships", emoji="📈", style=discord.ButtonStyle.primary))
    if "market" in svc or c.flags.get("freight"):
        trade.append(NavButton("freight", label="Freight contracts", emoji="🚚", style=discord.ButtonStyle.success))
    if ok("exchange"):
        trade.append(NavButton("exchange", label="Exchange", emoji="🏪"))
    if "outfit" in svc:
        trade.append(NavButton("shop", label="Outfitter", emoji="🛒"))
    if ok("ptrade"):
        trade.append(NavButton("ptrade", label="Trade with a pilot", emoji="🤝"))
    if ok("trade_routes"):
        trade.append(NavButton("web", "trade", label="Trade routes (browser)", emoji="🌐"))
    industry = []
    if has_ship:
        if ok("industry"):
            industry.append(NavButton("industry", label="Industry", emoji="🏭", style=discord.ButtonStyle.primary))
        industry.append(NavButton("mine", label="Mining & Refinery" if "refinery" in svc else "Mining", emoji="⛏️"))
    if ok("prof"):
        industry.append(NavButton("prof", label="Profession board", emoji="🛠️", style=discord.ButtonStyle.primary))
    if ok("colonies"):
        industry.append(NavButton("colonies", label="Colonies", emoji="🌍"))
    if ok("plans"):
        industry.append(NavButton("struct_bps", label="Ship & structure plans", emoji="🚀"))
    if ok("industry"):
        industry.append(NavButton("web", "crafting", label="Crafting tree (browser)", emoji="🌐"))
    if ok("structures"):
        industry.append(NavButton("web", "structures", label="My structures (browser)", emoji="🌐"))
    ships = []
    if has_ship:
        ships += [NavButton("hangar", label="Hangar", emoji="🛸", style=discord.ButtonStyle.primary),
                  NavButton("cargo", label="Cargo", emoji="📦")]
    ships += [NavButton("ship_board", label="License board", emoji="🚀", style=discord.ButtonStyle.primary),
              NavButton("storage", label="Station storage", emoji="📦"),
              NavButton("assets", label="All my stuff", emoji="📋"),
              NavButton("ships", label="Ship catalog", emoji="📖")]
    pilot_g = character_buttons()
    help_g = help_buttons()
    out = {"missions": missions, "trade": trade, "industry": industry, "ships": ships, "pilot": pilot_g,
           "help": help_g}
    return {k: v for k, v in out.items() if v}


def _station_main(bot, user, c, st, svc, has_ship, pending, offers) -> list:
    """The station screen's own buttons: the story when it's waiting, Undock, the map, and the groups."""
    items = []
    if pending:
        items.append(NavButton("story", f"{pending}0", label="Read the story", emoji="📜",
                               style=discord.ButtonStyle.success, row=0))
    elif story_ready(c) and st["id"] == "port_calder":
        items.append(NavButton("pilot", label=f"Juno · chapter {JR.done(c) + 1}/3", emoji="🚀",
                               style=discord.ButtonStyle.success, row=0))
    else:
        from game import quests as QUESTS  # imported here: keeps the menu's imports lean
        ready, offered = QUESTS.ready(c), QUESTS.offered_here(c)
        focus = ready[0] if ready else QUESTS.current(c)
        if focus:  # the story you're on: one green press to its page
            items.append(NavButton("quest", focus, label=QUESTS.button_label(c, focus), emoji="📖",
                                   style=discord.ButtonStyle.success, row=0))
        if offered:  # a quest giver is here with a story you can start
            arc = QUESTS.ARCS[offered[0]]
            items.append(NavButton("quest", offered[0], label=f"New story: {arc['giver']['name']}"[:80],
                                   emoji="📖", style=discord.ButtonStyle.secondary if focus
                                   else discord.ButtonStyle.success, row=0))
    if has_ship:
        items += [NavButton("undock", label="Undock", emoji="🚀", style=discord.ButtonStyle.success, row=0),
                  NavButton("map", label="Star map", emoji="🌌", row=0)]
    if st.get("player") == c.user_id:  # your own Citadel or Fortress
        items.append(NavButton("pos", label="Manage structure", emoji="🏰", style=discord.ButtonStyle.success, row=0))
    ore = sum(n for o, n in c.cargo.items() if n >= 10 and "refine" in COMMODITIES.get(o, {}))
    hot = {"industry": bool(ore and "refinery" in svc), "trade": bool(offers)}
    for key in _station_groups(c, st, svc, has_ship, bot.db.tried(user.id)):
        label, emoji, _ = GROUPS[key]
        if key == "trade" and offers:
            label = f"Trade ({len(offers)} offer{'s' if len(offers) != 1 else ''})"
        if key == "help":
            continue
        items.append(NavButton("grp", key, label=label, emoji=emoji, row=1,
                               style=discord.ButtonStyle.success if hot.get(key) else discord.ButtonStyle.primary))
    items.append(NavButton("grp", "help", label="Help", emoji="🗺️", row=2))
    items.append(NavButton("clone", label="Cloning bay", emoji="🧬", row=2) if "clone" in svc
                 else NavButton("clone_near", label="Find a cloning bay", emoji="🧬", row=2))
    items.append(_party_button(bot, user, 2))
    items.append(NavButton("web", "station", label="Browser", emoji="🌐", row=2))
    items.append(afk_button(c, 2))
    return items


GROUP_FEATURES = {"missions": ["sim", "corp_jobs", "relics", "duel"], "trade": ["exchange", "ptrade", "trade_routes"],
                  "industry": ["industry", "prof", "colonies", "plans", "structures"]}


def group_screen(bot, user, c, key: str, note: str | None = None) -> dict:
    from game import unlocks as UL
    has_ship = bool(c.flags.get("rustwing") and U.active_ship(c))
    if c.docked:
        st = U.station(c)
        tried = bot.db.tried(user.id)
        groups = _station_groups(c, st, set(st["services"]), has_ship, tried)
        where = st["name"]
    else:  # in space: your ships, your pilot, help
        groups = {"ships": [NavButton("hangar", label="Hangar", emoji="🛸", style=discord.ButtonStyle.primary),
                            NavButton("cargo", label="Cargo", emoji="📦"),
                            NavButton("assets", label="All my stuff", emoji="📋"),
                            *([NavButton("colonies", label="Colonies", emoji="🌍")]
                              if UL.shown(c, "colonies", bot.db.tried(user.id)) else []),
                            NavButton("ship_board", label="License board", emoji="🚀", style=discord.ButtonStyle.primary),
                            NavButton("ships", label="Ship catalog", emoji="📖")],
                  "pilot": character_buttons(), "help": help_buttons()}
        where = U.system(c)["name"]
    label, emoji, blurb = GROUPS.get(key, GROUPS["help"])
    buttons = list(groups.get(key, []))
    if key == "pilot":  # 👥 your party, docked or in space
        buttons.append(_party_button(bot, user, 0))
    for i, b in enumerate(buttons):
        b.item.row = i // 4
    buttons.append(NavButton("hub", label="Back", emoji="⬅️", row=4))
    text = f"**{where}**\n{blurb}"
    from game import unlocks as UL
    hint = UL.hidden_note(c, GROUP_FEATURES.get(key, []), bot.db.tried(user.id)) if c.docked else None
    if hint:
        text += f"\n-# {hint}"
    return embed_screen(f"{emoji} {label}", text, nav_view(*buttons), note, class_color(c.class_info))


@action("grp")
async def _grp(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    from cogs.station import load  # imported here to avoid a circular import
    c, note = load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: hub_screen(bot, interaction.user, note))
    await show(interaction, lambda: group_screen(bot, interaction.user, c, arg, note))


def _docked_screen(bot, user, c, note):
    st = U.station(c)
    s = U.system(c)
    svc = set(st["services"])
    held = INC.holding(st["system"]) if not st.get("pos_id") else None
    if held:  # a Xeno incursion holds the system: every service is down until it's broken or moves on
        svc = set()
    has_ship = bool(c.flags.get("rustwing") and U.active_ship(c))
    owner = st["owner"]
    ctl = U.controller(bot.db.influence(c.location))
    title = "PORT CALDER" if st["id"] == "port_calder" else st["name"].upper()
    head = [f"## {title}",
            f"-# {s['name']} system · security {U.sec_label(s['sec'])} · system held by {U.owner_name(ctl)}",
            f"{U.owner_name(owner)} station · {_standing_text(c, owner)}"]
    if U.territory_note(c):
        head.append(U.territory_note(c))
    from game import unlocks as UL
    step = UL.next_step(c, bot.db.tried(user.id))
    if step:
        head.append(f"🧭 **Next:** {step}")
    pending = story_pending(c)
    if pending:
        head.insert(1, "📜 **New story:** press **📜 Read the story** to see what happened.")
    elif story_ready(c):
        n = JR.done(c) + 1
        head.insert(1, f"📡 **Story · Juno's Last Run, chapter {n}/3: {JUNO_CHAPTERS[n - 1][0]}.** "
                       + ("Press **🚀 Juno** to start it. Finishing her story gets you a ship and opens the rest "
                          "of the game." if st["id"] == "port_calder" else "Juno's at **Port Calder** in Teshra."))
    if held:
        head.append("🦠 **Xeno incursion!** A Xeno war fleet holds this system and the station has shut down every "
                    f"service. Undock and break it at the incursion site with a party of {INC.MIN_PARTY}+, or wait: "
                    "it moves on at the daily rollover.")
    if st.get("blurb"):
        head.append(f"> {st['blurb']}")
    if c.flags.get("sim"):
        from game import simulator as SIM  # imported here: keeps the menu's imports lean
        run = SIM.session(c)
        head.append(f"🎮 **In the training simulator** ({SIM.MODES[run['mode']]['name']}): "
                    f"**{SIM.pending(c, time.time()):,} {SIM.MODES[run['mode']]['unit']}** waiting. "
                    "⚔️ Missions → Training simulator to bank it.")
    from game import quests as QUESTS  # imported here: keeps the menu's imports lean
    head += QUESTS.banner(c)
    tick = ticker_line()
    if tick:
        head.append(tick)
    head.append("")
    head += [line for svc_id, line in SERVICE_LINES if svc_id in svc]
    corps = MS.corps_at(st["id"])
    if corps:
        head.append("📋 **Corp jobs**: " + ", ".join(f"{MS.CORPS[k]['emoji']} {MS.CORPS[k]['short']}" for k in corps)
                    + " are hiring (credits and PP)")
    head.append("🧠 **Skill board**: SP for your stats, abilities and class · 🚀 **License board**: LP for "
                "hulls, modules, rigs and piloting skills")
    if has_ship:
        head.append("🚀 **Undock** to fly out: other stations, gates, belts, anomalies and combat sites are in space")
    ore = sum(n for o, n in c.cargo.items() if n >= 10 and "refine" in COMMODITIES.get(o, {}))
    if ore and "refinery" in svc:
        head.append(f"🔥 You have **{ore:,} ore** in your hold: refine it into minerals: 🏭 **Industry** → ⛏️ **Mining & Refinery**.")
    offers = [t for t in bot.db.trades_of(c.user_id) if t["to_id"] == c.user_id and t["station"] == st["id"]]
    if offers:
        head.append(f"🤝 **{len(offers)} trade offer{'s' if len(offers) != 1 else ''}** waiting for you here, from "
                    + ", ".join(sorted({t['from_name'] for t in offers}))
                    + ": open 📈 **Trade** → 🤝 Trade with a pilot.")
    text = "\n".join(head) + "\n\n" + _status_line(c)

    items = _station_main(bot, user, c, st, svc, has_ship, pending, offers)
    if st["id"] == "port_calder":
        png = render_spaceport(c, xp_to_next(c.level))
    else:
        col = FACTIONS[owner]["color"] if owner else s.get("color", (170, 175, 190))
        png = render_station(c, xp_to_next(c.level), st["name"], f"{s['name']}  ·  {U.sec_label(s['sec'])}", col,
                             st["id"], tag=(FACTIONS[owner]["name"] if owner else "Independent", col))
    return image_screen(png, nav_view(*items), note=note, text=text, color=class_color(c.class_info), filename="port.png")


def _space_screen(bot, user, c, note):
    now = time.time()
    s = U.system(c)
    inside = U.in_wormhole(c)
    ex = extras(bot, c, now)
    at = U.here(c, now, **ex)
    sites = U.sites(c, now, **ex)
    gone = [x for x in sites if U.cleared(c, x, now) and not (at and x["id"] == at["id"])]
    sites = [x for x in sites if x not in gone]  # cleared sites drop off your list until they respawn
    others = [p.name for p in bot.db.pilots_in(c.location, exclude=c.user_id)] if inside else []
    stranded = J.stranded(c, now)
    if inside:
        head = [f"## {s['name']}", f"-# Class {s['wh_class']} wormhole space · no local, no stations, no gates · "
                                   f"Sleepers around level {s['level']}", s["blurb"]]
        head.append(f"👁️ On d-scan: {', '.join(others)}" if others else "👁️ D-scan shows no other pilots.")
        if stranded:
            head.append("⚠️ **Stranded:** no known way out and no probes. Send a 🆘 distress call so another pilot "
                        "can bring you bookmarks or probes, or 💥 self-destruct and wake in your clone in known space.")
    else:
        ctl = U.controller(bot.db.influence(c.location))
        head = [f"## {s['name']}", f"-# In space · security {U.sec_label(s['sec'])} · held by {U.owner_name(ctl)}"]
        if s.get("blurb"):
            head.append(f"> {s['blurb']}")
        if U.territory_note(c):
            head.append(U.territory_note(c))
    head.append(f"📍 You're at **{at['name']}**." if at else "📍 You're drifting between sites.")
    head.append(_ship_hp_line(c))
    if at and at["kind"] == "combat" and at.get("level") and U.active_ship(c):
        dot, word = U.fight_odds(c, at["level"])
        head.append(f"⚔️ Enemy ships around **level {at['level']}** · your {U.active_ship(c)['name']} is rated "
                    f"level {U.ship_level(c)}: {dot} **{word}** for it solo (squads make it easier).")
        head += U.site_intel(c, at, at["level"], s)
    run = c.mining if c.mining and c.mining.get("afk") else None
    if run and U.afk_ganked(c, now):
        head.append(f"{U.GANK_MSG} Your lasers stopped when they jumped you, with **{U.afk_units(c, now):,} "
                    f"{COMMODITIES[run['ore']]['name']}** cut: it goes into your hold when you turn to fight. "
                    "Bring your 👥 party if you can: members in the system join the fight.")
    elif run and at and run["site"] == at["id"]:
        ends = int(run["start"] + U.AFK_MAX_HOURS * 3600)
        head.append(f"🤖 **Auto-mining** {COMMODITIES[run['ore']]['name']}: about **{U.afk_units(c, now):,}** cut so far "
                    f"(banked when you stop or warp off; the lasers shut down <t:{ends}:R>).")
    hidden = U.hidden_sigs(c, now)
    head.append(f"📡 **{J.probes(c)}** probes aboard · {hidden} unresolved signature{'s' if hidden != 1 else ''} here"
                if hidden or inside else f"📡 **{J.probes(c)}** probes aboard · no signatures here")
    from game import security as SEC
    toward = {}  # gate -> your missions that way
    for m, gate, jumps in SEC.elsewhere(c):
        where = SYSTEMS[m["system"]]["name"]
        if gate:
            toward.setdefault(gate, []).append(m)
            head.append(f"🎯 Your mission **{m['name']}** is in **{where}**, {jumps} jump{'s' if jumps != 1 else ''} away: "
                        f"take the **{SYSTEMS[gate]['name']} gate**. Its site shows up in the warp list once you're there.")
        else:
            head.append(f"🎯 Your mission **{m['name']}** is in **{where}** (in known space).")
    for m in SEC.active(c):
        if m["system"] == c.location:
            head.append(f"🎯 Your mission **{m['name']}** is here: warp to **🎯 {m['name']}** and engage.")
    from game import quests as QUESTS  # imported here: keeps the menu's imports lean
    head += QUESTS.banner(c)
    story_gates = QUESTS.gates_toward(c)
    tick = ticker_line()
    if tick:
        head.append(tick)
    head.append("")
    for kind, label in SITE_GROUPS:
        group = [x for x in sites if x["kind"] == kind]
        if not group:
            continue
        names = []
        for x in group:
            name = x["name"]
            if kind == "station":
                name += f" ({FACTIONS[x['owner']]['emoji'] if x['owner'] else 'indep.'})"
                if "clone" in (STATIONS.get(x.get("station")) or {}).get("services", []):
                    name += " 🧬"
                if INV.overrun(x.get("station")):
                    name += " 🦠 **overrun**"
            if U.cleared(c, x, now):  # only the site you're sitting at is still listed once cleared
                name += " ✅ cleared"
            if x.get("level") and kind == "combat":
                name += f" · {U.fight_odds(c, x['level'])[0]} Lv {x['level']}"
            if kind == "gate" and x["to"] in toward:
                name += " 🎯"
            if kind == "gate" and x["to"] in story_gates:
                name += " 📖"
            if x.get("quest"):
                name = "📖 " + name
            names.append(f"**{name}**" if at and x["id"] == at["id"] else name)
        if inside and kind == "belt":
            label = "Gas clouds"
        head.append(f"{SITE_ICON[kind]} **{label}**: " + " · ".join(names))
    if gone:
        head.append(f"-# ✅ {len(gone)} site{'s' if len(gone) != 1 else ''} you cleared here "
                    f"{'are' if len(gone) != 1 else 'is'} gone from your list until "
                    f"{'they respawn' if len(gone) != 1 else 'it respawns'} (anomalies daily, other sites after "
                    f"{U.CLEARED_HOURS} hours, derelicts when they drift off).")
    text = "\n".join(head) + "\n\n" + _status_line(c)

    items: list[discord.ui.Item] = []
    opts = [discord.SelectOption(label=(("📖 " if x.get("quest") else "") + x["name"]
                                        + (" 🎯" if x.get("to") in toward else "")
                                        + (" 📖" if x.get("to") in story_gates else ""))[:100], value=x["id"],
                                 emoji=SITE_ICON[x["kind"]],
                                 description={"station": "Dock, trade, take jobs",
                                              "gate": "Toward your security mission: " + ", ".join(
                                                  m["name"] for m in toward[x["to"]]) if x.get("to") in toward
                                              else "Jump to the next system",
                                              "belt": "Mine ore · " + U.belt_note(c.location, x.get("ore", ""), now)
                                              if x["kind"] == "belt" else "",
                                              "ore": "Rich ore: mining pays ×2 (yours for the day)",
                                              "combat": ((f"Your L{x['mission_level']} security mission"
                                                          if x.get("mission") else f"Ship fight · pays ×{x.get('pay', 1) * U.band_pay(U.system(c)):g}")
                                                         + (f" · enemy Lv {x['level']}, {U.fight_odds(c, x['level'])[1]} "
                                                            "for your ship" if x.get("level") else ""))
                                              if x["kind"] == "combat" else "",
                                              "relic": "Hack it for loot, once a day",
                                              "signature": "Jump through to " + J.label(x["sig"]["to"])
                                              if x["kind"] == "signature" else "",
                                              "moon": "Anchor a structure, or visit yours",
                                              "wreck": "Loot what's left before it breaks up",
                                              "derelict": (f"{(x['derelict'].get('size') or '').capitalize()} wreck on foot · enemy Lv "
                                                           f"{EXP.enemy_level(c, x['derelict'])}: loot, survivors, danger")
                                              if x["kind"] == "derelict" else "",
                                              "unknown": "Something's out here. Go and see",
                                              "contact": "Help them, shake them down, or rob them",
                                              "planet": "A settlement needs help on the ground",
                                              "relic_hunt": "Only you know it's here: dig it out",
                                              "world": ("Your colony: manage it" if x["planet"] in PL.colonies(c)
                                                        else f"Claim it for a colony · output ×{PL.danger(c.location)}")
                                              if x["kind"] == "world" else ""}[x["kind"]])
            for x in sites if not at or x["id"] != at["id"]][:25]
    if opts:
        items.append(NavSelect("warp", opts, placeholder="Warp to…", row=0))
    if at:
        k = at["kind"]
        done = U.cleared(c, at, now)
        if k == "station":
            fee = U.dock_fee(c)
            if fee:  # 🛃 a faction that dislikes you: dock only by paying
                items.append(NavButton("dock_pay", label=f"Pay {fee:,} Cr docking fee"[:80], emoji="🛃",
                                       style=discord.ButtonStyle.danger, row=1, disabled=c.gold < fee))
            else:
                items.append(NavButton("dock", label=f"Dock at {at['name']}"[:80], emoji="🛬",
                                       style=discord.ButtonStyle.success, row=1))
        elif k == "gate":
            items.append(NavButton("jump", label=f"Jump to {SYSTEMS[at['to']]['name']} ({U.jump_cost(c)} Cr)",
                                   emoji="🌀", style=discord.ButtonStyle.success, row=1))
        elif k in ("belt", "ore"):
            playing = bool(c.game) and c.game["site"] == at["id"]
            if run and run["site"] == at["id"] and U.afk_ganked(c, now):
                items.append(NavButton("afk_stop", label="Fight the gankers", emoji="⚔️",
                                       style=discord.ButtonStyle.danger, row=1))
            elif run and run["site"] == at["id"]:
                items.append(NavButton("afk_stop", label="Stop auto-mining and bank the ore", emoji="🤖",
                                       style=discord.ButtonStyle.success, row=1))
            else:
                items.append(NavButton("mine_go", label="Back to the lasers" if playing else "Mine here", emoji="⛏️",
                                       style=discord.ButtonStyle.success, row=1))
                if not playing:
                    items.append(NavButton("afk_go", label="Auto-mine (slow)", emoji="🤖", row=1))
        elif k == "combat":
            items.append(NavButton("engage", label=("Cleared today" if at.get("anomaly") else "Cleared: pirates regroup soon")
                                   if done else "Land and fight (on foot)" if at.get("landing")
                                   else f"Engage (party of {at['min_party']}+)" if at.get("min_party")
                                   else "Engage", emoji="⚔️",
                                   style=discord.ButtonStyle.danger, row=1, disabled=done))
        elif k == "relic":
            playing = bool(c.game) and c.game["site"] == at["id"]
            items.append(NavButton("hack_go", label="Back to the hack" if playing else "Stripped today" if done else "Hack it",
                                   emoji="🔐", style=discord.ButtonStyle.primary, row=1, disabled=done and not playing))
        elif k == "wreck":
            items.append(NavButton("loot", label="Loot the wreck", emoji="⚙️", style=discord.ButtonStyle.success, row=1))
        elif k == "contact":
            items.append(NavButton("pir", at["contact"]["id"], label="Hail them", emoji="📻",
                                   style=discord.ButtonStyle.primary, row=1))
        elif k == "unknown":
            items.append(NavButton("unk", at["unk"]["id"], label="Investigate", emoji="❔",
                                   style=discord.ButtonStyle.primary, row=1))
        elif k == "world":
            mine = at["planet"] in PL.colonies(c)
            items.append(NavButton("col" if mine else "world", at["planet"] if mine else "",
                                   label="Your colony" if mine else "Claim this planet", emoji="🌍",
                                   style=discord.ButtonStyle.success, row=1))
        elif k == "relic_hunt":
            items.append(NavButton("rdig", at["hunt"], label="Dig out the relic", emoji="🏺",
                                   style=discord.ButtonStyle.success, row=1))
        elif k in ("derelict", "planet"):
            from game import expeditions as EX
            aboard = EX.run(c)  # (not "inside": that's whether you're in a wormhole, used below)
            gone = EX.done(c, (at.get("derelict") or at.get("call"))["id"]) and not aboard
            items.append(NavButton("exp", label="Back inside" if aboard else "Already explored" if gone
                                   else "Go aboard" if k == "derelict" else "Go down to help",
                                   emoji="🔦" if k == "derelict" else "🪂", style=discord.ButtonStyle.danger,
                                   row=1, disabled=gone))
        elif k == "signature":
            items.append(NavButton("wh_enter", at["sig"]["id"], label="Jump through", emoji="🌀",
                                   style=discord.ButtonStyle.danger, row=1))
        elif k == "moon":
            t = at.get("tower")
            if t and t["owner"] == c.user_id:
                items.append(NavButton("pos", label=f"Your {P.size(t)['name']}", emoji="🏰",
                                       style=discord.ButtonStyle.success, row=1))
            elif not t:
                kits = [k for k, s in P.SIZES.items() if c.cargo.get(s["kit"])]
                for k in kits or ["outpost"]:
                    items.append(NavButton("pos_anchor", f"{at['moon']}-{k}", label=f"Anchor {'an' if P.SIZES[k]['name'][0] in 'AEIOU' else 'a'} {P.SIZES[k]['name']}",
                                           emoji="🏰", style=discord.ButtonStyle.primary, row=1, disabled=not kits))
    if inside and stranded:
        items += [NavButton("sos", label="Distress call", emoji="🆘", style=discord.ButtonStyle.danger, row=1),
                  NavButton("sd", label="Self-destruct", emoji="💥", style=discord.ButtonStyle.danger, row=1)]
    elif inside and others and (J.known(c, now) or J.probes(c) > 1):
        items.append(NavButton("share", label="Share bookmarks & probes", emoji="🤝", row=1))
    if c.cargo.get(COL.ITEM) and not inside:
        items.append(NavButton("colony_use", label="Fly to the Hive Coordinates", emoji="🪺",
                               style=discord.ButtonStyle.danger, row=2, disabled=bool(COL.usable_here(c, now))))
    if c.cargo.get(BC.ITEM) and not inside:
        items.append(NavButton("beacon_light", label="Light the Xeno Lure Beacon", emoji="🛸",
                               style=discord.ButtonStyle.danger, row=2, disabled=bool(BC.usable_here(c))))
    items += [NavButton("map", label="Star map", emoji="🌌", row=3),
              NavButton("grp", "ships", label="Ships", emoji="🛸", row=3),
              NavButton("scan_here", label=f"Launch probe ({J.probes(c)} left)", emoji="📡",
                        style=discord.ButtonStyle.primary, row=3, disabled=not J.probes(c)),
              NavButton("mlog", label="Mission log", emoji="📜", row=3),
              NavButton("grp", "pilot", label="Character", emoji="🧑", row=4),
              NavButton("grp", "help", label="Help", emoji="🗺️", row=4),
              NavButton("web", "station", label="Browser", emoji="🌐", row=4),
              afk_button(c, 4)]
    if QUESTS.active(c):  # your current story: one press to its page
        a = QUESTS.current(c)
        items.append(NavButton("quest", a, label=QUESTS.button_label(c, a), emoji="📖",
                               style=discord.ButtonStyle.success, row=2))
    where = at["name"] if at else "between sites"
    sub = (f"Class {s['wh_class']} wormhole  ·  {where}" if inside else f"{U.sec_label(s['sec'])}  ·  {where}")
    png = render_station(c, xp_to_next(c.level), s["name"], sub, s.get("color", (140, 160, 255)),
                         c.location if not inside else "wormhole", wormhole=inside,
                         view=at["kind"] if at else "open")
    return image_screen(png, nav_view(*items), note=note, text=text, color=class_color(c.class_info), filename="space.png")


def standings_screen(bot, c, note: str | None = None) -> dict:
    """The three factions, where you stand with each, and who holds which system."""
    lines = ["The three powers of the Reach form a triangle: each is at war with the next. A job for one raises your "
             "standing with it, **lowers** it with its enemy, and raises it a little with the third. At "
             f"**{U.DOCK_BAN}** or worse, a faction's stations won't dock you without a 🛃 docking fee ({U.DOCK_FEE:,} Cr per point below 0). At **+{U.GOOD_STANDING}** or better you "
             "get its perk, and every point above 0 is 1% off at its stations (up to 10%).", ""]
    fields = []
    for fid, f in FACTIONS.items():
        target, third = U.triangle(fid)
        v = U.standing(c, fid)
        bar = "█" * int(max(0, v)) + "░" * (10 - int(max(0, v))) if v >= 0 else "▓" * int(-v) + "░" * (10 - int(-v))
        perk = "✅ perk active" if U.good_standing(c, fid) else f"perk at +{U.GOOD_STANDING}"
        fields.append((f"{f['emoji']} {f['name']} · {v:+.2f}",
                       f"`{bar}` {_standing_text(c, fid)} · {perk}\n*\"{f['motto']}\"*\n{f['blurb']}\n"
                       f"⚔️ At war with {FACTIONS[target]['emoji']} {FACTIONS[target]['short']} · "
                       f"hunted by {FACTIONS[third]['emoji']} {FACTIONS[third]['short']}\n🎁 {f['perk']}"))
    control = []
    for sid, sysd in SYSTEMS.items():
        inf = bot.db.influence(sid)
        total = sum(inf.values()) or 1
        ctl = U.controller(inf)
        split = " ".join(f"{FACTIONS[k]['emoji']}{v / total:.0%}" for k, v in sorted(inf.items(), key=lambda kv: -kv[1]))
        control.append(f"{FACTIONS[ctl]['emoji'] if ctl else '·'} **{sysd['name']}** · {split}")
    fields.append(("🗺️ Who holds the Reach",
                   "\n".join(control) + "\n-# Every guild job you finish shifts influence in that system. The holder's "
                                        "jobs there pay +10% SP. 🏠 Systems held by a faction that likes you (standing "
                                        "+2) give 5% off and 25% cheaper repairs. ⚠️ Systems held by one that dislikes "
                                        "you (-1 or worse) have more gate camps and pirates, and at -3 its stations "
                                        "there turn you away."))
    items = []
    offer = U.reparation_offer(c)
    if offer:
        fac, debt = offer
        f = FACTIONS[fac]
        lines.append(f"🏛️ **Reparations:** you're docked with the {f['emoji']} {f['name']} at **{-debt:+.2f}**. Pay "
                     f"**{U.REPARATION // 10:,} Cr per +0.1** to mend it, up to neutral (0). Each point you mend "
                     f"also cuts their 🛃 docking fee by {U.DOCK_FEE:,} Cr.")
        steps = [s for s in (0.1, 0.5, 1.0) if s < debt] + [debt]
        items.append(NavSelect("reparations", [discord.SelectOption(
            label=(f"Back to neutral: +{s:.2f}" if s == debt else f"+{s:.1f} standing")[:100], value=f"{s:.2f}",
            emoji="🏛️", description=f"{int(round(s * U.REPARATION)):,} Cr"[:100]) for s in steps],
            placeholder=f"🏛️ Pay reparations to the {f['short']}…", row=0))
    elif any(U.standing(c, fid) < 0 for fid in FACTIONS):
        lines.append("🏛️ **Reparations:** dock at a station of a faction that dislikes you (pay the 🛃 docking fee "
                     "if they won't let you in) and pay them here to mend your standing.")
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=1))
    view = nav_view(*items)
    return embed_screen("⚖️ Factions and standing", "\n".join(lines), view, note, fields=fields)


def story_screen(page: int, note: str | None = None, chapter: str = "i") -> dict:
    """One page of a story (i = the intro, a/b = after Juno's chapters 1 and 2, l = her last run), with a button
    to the next page. The last page of a Juno chapter marks it read (story_done)."""
    pages = STORY_PAGES.get(chapter, INTRO)
    page = max(0, min(page, len(pages) - 1))
    title, body = pages[page]
    last = page == len(pages) - 1
    finish = {"i": NavButton("pilot", label="Talk to Juno", emoji="🚀", style=discord.ButtonStyle.success),
              "a": NavButton("story_done", "1", label="Talk to Juno", emoji="🚀", style=discord.ButtonStyle.success),
              "b": NavButton("story_done", "2", label="Talk to Juno", emoji="🚀", style=discord.ButtonStyle.success),
              "l": NavButton("story_done", "3", label="Take command", emoji="🛸", style=discord.ButtonStyle.success)}
    nxt = finish.get(chapter, finish["i"]) if last else NavButton("story", f"{chapter}{page + 1}", label="Next",
                                                                    emoji="➡️", style=discord.ButtonStyle.primary)
    items = [nxt] if page == 0 else [NavButton("story", f"{chapter}{page - 1}", label="Back", emoji="⬅️"), nxt]
    if not last and chapter == "i":
        items.append(NavButton("pilot", label="Skip", emoji="⏭️"))
    juno = (page > 0) if chapter == "i" else (page <= 1 if chapter == "l" else page == 0)
    png = render_story(title, page, len(pages), juno=juno)
    return image_screen(png, nav_view(*items), note=note, text=body, filename="story.png")


def pilot_screen(c) -> dict:
    """Talking to Juno by the ship (or, after her last run, the ship's AI)."""
    wren = bool(c.flags.get("rustwing"))
    cid = JR.chapter(c)
    run = []
    if cid:
        n = JR.number(cid)
        here = c.docked == "port_calder"
        run = [NavButton("contract_go", cid, label=f"Fight with Juno ({n}/3): {JUNO_CHAPTERS[n - 1][0]}"[:80],
                         emoji="⚔️", style=discord.ButtonStyle.danger, disabled=not here)]
    view = nav_view(
        *run,
        NavButton("pilot", label="Talk more", emoji="💬", style=discord.ButtonStyle.success),
        NavButton("story", "i0", label="Replay intro", emoji="📜"),
        *([NavButton("story", "a0", label="Chapter 1 story", emoji="📜")] if 1 <= story_seen(c) < 3 else []),
        *([NavButton("story", "b0", label="Chapter 2 story", emoji="📜")] if 2 <= story_seen(c) < 3 else []),
        *([NavButton("story", "l0", label="Juno's last run", emoji="🕯️")] if wren else []),
        NavButton("hub", label="Back to station", emoji="⬅️"))
    who = f"🤖 **{SHIP_AI}**, ship AI of {SHIP}" if wren else f"🚀 **Capt. {PILOT}**, {SHIP}"
    if cid:
        n = JR.number(cid)
        title, brief, _ = JUNO_CHAPTERS[n - 1]
        text = (f"{who}\n📡 **Juno's Last Run · chapter {n}/3: {title}**\n> {brief}\n"
                "-# One fight on foot. Juno fights beside you; friends in Teshra can join the squad. "
                "Pays SP. A wipe counts as death: spend or insure your SP first."
                + ("" if c.docked == "port_calder" else "\n-# Juno's at Port Calder: dock there to go."))
    else:
        text = f"{who}\n> {pilot_line(c.level, wren=wren, c=c)}"
    return image_screen(render_pilot(c), view, text=text, filename="pilot.png")


@action("alerts")
async def _alerts(interaction: discord.Interaction, arg: str):
    """Turn @pings for new missions on this server on or off."""
    if not interaction.guild_id:
        return await interaction.response.send_message("Mission alerts work in a server channel.", ephemeral=True)
    db = interaction.client.db
    on = not db.alerts_on(interaction.user.id, interaction.guild_id)
    db.set_alerts(interaction.user.id, interaction.guild_id, on)
    note = ("🔔 **Mission alerts on.** You'll be @pinged when someone launches a mission here." if on else
            "🔕 **Mission alerts off.** No more pings for new missions here.")
    from cogs.station import load  # imported here to avoid a circular import
    c, _ = load(interaction.client, interaction.user.id)
    if c and not c.docked:  # pressed from the Help group in space: stay there
        return await show(interaction, lambda: group_screen(interaction.client, interaction.user, c, "help", note))
    await show(interaction, lambda: hub_screen(interaction.client, interaction.user, note))


@action("hub")
async def _hub(interaction: discord.Interaction, arg: str):
    await show(interaction, lambda: hub_screen(interaction.client, interaction.user))


@action("story")
async def _story(interaction: discord.Interaction, arg: str):
    chapter = arg[:1] if arg[:1] in STORY_PAGES else "i"
    digits = arg[1:]
    page = int(digits) if digits.isdigit() else 0
    await show(interaction, lambda: story_screen(page, chapter=chapter))


@action("story_done")
async def _story_done(interaction: discord.Interaction, arg: str):
    """The last page of a Juno chapter's story: mark it read, then on to Juno (or, after the ending, the station)."""
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    n = int(arg) if arg.isdigit() else 0
    if story_seen(c) < n <= JR.done(c):
        c.flags["juno_seen"] = n
        if n == 3:
            c.flags["last_run_seen"] = True
        bot.db.save(c)
    nxt = story_pending(c)
    if nxt:
        return await show(interaction, lambda: story_screen(0, chapter=nxt))
    if n == 3:
        return await show(interaction, lambda: hub_screen(bot, interaction.user, AFTER_JUNO))
    await show(interaction, lambda: pilot_screen(c))


AFTER_JUNO = ("🛸 **The Rustwing is yours, and so is the Reach.** What now:\n"
              "• 🚀 **Undock** and fly: every station, gate, belt and site is out in space. Jumps and warps take time.\n"
              "• 🗺️ **Star map**: set a destination. Shipyards for bigger hulls are one jump away in Halcyon Prime, "
              "Aurel and Kessra.\n"
              "• 🚀 **License board**: spend ✨ LP from ship fights on hulls, modules and piloting skills.\n"
              "• 🛸 **Hangar**: ships come as bare hulls. Fit 🔫 lasers to fight and ⛏️ miners to mine. "
              "Yours has a civilian one of each to start.\n"
              "• ⚔️ Combat sites and anomalies pay LP; ⛏️ mining, 💹 trading and 📋 corp jobs pay credits.\n"
              "-# 🟢 High-sec is safe-ish. 🟠 Low-sec (level 20+, pay ×2) and 🔴 null-sec (level 30+, pay ×3) hit much harder and have gate camps.")


@action("pilot")
async def _pilot(interaction: discord.Interaction, arg: str):
    c = interaction.client.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    await show(interaction, lambda: pilot_screen(c))


@action("card")
async def _card(interaction: discord.Interaction, arg: str):
    c = interaction.client.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    await show(interaction, lambda: card_screen(c, nav_view(
        NavButton("prio", label="Combat priority", emoji="⚔️", style=discord.ButtonStyle.primary),
        NavButton("web", "profile", label="Open in browser", emoji="🌐"),
        NavButton("chars", label="Characters", emoji="👥"),
        NavButton("hub", label="Back to station", emoji="⬅️"))))


GUIDE = """**⚔️ Fight on foot** (your character, gear and skills)
🚀 **Juno's Last Run**: the 3-chapter story at Port Calder. Start here: it gets you your first ship.
📖 **Story & quests**: long arcs of 10-15 steps (WREN, the factions, alien threats, every profession) with big rewards at the end. *The green 📖 button on the station, or ⚔️ Missions.*
🪖 **Merc contracts**: quick fights for credits and SP. *Stations with a Merc board.*
🏛️ **Guild jobs**: 3-5 fights in a row, with squadmates. *Stations with a Guild.*
🛰️ **Derelicts**: explore wrecks room by room for loot and survivors. *Found in space; listed in the 📜 Mission log.*
🪐 **Distress calls**: defend a settlement on a planet for its reward. *📜 Mission log.*
🤺 **Duels**: practice fights against other players. *Station → ⚔️ Missions.*
🎮 **Training simulator**: AFK for slow SP or LP, up to 1,000 a day. *Station → ⚔️ Missions.*
👥 **Crew**: a 🧑‍🤝‍🧑 sidekick who fights beside you on foot, and 🛸 specialists aboard your ships. They join from events and stories (start with **Hands on Deck** at Port Calder). *🧑 Character → 👥 Crew.*
👕 **Rare gear**: weapons, armor and head, hands and feet pieces (or their blueprints) drop from wins on foot. *🧑 Character → 🎒 My gear.*

**🚀 Fight in space** (your ship and its fittings)
🛠️ **Fit your ship**: weapons that beat shields or armor, tanks, electronic warfare, drones and a fight style. *🛸 Ships → Hangar · 🗺️ Help → 🚀 Ship combat explains it.*
⚔️ **Combat sites and anomalies**: pirates and drones in every system. Riskier space is tougher and pays more: lowsec fights are level 20+ and pay ×2, nullsec 30+ and ×3, wormholes 40+ and ×3. New pilot? Every highsec system has a 🏴‍☠️ **Pirate patrol** (level 1 to 4) that never runs out: farm it for your first LP.
🎯 **Security missions**: ship fights for a faction. *Faction stations.*
🌀 **Wormhole space**: Sleeper sites, and in the deepest wormholes the Sleeper Citadel Core boss. *Find wormholes with 📡 probes.*
🛡️ **Raid defense**: fight Sleepers attacking your structure.

**💰 Make money without fighting**
⛏️ **Mining**: a mini-game in asteroid belts, or AFK mining. *Refine the ore at stations with a refinery.*
🔐 **Hacking**: crack relic and data sites for loot and blueprints.
📈 **Trading**: buy low, sell high between stations. *Station → 📈 Trade.*
🏢 **Corp jobs**: deliveries and builds. *Station → ⚔️ Missions.*
🚚 **Freight contracts**: haul sealed containers to another station for pay; bigger ships take bigger loads. *Station → 📈 Trade.*
🏭 **Industry**: copy blueprints, research them and build gear and ships, plus invention for Tech II.
🏪 **Exchange and trading**: sell to other players, or trade directly with a pilot at the same station.

**🧭 Explore**
🌌 **Travel**: highsec is safe; lowsec, nullsec and wormholes are riskier and richer.
📡 **Probe scanning**: find wormholes, which move and collapse.
🧭 **Relic hunts**: track down a hidden signal, then dig out the relic for a collector. *Station → ⚔️ Missions.*
🦠 **Xeno invasions**: retake an overrun station on foot with your squad. *📰 Newswire says which one.*
❔ **Unknown signatures**: probe down a random event (flares, wrecks, smugglers, traders, Sleeper probes) and choose what to do. *In space → 📡 Launch probe.*

**🏰 Endgame**
**Structures**: anchor your own Outpost, Citadel or Fortress in wormhole space. Add moon drills, refineries, factories, labs and a Wormhole Generator, and defend it from raids.
**Capital ships**: marauders and titans, built from rare blueprints and deep-wormhole materials.
**Role cruisers**: the Mender (logistics), Whisper (ECM) and Hollow Choir (capacitor warfare), for squads.
**🌀 Tech III**: Sleeper weapons, tanks and charges. Their plans only drop in the deepest fights.

**📈 Grow**: 🧠 Skill board and 👥 Crew (🧑 Character), 🚀 License board (🛸 Ships), 🛠️ Profession board (🏭 Industry), ⚖️ faction standing (🧑 Character).
📖 **Ship catalog** (🛸 Ships): every ship in the game, its specs and how to get it. Plan where you're headed.

-# New? Do Juno's story first, then try Merc contracts and Mining. 📖 How to Play has the full rules."""


EARN = [
    ("💰 Credits (Cr): buy ships, modules, gear and everything else",
     "• **Ship fights** (combat sites, anomalies, security missions, ambushes): the biggest bounties, growing fast "
     "with the enemy level\n"
     "• **Mining** and **gas**: sell ore or refine it into minerals (📈 Market)\n"
     "• **Hacking** relic and data sites, **derelicts**, **distress calls**, **❔ unknown signatures**: loot to sell\n"
     "• **🏴‍☠️ Haulers and miners** in space below 1.0 security: protect them for a fee, or shake them down or rob "
     "them (a crime in high-sec: standing loss and police)\n"
     "• **Corp jobs**, **🧭 relic hunts**, **🦠 Xeno invasion** bounties\n"
     "• **Trading** between stations, **industry** (build and sell, or list on the 🏪 Exchange)\n"
     "• **Merc contracts** pay a little; their real reward is SP"),
    ("🧠 SP: your character on foot (🧠 Skill board, levels, classes)",
     "• **Merc contracts** and **guild jobs** (Station → ⚔️ Missions)\n"
     "• **Derelicts**, **planetary distress calls** and **🦠 Xeno invasions**: every fight on foot\n"
     "• **Juno's Last Run** and the 📖 **story arcs** (one-time fights pay the most)\n"
     "• 🎮 **Training simulator** (any station): slow, up to 1,000 SP or LP a day\n"
     "-# Spend it: unspent SP is lost when you die (unless you're insured)."),
    ("✨ LP: your ships (🚀 License board: hulls, modules, rigs, piloting)",
     "• **Ship fights only**: combat sites, anomalies, security missions, ambushes, Sleeper sites, raid defense\n"
     "• **New pilots:** the 🏴‍☠️ Pirate patrol in every highsec system (level 1 to 4, always there, as often as you like)\n"
     "• More LP for tougher fights and in squads\n"
     "-# Mining, hauling and exploration hulls cost far less LP than warships."),
    ("🛠️ PP: your professions (🛠️ Profession board, in 🏭 Industry)",
     "PP only comes from **jobs** someone hires you for, never just from playing:\n"
     "• ⛏️ Mining · 🏭 Industry · 🔬 Research · 📈 Trade · 🧭 Navigation · 🔐 Hacking · ♻️ Salvaging: "
     "**📋 Corp jobs** (Station → ⚔️ Missions)\n"
     "• 🔭 Exploration: **🧭 relic hunts**, paid when you deliver\n"
     "• 🤝 Diplomacy: **guild jobs**, **security missions** and **distress calls**\n"
     "-# 📘 Profession guides say exactly which job pays which board."),
    ("👥 Crew XP: your crew (🧑 Character → 👥 Crew)",
     "• Once someone has joined you, **20% extra** of every SP, LP and PP you earn goes into your crew XP pool. It's on "
     "top: your own points are never reduced.")
]


def earn_screen(note: str | None = None) -> dict:
    view = nav_view(NavButton("guide", label="What can I do?", emoji="🗺️"),
                    NavButton("prof_howto", "", label="Profession guides", emoji="📘"),
                    NavButton("hub", label="Back", emoji="⬅️"))
    return embed_screen("💰 How to earn Cr, SP, LP and PP", "Four currencies, each for a different part of you.", view,
                        note, fields=EARN)


@action("earn")
async def _earn(interaction: discord.Interaction, arg: str):
    await show(interaction, lambda: earn_screen())


def guide_screen(note: str | None = None) -> dict:
    view = nav_view(NavButton("earn", label="How to earn Cr, SP, LP, PP", emoji="💰", style=discord.ButtonStyle.primary),
                    NavButton("how", label="How to play", emoji="📖"), NavButton("mlog", label="Mission log", emoji="📜"),
                    NavButton("hub", label="Back", emoji="⬅️"))
    return embed_screen("🗺️ What can I do?", GUIDE, view, note)


@action("guide")
async def _guide(interaction: discord.Interaction, arg: str):
    await show(interaction, lambda: guide_screen())


@action("how")
async def _how(interaction: discord.Interaction, arg: str):
    pages = how_pages()
    page = max(0, min(len(pages) - 1, int(arg) if arg.isdigit() else 0))
    items = []
    if page > 0:
        items.append(NavButton("how", str(page - 1), label="Previous", emoji="◀️"))
    if page < len(pages) - 1:
        items.append(NavButton("how", str(page + 1), label="Next", emoji="▶️", style=discord.ButtonStyle.primary))
    items.append(NavButton("guide", label="What can I do?", emoji="🗺️"))
    items.append(NavButton("hub", label="Back", emoji="⬅️"))
    await interaction.response.edit_message(content=None, embed=_how_embed(page), attachments=[], view=nav_view(*items))


@action("create")
async def _create(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    if bot.db.character_count(interaction.user.id) >= MAX_CHARACTERS:
        return await show(interaction, lambda: characters_screen(
            bot, interaction.user, f"❌ You already have {MAX_CHARACTERS} characters. Delete one with `/delete` first."))
    await show(interaction, lambda: class_select_screen(bot, interaction.user.id))


@action("chars")
async def _chars(interaction: discord.Interaction, arg: str):
    await show(interaction, lambda: characters_screen(interaction.client, interaction.user))


@action("char_switch")
async def _char_switch(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    if interaction.user.id in bot.get_cog("BattleCog").busy:
        return await interaction.response.send_message("You can't switch characters in the middle of a fight.",
                                                       ephemeral=True)
    if not arg.isdigit() or not bot.db.switch_to(interaction.user.id, int(arg)):
        return await show(interaction, lambda: characters_screen(bot, interaction.user, "❌ That character is gone."))
    c = bot.db.get(interaction.user.id)
    await show(interaction, lambda: hub_screen(bot, interaction.user, f"👥 Now playing **{c.name}**."))


def ago(seconds: float) -> str:
    """'just now', '12 min ago', '3 h ago', '2 days ago'."""
    if seconds < 90:
        return "just now"
    if seconds < 3600:
        return f"{round(seconds / 60)} min ago"
    if seconds < 86400:
        return f"{round(seconds / 3600)} h ago"
    days = round(seconds / 86400)
    return f"{days} day{'s' if days != 1 else ''} ago"


def roster_screen(bot, c, now: float | None = None) -> dict:
    """🕒 Every pilot and when they last pressed anything in the game."""
    now = time.time() if now is None else now
    rows = bot.db.roster()
    lines = []
    for uid, name, level, at in rows[:40]:
        dot = "⚪" if at is None else "🟢" if now - at < 600 else "🟡" if now - at < 86400 else "⚪"
        when = "not since this list started" if at is None else ago(now - at)
        you = " (you)" if uid == c.user_id else ""
        lines.append(f"{dot} **{name}**{you} · Lv {level} · {when}")
    if len(rows) > 40:
        lines.append(f"…and {len(rows) - 40} more.")
    online = sum(1 for r in rows if r[3] and now - r[3] < 600)
    view = nav_view(NavButton("roster", label="Refresh", emoji="🔄"), NavButton("grp", "help", label="Back", emoji="⬅️"))
    return embed_screen("🕒 Who's active", "\n".join(lines) or "Nobody yet.", view,
                        f"🟢 active in the last 10 minutes ({online}) · 🟡 today · ⚪ longer ago. Counts any button press.")


@action("roster")
async def _roster(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    await show(interaction, lambda: roster_screen(bot, c))


@action("reparations")
async def _reparations(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    try:
        ok, msg = U.reparations(c, float(arg))
    except ValueError:
        ok, msg = False, "Pick an amount."
    if ok:
        bot.db.save(c)
    await show(interaction, lambda: standings_screen(bot, c, ("" if ok else "❌ ") + msg))


@action("standings")
async def _standings(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    await show(interaction, lambda: standings_screen(bot, c))


SQUAD_HOLD = "You're in a fight: stay put until it's over (it plays out in its own thread)."


def in_squad(bot, uid: int) -> bool:
    """In a squad lobby or a fight right now (you can't fly off or start something else)."""
    cog = bot.get_cog("BattleCog")
    return bool(cog and uid in cog.busy)


def _move(fn):
    """An action that changes where you are, then redraws the hub: fn(c) -> (ok, msg)."""
    async def run(interaction: discord.Interaction, arg: str):
        bot = interaction.client
        from cogs.station import load  # imported here to avoid a circular import
        c, _ = load(bot, interaction.user.id)
        if not c:
            return await _hub(interaction, "")
        if in_squad(bot, interaction.user.id):
            log.info("Move refused for %s: still marked in a fight", interaction.user.id)
            return await show(interaction, lambda: hub_screen(bot, interaction.user, "❌ " + SQUAD_HOLD))
        ok, msg = fn(bot, c, arg)
        if not ok:
            log.info("Move refused for %s: %s", interaction.user.id, msg[:120])
            return await show(interaction, lambda: hub_screen(bot, interaction.user, "❌ " + msg))
        await resolve(interaction, c, msg)  # saves, and starts the fight if pirates were waiting
        if c.transit:  # a gate jump: follow the trip live
            start_ride(bot, interaction, c)
    return run


action("warp")(_move(lambda bot, c, arg: U.warp(c, arg, time.time(), **extras(bot, c))))
action("dock")(_move(lambda bot, c, arg: U.dock(c)))
action("dock_pay")(_move(lambda bot, c, arg: U.dock(c, pay=True)))
action("undock")(_move(lambda bot, c, arg: U.undock(c)))
action("jump")(_move(lambda bot, c, arg: U.jump_gate(c, time.time(), random.Random())))


def _scan_here(bot, c, arg):
    found, msg = U.scan(c, time.time(), random.Random())
    if found:
        msg += " Warp to it from the overview."
    return found != [] or msg.startswith("📡"), msg


action("scan_here")(_move(_scan_here))


@action("engage")
async def _engage(interaction: discord.Interaction, arg: str):
    """Start the fight at the combat site or anomaly you're sitting at (with your party, if they're here)."""
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    now = time.time()
    site = U.here(c, now, **extras(bot, c, now))
    if not site or site["kind"] != "combat":
        return await show(interaction, lambda: hub_screen(bot, interaction.user, "❌ Warp to a combat site first."))
    if U.cleared(c, site, now):
        return await show(interaction, lambda: hub_screen(bot, interaction.user, "❌ You've already cleared this one."))
    if not U.armed(c) and not site.get("landing"):  # on foot your gear fights, not your guns
        return await show(interaction, lambda: hub_screen(bot, interaction.user, (
            "❌ No weapons fitted. Dock and fit a laser in the 🚀 Hangar (a Civilian Pulse Laser or Pulse Laser I).")))
    ok, msg = await bot.get_cog("BattleCog").open_lobby(interaction.channel, interaction.user, interaction,
                                                         menu=True, site=site)
    note = (f"⚔️ The fight at **{site['name']}** is on in {msg}, with any party members who are here. "
            "You'll be back here when it's over.") if ok else f"❌ {msg}"
    await show(interaction, lambda: hub_screen(bot, interaction.user, note))


@action("deploy")
async def _deploy(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    ok, msg = await bot.get_cog("BattleCog").open_lobby(interaction.channel, interaction.user, interaction, menu=True)
    note = (f"⚔️ Merc contract is on in {msg}, with any party members docked here. "
            "You'll be back here when the job is done.") if ok else f"❌ {msg}"
    await show(interaction, lambda: hub_screen(bot, interaction.user, note))


@action("grid")
async def _grid(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _hub(interaction, "")
    await show(interaction, lambda: grid_screen(bot, c, full=arg == "full"))


@action("statguide")
async def _statguide(interaction: discord.Interaction, arg: str):
    back = nav_view(NavButton("grid", label="Skill board", emoji="🧠"), NavButton("shipguide", label="Ship combat",
                    emoji="🚀"), NavButton("hub", label="Back", emoji="⬅️"))
    await interaction.response.edit_message(content=None, embeds=guide_embeds(), attachments=[], view=back)


SHIP_GUIDE = (
    "Ship fights are automatic: **your fit is your plan**. Your level, class and gear don't count in space.\n\n"
    "**🛡️ Three layers.** Damage hits 🔵 **shield** first (it slowly recharges), then 🟠 **armor**, then 🟥 **hull**. "
    "Lose the hull and the ship is gone.\n"
    "**⚡ Capacitor** powers lasers and repairers, and refills a little each turn. Cap Batteries hold more and refill "
    "faster. An empty capacitor means weaker lasers and no repairs.\n\n"
    "**🔴 High slots: weapons and miners**\n"
    "🔆 **Lasers**: ×1.3 vs shields, ×0.8 vs armor, extra accuracy, use capacitor.\n"
    "🟡 **Guns**: ×0.8 vs shields, ×1.3 vs armor, extra crits, no capacitor.\n"
    "🚀 **Missiles**: ×0.9 vs shields and armor, ×1.05 vs hull, **can't miss**, no capacitor.\n"
    "Mix kinds and the bonuses average out. Pick the weapon for what you're fighting.\n\n"
    "Also in high slots: ⚡ **Energy Neutralizers** (drain a target's capacitor, -25% damage), **Nosferatus** (steal "
    "capacitor), 🔧 **remote repairers** (mend a squadmate's shield or armor) and a 🛸 **Drone Bay** (drones hit every "
    "turn without guns; area attacks shoot some down).\n"
    "**🔵 Mid slots:** Shield Extender (more shield), Shield Booster (repairs shield, costs capacitor), Cap Battery, "
    "Afterburner (dodge), Targeting Uplink, scanners, and 📡 **electronic warfare**: ECM Jammer (50%: they lose a "
    "turn), Target Painter (next hit crits, more damage taken), Tracking Disruptor (they miss more), 🕸️ Stasis "
    "Webifier (slower, easier to hit).\n"
    "**🟠 Low slots:** Armor Plates (more armor, less cargo), Armor Repairer (repairs armor, costs capacitor), Weapon "
    "Battery (damage), cargo and warp upgrades.\n"
    "**🔧 Rigs:** permanent upgrades, destroyed if you take them off.\n"
    "**💎 Charges:** one per weapon kind, never used up. T1 adds 8% damage; T2 adds 12% and hits one layer harder "
    "(Scorch crystals vs shields, AP rounds vs armor, Rage warheads vs hull).\n\n"
    "**🏳️ Faction hulls:**\n"
    "🔷 **Concord** (armor): lasers +15% damage and 25% less capacitor, armor repairs +25%, remote repairs +25%.\n"
    "🌹 **Compact** (shields, speed): missiles +15%, shield boosts +25%, electronic warfare +15% chance.\n"
    "🔥 **Covenant** (hits hardest): guns +15%, drones +50%, neutralizers and Nosferatus +50%.\n"
    "**🛰️ Know your enemy:** light reavers shield-tank, heavy reavers armor-tank and use webs and neutralizers; "
    "scavengers are all hull; rogue drones shield-tank with lasers; **Sleepers adapt**: they take up to 15% less "
    "from a single weapon type, so mix weapons in wormholes. At a combat site the space screen shows 🛰️ **Intel**; "
    "with Exploration level 3+ it also names the ships and the weapon to bring.\n\n"
    "**🎖️ Role cruisers** (built from plans, friends of the faction only): 🔷 **Mender** (remote repairs +50%), 🌹 "
    "**Whisper** (electronic warfare +25%, 5 mid slots), 🔥 **Hollow Choir** (neutralizers +100%, drones +50%). "
    "Made for squads.\n"
    "**🌀 Tech III (Sleeper tech):** the best weapons, tanks and charges. Never sold: their plans drop only as "
    "copies from the deepest fights (enemy level 23+), and building them takes Sleeper Cores and Voidglass.\n\n"
    "**🎛️ Fight style** (🛸 Hangar, per ship): ⚖️ Balanced · 🔥 Aggressive (hits first, repairs late) · 🛡️ "
    "Defensive (repairs early, jams the hardest hitter) · 🔧 Support (repairs squadmates early). Your ship picks "
    "targets itself: painted ones, then enemy logistics, then whatever your weapons hurt most.\n\n"
    "-# Fit modules in 🛸 Ships → Hangar. Compare hulls in 🛸 Ships → Ship catalog.")


@action("shipguide")
async def _shipguide(interaction: discord.Interaction, arg: str):
    view = nav_view(NavButton("hangar", label="Hangar", emoji="🛸"), NavButton("ships", label="Ship catalog", emoji="📖"),
                    NavButton("statguide", label="On-foot stats", emoji="📘"), NavButton("hub", label="Back", emoji="⬅️"))
    await show(interaction, lambda: embed_screen("🚀 Ship combat", SHIP_GUIDE, view, None,
                                                 discord.Color.from_rgb(120, 170, 255)))


HOW_PAGE = 3500  # Discord allows 4,096 characters in an embed's text: How to Play is split into pages


def how_pages() -> list[str]:
    """How to Play in pages that each fit one embed, split between lines."""
    pages, cur = [], ""
    for line in HOW_TO_PLAY.split("\n"):
        if cur and len(cur) + len(line) + 1 > HOW_PAGE:
            pages.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    return pages + [cur] if cur else pages


def _how_embed(page: int = 0) -> discord.Embed:
    pages = how_pages()
    title = "📖 How to Play" + (f" · page {page + 1}/{len(pages)}" if len(pages) > 1 else "")
    return discord.Embed(title=title, description=pages[page], color=discord.Color.blurple())


class GamePanelView(discord.ui.View):
    """The permanent panel in a channel. It keeps working after the bot restarts (persistent view)."""

    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Play", emoji="🎮", style=discord.ButtonStyle.success, custom_id="rpg:panel:play")
    async def play(self, interaction: discord.Interaction, button: discord.ui.Button):
        await show(interaction, lambda: hub_screen(self.bot, interaction.user), new=True)


class MenuCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="play", description="Open your game screen")
    async def play(self, interaction: discord.Interaction):
        await show(interaction, lambda: hub_screen(self.bot, interaction.user), new=True)

    @app_commands.command(name="setup_panel", description="(Admin) Post the game panel with a Play button here")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def setup_panel(self, interaction: discord.Interaction):
        screen = image_screen(render_title(), GamePanelView(self.bot), filename="title.png",
                              text="Pick a class, squad up with friends and fight across the stars.\n"
                                   "Press **🎮 Play** to open your own screen. Only you can see it.")
        await interaction.channel.send(**for_send(screen))
        await interaction.response.send_message("Panel posted! Pin it so players can find it.", ephemeral=True)


    @app_commands.command(name="usage", description="(Admin) Which buttons players press, over the last week")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def usage(self, interaction: discord.Interaction):
        await interaction.response.send_message(usage_report(self.bot.db, time.time()), ephemeral=True)


def usage_report(db, now: float, days: int = 7) -> str:
    """📊 Button presses over the last week (counts only, no names): what's popular, and what nobody touches."""
    from cogs.common import ACTIONS
    rows = db.usage_report(days, now)
    if not rows:
        return f"📊 No button presses recorded in the last {days} days yet. Check back once people have played."
    lines = [f"📊 **Last {days} days** · press counts and how many players pressed each (Discord, and 🌐 website)"]
    for name, n, players in rows[:30]:
        web = name.startswith("web.")
        lines.append(f"`{n:>5,}` · {players} player{'s' if players != 1 else ''} · {'🌐 ' if web else ''}{name[4:] if web else name}")
    used = {r[0] for r in rows}
    unused = sorted(a for a in ACTIONS if a not in used and not a.startswith(("adm", "dev")))
    if unused:
        lines.append(f"\n**Not pressed by anyone this week** ({len(unused)}): " + ", ".join(unused))
    return "\n".join(lines)[:1990]


async def setup(bot):
    bot.add_view(GamePanelView(bot))  # re-attach the Play button after restarts
    bot.add_dynamic_items(NavButton, NavUserSelect)  # every NavButton keeps working after restarts
    await bot.add_cog(MenuCog(bot))


# ---------------------------------------------------------------- 📜 mission log
def mission_log_screen(bot, c, note: str | None = None) -> dict:
    """Everything you've signed up for, wherever you are: the story, security missions, corp jobs, and raids on
    your structures."""
    now = time.time()
    lines = []
    if story_ready(c):
        lines += ["**📡 Story**",
                  f"🚀 **Juno's Last Run**: chapter {JR.done(c) + 1} of 3. Talk to Juno at **Port Calder**.", ""]
    inv = INV.state(now)
    if inv.get("station"):
        isys = STATIONS[inv["station"]]["system"]
        path = U.route(c.location, isys) if c.location in SYSTEMS else None
        far = ("in this system" if isys == c.location else
               f"{len(path)} jump{'s' if len(path) != 1 else ''} away" if path else "no gate route from here")
        lines += ["**🦠 Xeno invasion**", f"**{STATIONS[inv['station']]['name']}** in {SYSTEMS[isys]['name']} "
                  f"({far}) · {INV.stage(inv)[1]}: dock there to fight.", ""]
    secm = SEC.active(c)
    lines.append(f"**🎯 Security missions** ({len(secm)})")
    if secm:
        away = {m["id"]: (gate, jumps) for m, gate, jumps in SEC.elsewhere(c)}
        for m in secm:
            where = ""
            if m["id"] in away:
                gate, jumps = away[m["id"]]
                where = (f"\n  ↳ {jumps} jump{'s' if jumps != 1 else ''} away: take the **{SYSTEMS[gate]['name']}** "
                         "gate" if gate else "\n  ↳ no route from here")
            else:
                where = "\n  ↳ 🎯 **in this system**: warp to its site"
            lines.append("• " + SEC.describe(m, c) + where)
    else:
        lines.append("None. Security offices post them at faction stations (🎯 on the station screen).")
    lines.append("")
    lines.append(f"**🏢 Corp jobs** ({len(c.missions)})")
    if c.missions:
        for job in c.missions:
            st = STATIONS.get(job.get("to") or job.get("station"), {})
            lines.append(f"• **{job['title']}** for {MS.CORPS[job['corp']]['short']} · 💰 {job['reward']:,} Cr · "
                         f"deliver to **{st.get('name', '?')}** · due <t:{int(job['expires'])}:R>")
    else:
        lines.append("None. Corp jobs are posted on 🏢 **Corp jobs** at stations.")
    alerts = []
    for t in bot.db.towers_of(c.user_id):
        r = t.get("raid", {})
        j = J.JSYS[t["system"]]["name"]
        if r.get("state") == "warned":
            alerts.append(f"• 🚨 **{P.name(t)}** in {j}: Sleeper raid hits <t:{int(r['due'])}:R>")
        elif r.get("state") == "reinforced":
            alerts.append(f"• 🔥 **{P.name(t)}** in {j}: **reinforced**, destroyed <t:{int(r['until'])}:R> "
                          "unless you beat the raid")
    if alerts:
        lines += ["", "**🛡️ Raids on your structures**", *alerts]
    from game import expeditions as EX
    e = EX.run(c)
    if e:
        lines += ["", f"**🔦 On foot now:** {e['name']}, {e['hp']:,}/{e['max']:,} HP, carrying {e['cr']:,} Cr"]

    def way(gate, jumps):
        if jumps == 0:
            return "🎯 **in this system**"
        if jumps < 0 or not gate:
            return "no route from here"
        return f"{jumps} jump{'s' if jumps != 1 else ''}: take the **{SYSTEMS[gate]['name']}** gate"
    from game import relichunt as RH
    lines += ["", f"**🧭 Relic hunts** ({len(RH.active(c))}/{RH.MAX_ACTIVE})"]
    lines += ["• " + RH.describe(h) + f" · due <t:{int(h['deadline'])}:R>" for h in RH.active(c)] or [
        "None. Every station posts relic hunts for explorers (🧭 **Relic hunts** below, while docked)."]
    calls, wrecks = EX.nearby(c, now)
    lines += ["", f"**🪐 Planetary distress calls** ({len(calls)})"]
    for p, gate, jumps in calls:
        lines.append(f"• **{p['settlement']}** on {p['planet']} ({SYSTEMS[p['system']]['name']}): "
                     f"{p['threat_name']} · level {p['level']} · {p['stages']} stages · "
                     f"ends <t:{int(p['until'])}:R>\n  ↳ {way(gate, jumps)}")
    if not calls:
        lines.append("None you haven't answered. New calls come in every few hours.")
    if wrecks:
        lines += ["", "**🛰️ Derelicts within 4 jumps**"]
        for d, gate, jumps in wrecks[:6]:
            lines.append(f"• **{d['name']}** ({d['size']}, level {d['level']}) in {SYSTEMS[d['system']]['name']} · "
                         f"drifts off <t:{int(d['until'])}:R> · {way(gate, jumps)}")
    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:3990] + "…"
    view = nav_view(NavButton("relics", label="Relic hunts", emoji="🧭", disabled=not c.docked),
                    NavButton("guide", label="What can I do?", emoji="🗺️"),
                    NavButton("hub", label="Back", emoji="⬅️"))
    return embed_screen("📜 Mission log", text, view, note, discord.Color.from_rgb(230, 200, 120))


@action("mlog")
async def _log(interaction, arg):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await show(interaction, lambda: hub_screen(bot, interaction.user))
    await show(interaction, lambda: mission_log_screen(bot, c))


def codex_screen(key: str | None = None) -> dict:
    """📜 The Codex of the Reach: the setting's history, one entry at a time."""
    entries = LORE.entries()
    key = key if key in LORE.CODEX else entries[0][0]
    emoji, title, text = LORE.CODEX[key]
    opts = [discord.SelectOption(label=t, value=k, emoji=e, default=k == key) for k, e, t, _ in entries]
    view = nav_view(NavSelect("codex", opts, placeholder="Read another entry…", row=0),
                    NavButton("grp", "help", label="Help", emoji="🗺️", row=1),
                    NavButton("hub", label="Back", emoji="⬅️", row=1))
    footer = f"-# Codex of the Reach · {list(LORE.CODEX).index(key) + 1}/{len(entries)}"
    return embed_screen(f"{emoji} {title}", text + "\n\n" + footer, view, None, LORE_COLOR)


LORE_COLOR = discord.Color.from_rgb(200, 170, 110)


@action("codex")
async def _codex(interaction: discord.Interaction, arg: str):
    await show(interaction, lambda: codex_screen(arg or None))
