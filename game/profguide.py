"""📘 How-to pages for the profession boards: what each profession is, how to do it, and how its PP is earned.

Plain text for Discord embeds (each page stays under Discord's 4,096-character limit; a test checks). Numbers come
from the game's own constants, so the pages can't drift from the rules.
"""
from . import universe as U
from .data import INVENT_BASE, INVENT_CORES, INVENT_FEE, INVENT_PER_LEVEL
from .missions import BOARD_HOURS, DEADLINE_HOURS, MAX_ACTIVE, COURIER_HOURS
from .professions import MAX_RANK, PP_PER_UNIT, PROF_INFO, STARTING_PP
from .relichunt import TIERS

_R = U.COPY_RUNS

OVERVIEW = (
    "There are nine professions, all on one **🛠️ Profession board**, a slice each. Two things matter:\n\n"
    "**🛠️ PP** is what you spend on the board, from one pool, on any profession. PP is a **reward for chores somebody "
    "hires you for**, never for the work itself: mining a belt pays you ore, building pays the thing you built. "
    "Turn that work into a job for somebody and the job pays credits **and** PP. So you always know when you're "
    "earning it.\n"
    "**🎖️ Rank** (1 to " + str(MAX_RANK) + " in each profession) comes from **doing the work**: mining, building, "
    "trading, hacking, scanning, hauling, salvaging, research and standing. The big skills and unlocks need a rank, so "
    "the best mining nodes need you to actually mine.\n\n"
    "**Where PP comes from**\n"
    "📋 **Corp jobs** are the main source. Corporations keep offices at some stations (the station screen lists "
    f"them): ⚔️ **Missions → 📋 Corp jobs**. Each office posts new jobs every {BOARD_HOURS} hours, the same for "
    f"everyone. You can hold {MAX_ACTIVE} at a time, and most are due within {DEADLINE_HOURS} hours. A job pays "
    f"{PP_PER_UNIT * 1:,}-{PP_PER_UNIT * 4:,} PP; the board shows the credits and PP before you take it. 🧭 **Relic "
    "hunts** and 🪐 **distress calls** pay PP too.\n\n"
    "**Each profession** (PP source · what raises its rank)\n"
    + "\n".join(f"{info['emoji']} **{info['name']}**: {info['jobs']}." for info in PROF_INFO.values())
    + f"\n\n**Spending PP:** you start with {STARTING_PP} PP. **📈 Ranked skills** can be bought 5 times (100, 200, "
    "300, 400, 500 PP), **🌀 big skills** and **✴️ unlocks** (new ores, job slots, ship blueprints...) cost 400 to "
    "2,000 PP and need a rank.\n\n"
    "Pick a profession below for how it works."
)

PAGES = {
    "mining": (
        "**What you need:** a ship with mining hardpoints and a mining laser (a Civilian Miner or Miner I, fitted in "
        "the 🛸 Hangar). The free Rustwing mines; a **Prospector** barge mines faster and holds more, and the "
        "Bedrock and Maw are bigger still.\n\n"
        "**Mining:** warp to an asteroid belt and press ⛏️ **Mine**. Each laser cycle cracks one rock: ore runs in "
        "veins, so rich rock sits next to rich rock. Rock that hisses has a **gas pocket** next to it, which burns "
        "your hull and two extra cycles. Belts run dry for the day once they're mined out. **Ore anomalies** (daily "
        f"sites) pay ×{U.ORE_POCKET:g}. Lower security has better ore, more gas and more pirates.\n"
        f"**🤖 Auto-mine** runs your lasers unattended, slower than playing, for up to {U.AFK_MAX_HOURS} hours.\n\n"
        "**Refining:** ore is worth more as minerals. Dock at a station with a refinery (🏭 Industry → ⛏️ Mining & "
        "Refinery) and refine it in batches of 10. Minerals sell on the market and feed 🏭 Industry.\n"
        "**Gas** is harvested in wormhole space with gas ships (Siphon, Mistcaller, Vortex), and moon materials "
        "come from a structure's Moon Drill.\n\n"
        "**PP:** ⛏️ **Ferrocline** jobs ask you to deliver ore or minerals to their office. Mine it, or buy it, "
        "and bring it in.\n"
        "**Rank:** mining ore yourself (by hand counts double what auto-mining does).\n"
        "**The board:** more yield, new ore types (Korvium, Aetherite), better refining, gas harvesting, more laser "
        "cycles."
    ),
    "industry": (
        "**Blueprints come in two kinds.**\n"
        "📘 **Original:** bought at an industry office (🏭 Industry → buy plans). It **can't build anything**. You "
        "keep it forever and use it to make copies and to research.\n"
        "📄 **Copy:** made from an original. Each build uses one **run** and the copy is gone when the runs run out. "
        f"Runs per copy: {_R['goods']} for goods and supplies, {_R['upgrade']} for modules, {_R['charge']} for "
        f"charges, {_R['gear']} for gear, {_R['rig']} for rigs, {_R['hull']} for ships, {_R['capital']} for "
        "capital ships.\n\n"
        "**Step by step**\n"
        "1. **Buy the original** at an industry office.\n"
        f"2. **Copy it** (Copy, research or invent…). A copy costs {U.COPY_FEE:.0%} of the original's price per run "
        f"and takes {U.COPY_TIME:.0%} of one build's time per run.\n"
        "3. **Get the materials** into that station's 📦 storage or your hold: minerals from refining ore or the "
        "market, plus moon materials, gas or salvage for advanced plans. The 🌐 Crafting tree page shows where "
        "every material comes from.\n"
        "4. **Build** from the copy. The job runs in real time.\n"
        "5. **Collect:** the product goes into **that station's storage**, even if you've flown off.\n\n"
        "Everything is tied to the station: the copy, the materials and the product all sit at the station where "
        "you run the job.\n\n"
        "**🔬 Research** (the Research board) makes an original cheaper and faster to build from, and copies keep "
        "its level. **🧪 Invention** turns a Tech I copy into a **Tech II** copy; Tech II parts can't be bought "
        "anywhere. Both are on the 🔬 Research page.\n"
        "Tech II builds need the **Advanced Industry** node and moon materials. **Tech III** plans only drop as "
        "copies from the deepest fights, and need Sleeper materials.\n\n"
        "**Selling:** list what you build on the 🏪 Exchange. NPC buyers slowly take things priced near their "
        "crafted value, and other pilots buy the rest.\n\n"
        "**PP:** 🏭 **Halvorsen-Teague** build orders: build what they ask for and deliver it. Tech II orders pay "
        "the most.\n"
        "**Rank:** every manufacturing job you finish.\n"
        "**The board:** cheaper materials, faster jobs, more build slots (Mass Production, Factory Floor) and "
        "Advanced Industry."
    ),
    "research": (
        "Research works on blueprint **originals** (📘), in the same 🏭 Industry screen: **Copy, research or "
        "invent…**. Copying, research and invention share your **science slots** (1 to start; Second and Third "
        "Laboratory add more).\n\n"
        "**🔬 Research levels**\n"
        f"Each level saves **{U.RESEARCH_ME:.0%} materials** and **{U.RESEARCH_TE:.0%} build time** on everything "
        f"built from that plan. Levels go to {U.RESEARCH_MAX} (Advanced Research raises the cap). Each level costs "
        "Data Cores and credits, and the higher levels cost and take more. **Copies keep the "
        "original's level**, so research the original once and every copy after it is better.\n\n"
        "**🧪 Invention: how you get Tech II**\n"
        "No office sells Tech II plans. You invent them:\n"
        f"1. Make a **Tech I copy** of the matching plan (Pulse Laser for Pulse Laser II, and so on).\n"
        f"2. Have **{INVENT_CORES} Data Cores** in your hold (hack relic and data sites, or buy them).\n"
        f"3. Pick **Invent** on the copy. It costs a fee ({INVENT_FEE:.0%} of the Tech II plan's value) and uses "
        "one run of the Tech I copy.\n"
        f"4. It works about **{INVENT_BASE:.0%}** of the time, **+{INVENT_PER_LEVEL:.0%} per research level** of "
        "the copy. So research the original first: a level 5 copy invents more often.\n"
        "5. **Success:** a Tech II copy with 1 or 2 runs (rigs 1). **Failure:** the Data Cores are gone.\n"
        "6. Build it in 🏭 Industry. That needs the Industry board's **Advanced Industry** node, plus zydrine and "
        "moon materials.\n\n"
        "Tech II copies also drop now and then from fights and hacking. **Tech III** plans can't be invented: "
        "they drop only as copies from enemy level 23+, in the deepest wormholes and nullsec.\n\n"
        "**PP:** 🏭 **Halvorsen-Teague research commissions**: deliver a copy of a plan researched to the level "
        "they ask for. Buy the original, research it, copy it, hand in the copy. You keep the original.\n"
        "**Rank:** every research, copy or invention job you finish.\n"
        "**The board:** faster and cheaper research, more science slots, Precision Research and Advanced Research."
    ),
    "trade": (
        "**The market** (📈 Trade → Market) has a price for every good at every station, and prices differ from "
        "system to system. Buy where it's cheap, haul it, sell where it's dear.\n"
        "**Instant** buys and sells cost a small spread. **Orders** let you name your price and wait for it "
        "(a small broker fee up front). Selling pays a sales tax.\n"
        "**Big trades move the price:** buy a lot and the price climbs as you buy, sell a lot and it sinks. "
        "Prices recover over a few hours.\n"
        "**📰 News** on the market screen announces shortages (prices up) and gluts (prices down) a few hours "
        "ahead: that's where the money is.\n"
        "The 🌐 **Trade routes** page lists the best buy-here, sell-there runs right now.\n\n"
        "A bigger hold makes bigger trips: the Mule and the freighters are built for it. Lowsec and nullsec routes "
        "pay more, and pirates know it.\n\n"
        "**PP:** 📦 **Lantern Line procurement** jobs: buy the goods they want (anywhere) and deliver them to the "
        "office that posted the job.\n"
        "**Rank:** what you sell on the market.\n"
        "**The board:** lower tax and fees, better prices, bigger orders, and markets you can see from afar."
    ),
    "navigation": (
        "Navigation is getting there: gate jumps, routes, fuel and staying out of gate camps.\n\n"
        "**Travel:** pick a destination on the 🌌 Star map and autopilot jumps you there gate by gate. The lower "
        "the security, the likelier a **gate camp** when you jump in.\n\n"
        f"**PP:** 📦 **Lantern Line courier runs**. Take sealed crates to another station within {COURIER_HOURS} "
        "hours. You need the cargo space, and you put up **collateral**, refunded when you deliver. Die on the way "
        "or run late and Lantern Line keeps it. Longer and riskier routes pay more credits and PP.\n\n"
        "**Rank:** gate jumps with cargo in your hold.\n"
        "**The board:** faster jumps, less fuel, fewer gate camps and better odds of slipping past one."
    ),
    "hacking": (
        "**What you need:** a ship (any ship), and a relic or data site: daily anomalies in most systems, "
        "and plenty in wormhole space.\n\n"
        "**The hacking game:** your virus starts at the edge of the grid and spreads one node at a time. "
        "🔥 **Firewalls** burn coherence, ➕ **restore nodes** give some back, 💾 **caches** hold loot, and the "
        "💠 **core** holds the most. Empty nodes tell you how far the core is. Run out of coherence and the cache "
        "locks you out. Pirates can show up while you work.\n"
        "Loot is data cores, neural lattice and, in dangerous space, Sleeper relics. **Riskier space pays more:** "
        "×1 in highsec, ×1.6 in lowsec, ×2.2 in nullsec, ×3 in wormholes.\n"
        f"Hacks also drop blueprints: {U.BP_DROP_HACK[0]:.0%} of the time, or {U.BP_DROP_HACK[1]:.0%} if you crack "
        "the core. Better scan strength gives your virus more coherence.\n\n"
        "**PP:** 🔐 **Quietus** jobs for data cores, neural lattice and Sleeper relics: deliver what they ask for "
        "to their office.\n"
        "**Rank:** every hack: cracking the core counts most.\n"
        "**The board:** tougher viruses, firewall bypasses, more loot and an extra core roll."
    ),
    "exploration": (
        "**Probes:** 📡 **Launch probe** in space resolves hidden signatures: wormholes, and the signal of a relic "
        "you're hunting. **Scan strength** (your ship, survey scanners and this board) makes each probe count for "
        "more. Explorer hulls like the Wayfinder are built for it.\n\n"
        "**Wormholes** lead into J-space: Sleepers, gas, moons and structures. They shift and collapse, so bring "
        "probes to find your way out.\n\n"
        "**🧭 Relic hunts** (📜 Mission log → Relic hunts, while docked): a collector wants a relic. Its signal is "
        "only visible to you, so nobody can follow you. In its system, each probe firms up the fix.\n"
        + "\n".join(f"• **{t['name']}**: scan strength {t['min_scan']:.1f}+ · about {t['pay']:,} Cr" for t in TIERS.values())
        + "\nThen dig it out: **brush** is slow and gentle, **chisel** is fast but rough, **brace** shores up the "
        "chamber. A seismic reading warns of the next tremor (it's sometimes wrong). You can't die, but a collapse "
        "crushes the relic. Bring it back to the station that posted the hunt.\n\n"
        "**❔ Unknown signatures:** most systems hide 0-2 one-off events, new every 4 hours. Probe them down "
        "(faint ones with any scanner, weak ones need 1.2+, ghost ones 2.0+), warp in and choose what to do. Some "
        "choices lean on a profession (Hacking, Navigation, Exploration, Salvaging, Diplomacy) and succeed more "
        "often as your rank in it goes up. They pay no PP.\n\n"
        "**Intel:** at Exploration rank 3, combat sites tell you which ships you'll face and what weapon to bring.\n\n"
        f"**PP:** paid when you **deliver** a relic: {2 * PP_PER_UNIT:,} / {4 * PP_PER_UNIT:,} / {6 * PP_PER_UNIT:,} "
        "PP by signal.\n**Rank:** each signature your probes resolve.\n"
        "**The board:** stronger probes, pinpoint scanning, longer wormhole stays and Sleeper archaeology."
    ),
    "salvaging": (
        "Every ship fight you win leaves wrecks: **salvaged parts**, and **reaver tags** from Reaver ships. They go "
        "into your hold with the rest of the loot. Salvage sells on the market and feeds some 🏭 Industry plans.\n\n"
        "**PP:** 🔐 **Quietus** jobs for salvaged parts and reaver tags: deliver what they ask for to their "
        "office.\n**Rank:** the salvage you recover from wrecks.\n"
        "**The board:** more salvage per wreck, salvage drones that strip extra parts, tougher cargo pods, more "
        "reaver tags in lowsec, and Sleeper salvage in wormholes."
    ),
    "diplomacy": (
        "Three factions (🔷 Halcyon Concord, 🌹 Vashti Free Compact, 🔥 Ashen Covenant) are at war in a triangle. "
        "Work for one and your **standing** with it rises, while its enemy likes you less. Good standing opens perks "
        "and better jobs; bad standing gets you refused at the docks. ⚖️ **Factions** (🧑 Character) shows where you "
        "stand.\n\n"
        "**PP:** answering 🪐 **distress calls** on planets (more for each fight), and corp jobs.\n"
        "**Rank:** standing you gain, from 🏛️ **guild jobs** and 🎯 **security missions**.\n"
        "**The board:** more standing per job, less lost with enemies, better prices with friends, and more sway."
    ),
}


def page(pid: str) -> tuple[str, str]:
    """(title, text) of a how-to page; pid "" is the overview."""
    if pid in PAGES:
        info = PROF_INFO[pid]
        return f"📘 How to: {info['emoji']} {info['name']}", PAGES[pid] + f"\n\n-# {info['jobs']}."
    return "📘 How professions work", OVERVIEW
