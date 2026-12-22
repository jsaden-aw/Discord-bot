# Nebulizer: a space RPG Discord bot

A multiplayer space RPG for Discord. Every screen is a **drawn picture** with buttons under it, and pressing
a button redraws the same message, so it plays like a little game window. Pick a class, squad up with friends
in auto-playing battles and grow your character across a big shared **skill board** (216 nodes).
See [DESIGN.md](DESIGN.md) for the game rules.

![Skill board](docs/grid-preview.png)

## Classes and licenses
You pick one of 4 starting classes. Every class (the 4 starters plus 4 advanced ones) has a **class license**
on the board: a passive plus 2 abilities. You start with your own license in the middle. The other licenses sit
on the **outer rim**, 9-16 nodes away, so unlocking a second class is a long SP grind; behind each one are a few
rare nodes (two "III" stat nodes and a mastery passive) you can only reach through it. You can hold **3** licenses.
Board nodes cost **SP**: stats 100, abilities 250, passives 400, class licenses 1,000. SP is only ever spent here.

**Levels come from the board.** There's no injecting and no XP: your level is worked out from the total SP you've
spent on the skill board (level 2 at 50 SP spent, level 5 at 500, level 10 at 2,250, no cap), and every level
adds your class's stat growth on top of the nodes themselves. Enemies and mission pay scale with that level.
**Reset board** (on the skill board) refunds every SP you spent for 250 Cr + 50 Cr per level, which drops your
level until you spend it again, and lets you pick a new starting class from the original four.

| License | Passive | Abilities |
|---------|---------|-----------|
| 🛡️ Vanguard · Bulwark | 10% less damage, 25% counter-attack | Provoke, Shield Bash (can stun) |
| 💉 Medic · Triage | +25% healing, heals remove a debuff | Nano-Patch (+Regen), Combat Stims |
| 💻 Hacker · Exploit | +15% damage per different debuff on the target, debuffs last longer | Corrode, Static Field |
| 🎯 Gunner · Deadeye | every hit builds Focus (+CRIT/+ACC) | Precision Shot, Paint Target (Marked) |
| 🔧 Engineer · Overclock *(advanced)* | buffs last longer, gadgets +30% | Sentry Turret, Sticky Charge |
| 🔮 Psion · Resonance *(advanced)* | debuffs you apply get +50% stacks | Mind Spike (Confuse), Psychic Rupture |
| 🗡️ Shade · Shadowstep *(advanced)* | start every fight in Stealth | Smoke Bomb (Blind), Eviscerate |
| ⚜️ Warden · Aegis *(advanced)* | your whole side takes 10% less damage | Mirror Ward (Reflect), Sanctuary |

**Stats:** HP, ATK, TECH, DEF, SPD, plus CRIT, CRIT DMG, ACC, EVA and RES. A hit lands with 90% + ACC − EVA;
RES is the chance to shrug off a debuff. Each class has its own stat growth per level, i.e. per step of SP spent on the board (`growth` in
`data/classes.json`). **Statuses** (`data/statuses.json`) stack, e.g. Blind is −1% hit chance per stack up to 50,
and many are *primers* that other abilities cash in (Static → Overload, Chill → Frozen → Psionic Shatter,
Bleed → Eviscerate, Prone → Pile Driver, Fuel → fire). The in-game 📘 **Stats & statuses** screen lists them all.

## How players use it
1. An admin runs **`/setup_panel`** once in a channel. That posts a permanent title card with a
   🎮 **Play** button. Pin it!
   Rare finds (Tech II and better blueprints, Tech II modules, rare gear, hacking jackpots) are announced in
   the channel the finder is playing in.
   **`/usage`** (admins only, only you see it) lists which buttons players pressed in the last week, and which
   nobody touched: counts only, no names.
   New pilots see a smaller game: advanced buttons (Exchange, industry, colonies, structures and so on) appear as
   they level up (everything by level 15, and anything they've used before stays), and the station screen shows
   one 🧭 **Next** hint at a time until about level 20.
2. A player presses **Play** and gets a private screen only they can see:
   - ✨ **Create Character**: the class picker shows all four classes. Press a class to inspect it, then **Confirm & name**.
   - The **station screen** lists what this station offers, one line per service, with your level, credits,
     LP and pending SP underneath. Its buttons: the green 📖 story you're on, 🚀 Undock and 🌌 Star map, then five
     groups and a help row:

     | Group | Inside |
     |---|---|
     | ⚔️ Missions | Story & quests, merc contracts, guild jobs, security missions, corp jobs, relic hunts, training simulator, mission log, duels, Juno/WREN |
     | 📈 Trade | market, 🚚 Freight contracts, 🏪 Exchange, Outfitter, trade with a pilot, trade routes |
     | 🏭 Industry | industry jobs, mining & refinery, 🌍 Colonies, 🛠️ Profession board, ship & structure plans, crafting tree |
     | 🛸 Ships | Hangar, cargo, 🚀 License board, station storage, ship catalog |
     | 🧑 Character | 🧠 Skill board, 🎒 My gear, 👥 Crew, profile, factions, party |
     | 🗺️ Help | What can I do?, How to earn, How to play, combat on foot, ship combat, profession and blueprint guides, the Codex, leaderboards |

     The 🧬 Cloning bay and 👥 Party are on the station screen itself. In space, the 🛸 Ships, 🧑 Character and
     🗺️ Help groups are on the space screen.
   - Your **character card** shows your hero, stats, SP, LP, credits and loadout.
   - ⚔️ **Deploy**: starts the fight in the channel straight away, with any party members who've caught up.
     The battle then plays out as a picture that redraws every round (HP bars, buffs, debuffs, combat log).
   - 🧠 **Skill board**: a zoomed picture around your part of the board (🗺️ **Whole board**
     shows all of it). Pick a glowing node from the menu to unlock it. 📘 **Stats & statuses** explains everything.
   - 👥 **Parties**: invite up to 3 players. They fly to you, follow your jumps and join your fights automatically.
   - 🤖 **AFK & daily** (station screen, 🧑 Character, or the website's /auto page; `game/sorties.py`, `game/daily.py`):
     the AFK way to play. 🗓️ *Collect everything* claims a daily bonus (credits and SP by level, +10% a day of streak
     up to 7) and finished industry jobs. *Sorties* send your docked ship out for 1-8 hours on a patrol (credits and
     LP, about 4 fights an hour), mining (3/4 of auto-mining), salvage, survey (probes; credits and Relic Marks)
     or 🚚 haul freight (empty hold, credits for up to 2,500 m³ of it: ~800-3,300 Cr an hour in high-sec);
     low/null-sec pay ×2/×3 but pirates may send it home early and damaged (never destroyed). 📡 Goods stored at other
     stations can be sold from anywhere for a 5% remote broker fee. Doing things by hand always pays more.
   - 🧭 **The Pilot's Path**: after Juno, Dockmaster Ilsa Varn at Port Calder gives 12 short steps that each have you try
     one feature (security mission, selling, the Skill board, refining, building, parties, scanning, trading, colonies,
     wormholes) and unlock its menus early with a 🔓 message. Party, colony and wormhole steps can be skipped. Every
     feature still unlocks by level anyway (`game/unlocks.py`).
   - 📖 **Story & quests**: 17 arcs of 10-15 steps (WREN, each faction, alien threats, every profession), each
     ending with a unique ship you can rebuy afterwards. Steps finish by themselves when you arrive, dock or do the
     work, and every step says where to go (`data/quests/*.json`, `game/quests.py`).
   - 👥 **Crew** (🧑 Character, `game/crew.py`): nobody is hired, they join from events (derelict survivors, saved
     settlements, haulers you protect, Xeno colonies) and stories. 🧑‍🤝‍🧑 **Sidekicks** (up to 4, bring one) fight on
     foot with one class's part of the Skill board at half stats; 🛸 **ship crew** (8 specialist roles, ranks 1-10)
     serve aboard a ship, with crew slots by hull size (1 on a frigate up to 10 on a titan). Crew never die. 20%
     extra of every SP, LP and PP you earn becomes crew XP.
   - 🎮 **Training simulator** (⚔️ Missions): AFK at a station for slow SP or LP, up to 1,000 a day.
   - 🌍 **Colonies** (🏭 Industry, or the Colonies page on the website): every system has 2–3 planets in the warp
     list. Warp to one and press Claim (60k Cr, ×2 low-sec, ×3 null-sec), pick a station in that system, and its
     extractors deliver raw planet materials into your hangar there on their own; a processing plant turns pairs
     into a trade good. Low-sec makes ×2 and null-sec ×3. Programs run 5 days, then press Restart from anywhere.
     Claims are personal: other pilots can settle the same planet. One colony, plus one at 🏭 Industry ranks 3, 6 and 9.
     Planet goods are building materials: Fuel Cells and Cryo Compound go into fuel blocks; Alloy Plating,
     Superconductors and Polymer Resin into structure kits and add-ons, Tech II/III modules, marauders and titans;
     Bio-Serum into Med Gel, Trauma Kits and Stim Packs (which now make more per run); Polymer Resin into armor and clothing.
     NPC markets buy colony goods but never sell them: they only come from players' colonies.
   - 🚀 **License board** (🛸 Ships): spend LP on a node for every hull,
     every module and rig (T1, then T2, then the advanced rigs) and piloting skills (damage, accuracy, crits,
     speed, evasion, HP, armour). Each faction has its own branch whose skills only work in its hulls:
     🛡️ Concord has lasers, armor and remote repair, 🔥 Covenant autocannons, drones and the hardest hits,
     🪽 Compact missiles, shields and speed. Each faction also has a ranked skill per hull size (Concord
     Frigate, Concord Cruiser ... Concord Titan) that boosts those specialities in those hulls. Ranked skills
     can be bought 5 times. Pick a node to see what it does and unlock it.
   - **Three kinds of points:** 🧠 **SP** (skill points) from **ground missions** buys 🧠 **Skill board** nodes
     (every SP spent there also raises your level); ✨ **LP** from **ship fights** buys 🚀 **License board**
     nodes; 🛠️ **PP** (profession points) from **corp jobs** buys profession board nodes.
   - ⚔️ **Merc contracts**: one fight on foot on a station deck or planet (your ship doesn't help), pays
     credits and **SP**. Enemies come from the system you're in.
   - 🚀 **Ship fights**: combat sites, anomalies, ambushes and wormhole enclaves add your ship's combat stats
     and pay credits and **LP** (25 solo, about 38/75/100 each in squads of 2/3/4, more in harder sites).
   - 🛠️ **Hangar**: switch ships, fit parts, buy hulls and parts (🔒 = you need its License board node). You can
     buy any part, but fitting it needs its node. The Lancer, Mule, Prospector and Wayfinder are free to fly.
     Faction frigates, battlecruisers, battleships, marauders and titans are sold only at that faction's
     shipyards with standing +2. Titans never fit a wormhole.
   - 🏛️ **Guild jobs**: 3-5 fights in a row (the last one is an elite) that pay **SP**: a few fights' worth
     for your level, more for harder jobs and squads. HP and status effects carry over; between fights each player can use 🧪 supplies.
     Each system posts its own jobs (`data/contracts.json`).
   - 🧬 **Cloning bay**: buy **insurance** that keeps up to 2,500 SP (150 Cr) or 10,000 SP (300 Cr) unspent through one death, and
     move your clone (free) to where you want to wake up. When your squad is wiped you die: unspent SP is lost
     (beyond your insurance), but your level and board nodes never are. In a ship fight your ship is destroyed with its
     cargo (die on foot and the ship is flown back to your clone instead); each cargo stack has a 50% chance to survive in part in a **wreck** that floats for 2 hours and that
     anyone can loot. Lose your last ship and the clone vats issue a free **Calder Skiff**.
   - 🛒 **Outfitter** and 🎒 **My Gear**: buy weapons, armor, clothing and supplies with credits
     (`data/items.json`). Rare head, hands and feet pieces and their blueprints drop only from wins on foot
     (`data/wardrobe.json`, built by `tools/gen_wardrobe.py`; `game/wardrobe.py`).
   - **Juno's Last Run.** From level 1, talk to 🚀 **Juno** at Port Calder (scaled to your level): three story fights on foot with Juno
     fighting beside your squad (her briefing changes each chapter). In the third she's killed taking down
     Kaelen Voss, and each crew member on that chapter gets her ship, the Rustwing, which opens the rest:
   - 🚀 **Undock**: a system isn't one station. Out in space the overview lists its stations (faction-owned or
     independent), jump gates, asteroid belts, daily **anomalies** (combat sites paying ×1.6, rich ore pockets
     mining ×2, relic caches to hack once a day), fixed combat sites and any wormhole signatures. Warp to one,
     then Dock, Jump, Mine, Engage, Analyze or Enter. Gate jumps drop you at the next system's gate, in space.
   - ⚖️ **Factions**: the Halcyon Concord 🔷, Vashti Free Compact 🌹 and Ashen Covenant 🔥 form a triangle, each
     at war with the next. Guild jobs at a faction's station raise your standing with it, drop it with its enemy
     and nudge it up with the third, and shift influence in that system; whoever has the most influence holds
     it. Standing +2 unlocks the faction's perk (Concord: half-price clone insurance, Compact: no sales tax,
     Covenant: +25% guild SP), every point above 0 is 1% off at its stations, and at −5 its stations refuse to dock you
     (`data/factions.json`) unless you pay a 🛃 docking fee (10,000 Cr per point below 0; also at −3 on its own
     turf). Docked there, 🏛️ **reparations** (⚖️ Factions, or the website's station page) buy back standing with
     that faction only: 5,000 Cr per +0.1, up to neutral.
   - 🌌 **Star map**: jump between 22 systems through gates (fuel costs credits); rings show who holds each one.
     Each faction has its own high-sec home (Concord 5 systems in the west, Compact 4 in the north-east,
     Covenant 4 in the south-east). The homes only meet through low-sec borders, with a null-sec core in the middle. Highsec is safer; lowsec and
     nullsec have tougher hostiles, better ore and more wormholes (`data/universe.json`).
   - 📈 **Market** (`game/market.py`): prices are shared by everyone and drift all the time (waves of 9 h, 41 h
     and a week), exports lean ~10% cheap and imports ~12% dear, and there is a 6% spread each side plus 4%
     sales tax, so most hauls on most days don't pay. What pays:
     - **📰 Newswire events**: a shortage (×1.35-1.9) or glut (×0.5-0.75) of one item in one system, every
       6 hours, lasting 18-54 h, rumored 4 h ahead. Catch one and a haul can clear +50% or more.
     - **Station trading**: place **buy orders** below the market and **sell orders** above it (5 at once,
       1.5% broker fee). They fill over hours as NPC traders come through; buys land in the station hangar.
     - **Intel**: you only know the prices in systems you've docked at, as of when you were there.
     - **Pressure**: dumping a big load drops the price as you sell (and buying pushes it up); it recovers
       with a 6-hour half-life, so huge single trades don't work.
   - ⛏️ **Mining** is a mini-game on a 4×5 rock face: each laser cycle mines one rock (barren, thin, good or
     rich). Ore runs in veins, gas pockets burn extra cycles. Refine ore into minerals at a refinery.
   - 🔐 **Hacking** relic sites is a mini-game too: open nodes next to ones you've opened; numbers show the
     distance to the core, firewalls burn your virus's coherence, caches and the core pay out.
   - 🏴‍☠️ **Pirates**: the lower the security, the likelier a **gate camp** when you jump in, and the faster
     pirates show up while you mine or hack. Either way it's a fight: you get a few seconds to try to warp off, and party members nearby come along.
   - 🎖️ **Class combos**: every pair and trio of class licenses has its own title (`data/class_combos.json`).
   - 🏭 **Industry**: buy blueprints, run timed manufacturing jobs from minerals in your hold: supplies, gear,
     ship upgrades and rigs, even ships (`data/blueprints.json`).
   - 🛸 **Hangar**: buy ships at shipyards, fit swappable **upgrades** and permanent **rigs** (pulling a rig
     destroys it). Your active ship adds its combat stats to you in every fight (`data/ships.json`).
   - 📡 **Wormhole space** (`game/jspace.py`): 30 J-systems (10 each of Class 1-3) joined by wormholes that open
     and collapse on their own, the same for everyone. Each J-system has a **static** that always leads to the
     same kind of space, plus **wandering** wormholes every few hours (16-24 h each) between J-systems or into
     ◌ systems of the Reach. You only see what you **scan down with scanner probes** (sold at markets, used up
     per scan). When a wormhole collapses you stay put: find another way out. With no probes and no known exit
     you're **stranded**: send a 🆘 distress call (posts in the channel) so another pilot can fly in and press
     🤝 to share bookmarks and spare probes, or 💥 self-destruct and wake in your clone in known space.
     Inside: Sleepers (level 40+, ×3 pay), Sleeper relic sites, and things known space doesn't have: **gas clouds**
     (Hollow Gas, Ember Haze, Veil Mist; need the Gas Harvesting node) and **moons**.
   - 🏰 **Control towers** (`game/pos.py`): only in wormhole space, one per pilot and one per moon. Haul in a
     Control Tower Kit (30,000 Cr, 1,000 m³: Mule or Prospector) and fuel blocks (160 Cr each; an Outpost burns 3/h, a Citadel 6/h, a Fortress 12/h, +1/h per add-on: about
     35k Cr a day for a full Citadel, 70k for a full Fortress). While fueled the moon
     drill mines its moon's material into the tower hangar (Lunar Silicates 10/h, Cobaltine 6/h, Moon Ichor 4/h),
     the hangar keeps your goods safe, and the clone bay can hold your clone so you wake up there when you die.
     Out of fuel, it's offline: no drill, and you wake in known space. Gas and moon materials sell in the Reach
     and build fuel blocks and the Gravimetric and Fire Control rigs.
   - 📋 **Corp jobs** (`game/missions.py`, `data/corps.json`): four independent corps post 3 jobs per station
     every 8 hours (the same for everyone). ⛏️ Ferrocline wants ore and minerals, 🏭 Halvorsen-Teague wants
     things manufactured, 📦 Lantern Line wants goods procured, 🔐 Quietus wants salvage and relics. They pay
     credits and **PP**; hold 3 at a time, 48 h deadline.
   - 🚚 **Freight contracts** (`game/freight.py`): every market station posts a board (same for everyone, new
     every 4 hours) of parcels (200-400 m³), loads (1.5-2.5k), bulk (6-8k) and heavy freight (20-40k m³) to a
     market 1-6 jumps away. Nothing to buy: put up collateral (1.5× the pay), load the containers and dock at the
     destination within 24 h to be paid (≈ 3-8k / 15-45k / 50-110k / 150-300k Cr; ×2 through low-sec, ×3 through
     null-sec) plus Navigation PP. Hold 3 at a time. Lose the ship or run late and the collateral is kept.
   - 🛠️ **Professions**: nine of them (Mining, Industry, Trade, Navigation, Hacking, Exploration, Salvaging,
     Research, Diplomacy) share **one Profession board** and one PP pool, laid out like the License board: a
     slice per profession with ranked skills (5 ranks, 100-500 PP), big skills and unlocks.
     **PP** comes only from work you're hired for (corp jobs, relic hunts, distress calls), never by accident.
     **Rank** (1-10 per profession) comes from doing the work (mining, hacking, hauling, trading, scanning,
     salvaging, lab jobs, standing), and the deeper nodes need a rank. `tools/gen_profboard.py` builds
     `data/prof_board.json`; the old nine boards (`data/professions.json`) are kept only to refund old saves.
3. **Squads** of 2-4 face more and tougher enemies, and each player is paid more than alone: ×1 solo, ×1.25
   each in a pair, ×1.5 in a trio, ×1.75 in a full squad of four. Sidekicks fill empty slots on foot but don't
   take a share; each one makes the enemy group 15% bigger.
4. Fights start straight away (no lobbies). During a fight the picture redraws each round, and a live log window
   right under it shows the current round. 📜 **Full battle log** shows every round afterwards.

Fights play out in a **private thread** holding only the pilots in them, so nobody else gets an alert. Give the
bot **Create Private Threads** and **Send Messages in Threads** in the game channel (on by default for most
servers); without them, a fight shows only on the screen of the pilot who started it ("only you can see this"),
so party members can't watch it, and the bot's log says which permission is missing.

Tip: make the game channel bot-only. In the channel's **Permissions**, set **Send Messages** to ❌ for
@everyone and ✅ for the bot (plus *Embed Links* and *Attach Files*). Buttons and slash commands still work.

## Playing in the browser
The bot also runs a website that plays the same characters as Discord. Press 🌐 **Browser** on the station or space
screen and you get a private link that logs you in. The link works once and expires after 10 minutes; the login it
gives lasts a week on that browser (and survives bot restarts).

- 🛰️ **Station:** where you are, ships parked here (repair all, insure), your hold and station storage, your story
  steps and the newswire. It's also where you **fly**: undock, warp to anything in the system, dock, jump gates,
  and set an autopilot course to a system or straight to a station, which jumps, warps and docks for you (or tap 🚀 **Set course here** / **Fly here** on the Star map). Trips set here still meet gate camps:
  if pirates catch you, you're tackled until you fight them (⚔️ Fight page, or Discord). Mining, hacking and going
  aboard derelicts are still played in Discord.
- ⚔️ **Fight:** engage the combat site you're at (or the pirates holding you) and watch it live: everyone's shields,
  armor and hull, statuses, damage numbers and the battle log, turn by turn. In ship fights you can 🔥 **Overheat**
  and 💨 **Warp out** from here. It's the same fight as Discord's (it shows in your fight thread too, your party
  joins, the same pay). Fights started in Discord, on foot included, can be watched here as well.
- 📖 **Quests:** the story journal (start arcs at their giver, read each step, continue, turn in, fight quest fights
  on foot, and 🚀 **Fly there**, which takes you to the right station and docks), plus every job board at your
  station: 🎯 security missions, 🏛️ guild jobs and ⚔️ merc contracts (fights on foot start here too), 📋 corp jobs,
  🧭 relic hunts with the Collector's Exchange, and the 🎮 training simulator.
- ⚒️ **Industry:** running jobs with progress bars (finished ones are collected when you open it), every blueprint you
  own with its materials, and buttons to build, copy, research and invent; buy plans; and ⛏️ mining: warp to a belt,
  start and stop auto-mining, and refine ore at a station refinery.
- 🔭 **Explore:** whatever you're doing at the site you're at: 📡 probe scanning, the 🔐 hacking and ⛏️ hands-on
  mining games, 🛸 derelicts and 🪐 distress calls room by room (help, rob or leave survivors), ❔ unknown signatures,
  🚛 haulers and miners (help, shake down, rob or ignore), 🧺 wreck looting, 🧭 relic digs and 🌀 wormhole jumps.
  If pirates jump you, the fight waits on the ⚔️ Fight page.
- 🧑 **Pilot:** 🎒 your gear (equip, take off, sell) and supplies, the 🛒 Outfitter, the 🧬 cloning bay (move your
  clone, buy insurance), 👥 your party (invite players, accept invites, follow the leader, leave, remove members,
  disband), ⚔️ practice duels (challenge a player, accept or decline; the duel plays live on the Fight page) and
  🎯 combat priority (the order your abilities are used in) and 👤 switching between your characters.
- ☰ **Menu → Settings:** 🎵 music (calm space music, a faster track during fights; composed in the browser, no files),
  🔊 sound effects (fights, alerts) and 🔔 notifications, all off until you turn them on. While
  the site is open (even in a background tab) it tells you when you've arrived, a build or lab job is ready, someone
  invites you to a party or a duel, or pirates tackle you. Nothing is sent while every Nebulizer tab is closed.
- 📱 **App:** the site can be added to a phone's home screen (Chrome ⋮ → Add to Home screen) and opens full-screen.
- ✨ **New character** (`/create`): pick a starting class and name your hero. A new character lands on the 📖 Quests page,
  where Juno's Last Run (story pages and its three fights) plays without a ship, like in Discord.
- 🏰 **Structures:** every structure you own. At a free wormhole moon, anchor a kit from your hold. At (or docked in)
  your structure: load fuel, store and take goods, move your clone there, make it public or private, rename it,
  fit and remove add-ons, defenses and rigs, run the Wormhole Generator, unanchor it, and 🛡️ defend it from a Sleeper
  raid turn by turn.
- 📈 **Market:** buy and sell goods, buy modules, rigs and charges, and buy ships, at the same prices as in Discord. 📝 **Orders**: place buy
  and sell orders at a preset price, see them fill, cancel them, and load the station hangar into your hold.
  🏪 **Exchange**: buy other pilots' listings in your region, list anything you have at your station (modules, gear and clothing, supplies, blueprints, ships, and goods like ore, minerals and colony goods), cancel your listings.
- 🔧 **Fitting:** switch ships, fit and remove modules, rigs and charges, pick a fight style, and see the ship's
  fight stats change.
- 👥 **Crew:** pick which sidekick comes along and train them on their class's part of the Skill board, and assign ship crew to your ships and train their ranks.
- 🏭 **Crafting:** "Your blueprints" at the top lists every blueprint you own. Tap one for its materials (with prices),
  the cheapest stations to build at (job fee after your standing discount, plus buying what you don't have there), and step-by-step
  build instructions. Blueprints have no location: use them at any industry office.
- Also: the Skill, License and Profession boards (click to unlock), the Star map, your profile, the ship catalog,
  trade routes, crafting and leaderboards.
- Every action runs the same game code as the Discord buttons (`web/play.py`). Deleting a character is the only
  thing left in Discord (`/delete`).

- By default the page only works **on the PC running the bot** (`http://127.0.0.1:8080`).
- To let friends use it, put the bot behind a tunnel or hosting with HTTPS, then set `PUBLIC_URL` in `.env`
  to that address (e.g. `https://grid.example.com`). For example, with Cloudflare's free quick tunnel:
  `cloudflared tunnel --url http://127.0.0.1:8080`, then copy the `https://….trycloudflare.com` address into `PUBLIC_URL`
  and restart the bot. (Quick-tunnel addresses change each time you start the tunnel.)
- Change the port with `WEB_PORT`. Logins are saved in the database (only a hash of each cookie).
- Without HTTPS the site works, but logins travel unencrypted: fine among friends, but avoid public Wi-Fi.

Slash commands still work as shortcuts: `/play`, `/fight`, `/skilltree`,
`/profile [player]`, `/create`, `/delete`, `/duel @player`.

**Duels:** 🤺 **Duel** at any station (or `/duel @player`) challenges another player to a practice fight, on foot
or in ships. It's posted in the channel; they press Accept. Nobody dies, nothing is lost and nobody gets paid.

**Up to 3 characters:** 👥 **Characters** on the Profile screen lists them. Pick one to play, or make a new one.
Each has its own level, boards, credits, ships and location. `/delete` removes only the one you're playing.

## Setup
1. **Create the bot account**
   - Go to <https://discord.com/developers/applications> → **New Application**.
   - Open **Bot** → **Reset Token**, then copy the token. Keep it secret.
   - Open **OAuth2 → URL Generator**, tick `bot` and `applications.commands`,
     then under bot permissions tick *Send Messages*, *Embed Links* and *Attach Files*.
     Open the URL it makes and invite the bot to your test server.
2. **Install** (Python 3.10+):
   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. **Configure:** copy `.env.example` to `.env` and paste in your token.
   Set `DEV_GUILD_ID` to your test server's ID so commands show up straight
   away. To get the ID, turn on Developer Mode in Discord, right-click the
   server and choose **Copy Server ID**.
4. **Run:** `python bot.py`
5. **Host it 24/7 on a VPS (Windows Server or Linux):** see [docs/HOSTING.md](docs/HOSTING.md).

## Project layout
```
bot.py            starts the bot
cogs/             Discord UI: menu.py is the station screen, station.py the station services (cloning bay,
                  star map, market, mining, industry, hangar, professions), plus character, skilltree, battle,
                  contracts (guild jobs) and shop
game/             game rules: character.py (stats, SP, clones), combat.py, universe.py (travel, market,
                  mining, industry, ships, wormholes), professions.py; art.py + render.py, port_art.py,
                  station_art.py draw the screens; story.py holds all the story text
data/             classes, abilities, statuses, enemies, boards, universe, commodities, ships, blueprints (JSON)
tools/            gen_board.py builds data/skill_tree.json, gen_profboard.py builds data/prof_board.json
web/              the web skill board: server.py (login links, API) + static/index.html (the map)
tests/            run with: pytest
```

## Adding content
- **Skill board:** don't edit `data/skill_tree.json` by hand. Change the lists in `tools/gen_board.py`
  (stat themes, abilities, passives and licenses per region) and run `python tools/gen_board.py`, then `pytest`.
  Note that renaming node ids drops those nodes from saved characters (without refunding the LP).
- **Systems, ships, blueprints, commodities:** edit `data/universe.json`, `data/ships.json`,
  `data/blueprints.json` and `data/commodities.json`. `pytest` checks every reference between them.
- **New ability:** add it to `data/abilities.json`, then put it on the board in `tools/gen_board.py`.
  `apply` lists the statuses it puts on (with `stacks`, `chance` in %, `to`: self/allies); `vs` gives bonuses
  against a status the target already has (`mult`, `per_stack`, `consume`, `stun_at`, extra `apply`).
- **New status:** add it to `data/statuses.json`. `mods` change a stat while it's on (core stats by a fraction,
  % stats by points), `per_stack` does the same per stack, plus flags like `dot`, `skip`, `silence`, `taunt`.
- **New enemy:** add it to `data/enemies.json`. Its `sprite` picks a drawn shape from `game/art.py`
  (drone, bug, pirate, alien, orb, mech, wraith) and a colour. Stats you leave out use the defaults
  (5% CRIT, 150% CRIT DMG, 0 ACC/EVA/RES).
