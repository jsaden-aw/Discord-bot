# Game Design

A multiplayer space RPG on Discord, in a cold corporate-frontier setting with a few favourite systems
borrowed from EVE-style games: clones and skill points, stations, trading, mining, manufacturing,
ships with upgrades and rigs, and wormholes. Every screen is a drawn picture (or a short text panel)
with buttons under it. Players grow a character across a big shared **skill board** and fight
**auto-battles** with other players.

## Core loop
1. Pick one of 4 starting classes and a name. You start at Port Calder, Teshra (0.9 security).
2. Three kinds of points:
   - **SP** from **ground missions** (on foot, pilot stats only): **merc contracts** on station decks and
     planets (one fight) and **guild jobs** (3-5 fights in a row). SP buys **Skill board** nodes, and
     nothing else.
   - **LP** from **ship fights** (combat sites, anomalies, ambushes, wormhole enclaves; the active ship's
     combat stats are added to the pilot). LP buys the **License board**: a node per hull, module and rig,
     and piloting skills.
   - **PP** from **corp jobs** buys the profession board.
3. Merc SP = average fight value at your level × fight size × site pay × squad share. Guild SP = average
   fight value × stages × (0.8 + 0.1 × job weight) × squad share. Ship-fight LP = 25 × site pay (×1.6
   anomalies, ×1.5 wormholes, ×1.2 ambushes) × squad share, rounded.
   Every fight is then scaled by its security band: low-sec fights are level 20+ and pay ×2, null-sec 30+ and ×3,
   wormholes 40+ and ×3 (`universe.BAND_FLOOR`, `BAND_PAY`; invasions carry their own band pay).
   **Level = SP spent on the Skill board** (`Character.sync_level`): level L needs 25 × L × (L − 1) SP
   spent in total (50 × L from L to L + 1), and every level adds the class's stat growth. No cap; a board
   reset refunds the SP and the levels go with it. There's no injecting.
   **Death** costs only unspent SP. **Clone insurance** (cloning bay) keeps up to 2,500 or 10,000 unspent SP
   through one death for 150 or 300 Cr (half price at Concord stations with good standing).
   Moving your clone to a station is free.
4. Spend SP on the 🧠 Skill board and LP on the 🚀 License board, unlocking nodes next to ones you own.
5. At any level, talk to Juno for **Juno's Last Run** (`game/juno.py`; tuned for level 10 and scaled to the squad's level): three one-fight chapters with Juno as an
   NPC gunner on your side (she doesn't count toward enemy scaling; each chapter adds fixed `escorts` instead).
   Progress is `flags["juno"]`; squadmates on the same chapter advance too. Juno dies in chapter 3 and every
   crew member who clears it gets the Rustwing
   and opens the Reach.
6. Then: undock, warp between the sites in each system, travel, trade, mine, manufacture, buy and fit
   ships, scan wormholes, pick sides among the three factions, and grow nine professions on one shared
   Profession board paid in PP. PP comes only from jobs you're hired for (`game/missions.py` corp jobs, relic
   hunts, distress calls): `earn_pp` pays job units × 40. Doing the work (`practice`) never pays PP; it raises
   that profession's rank (1-10, `RANK_XP`), and the board's big skills and unlocks need a rank. Saves from the
   old nine boards are refunded as PP once (`migrate_professions`, `pp_v`).

**Squads.** More players means more and tougher enemies (normalized so the enemy group's value matches the
squad), and the total payout is ×1 / ×3 / ×9 / ×16 for 1-4 players, split evenly: ×1, ×1.5, ×3 or ×4 each.

## The Reach
- **Systems** (`data/universe.json`, laid out by `tools/expand_universe.py`): 22 systems joined by gates.
  High-sec homes: Concord (Halcyon Prime capital, Aurel, Teshra, Verity, Kessra), Compact (Vashti Prime capital,
  Rosemark, Lantern, Freeholm) and Covenant (Ashfall capital, Vigil, Pyre, Cinderhold). Between each pair a
  low-sec border of two systems (Brightwater/Hollow Spire, Vashti Reach/Redline, Saltmarch/Morrow's Rest), and
  every border opens onto the null-sec core (Grave Drift, Dead Meridian, Obsidian Gulf). Each capital has its
  faction's shipyard. Security from 1.0 down to 0.0. Lower security: tougher hostiles, richer belts, more wormholes, and dying
  there costs your cargo.
- **Inside a system:** you're either docked at a station or in space at a site. Sites are the system's
  stations (1-3 each, faction-owned or independent, each with its own services: merc, guild, clone,
  outfit, market, refinery, industry, shipyard), its jump gates, asteroid belts, fixed combat sites,
  daily **anomalies** (seeded per system per day; combat ×1.6 pay, ore pockets ×2 mining, relic caches you
  hack once a day) and wormhole signatures. You warp between sites; jumping a gate lands you at the
  next system's gate. You need your own ship to undock.
- **Factions** (`data/factions.json`): Halcyon Concord → Vashti Free Compact → Ashen Covenant → Concord, each
  at war with the next. A guild job for faction X: standing +a with X, −a with X's target, +a/3 with the
  third (a = 0.3 + 0.1 × LP). Standing runs −10 to +10. At −5 or worse X's stations refuse docking; from
  +2 you get X's perk (Concord: clone insurance half price; Compact: 0% sales tax; Covenant: +25% guild SP); every
  point above 0 is 1% off at X's stations (max 10%). Each job also adds influence for X in that system (and
  removes half as much from X's target); the faction with the most influence holds the system and its
  jobs there pay +10% SP. Influence is shared by every player, so the map shifts with what people take on.
- **Market** (`game/market.py`): mid = base × regional (exports 0.9, imports 1.12) × drift (three sine waves:
  9 h ±3%, 41 h ±6%, 7 d ±6%, phase per system and item) × news event × e^pressure. Instant buys pay mid +6%,
  instant sells get mid −6%, minus 4% sales tax, so a route needs a ~17% gap to pay; that happens on ~16% of
  route-days, mostly when news hits. **Events:** one per 6 h slot (seeded by slot), 60% shortages ×1.35-1.9,
  the rest gluts ×0.5-0.75, lasting 18-54 h, ramping in 3 h and out 6 h, rumored 4 h early on the Newswire.
  **Pressure:** a trade of V credits moves the price by e^(V/120,000), averaged over the trade; it decays with
  a 6 h half-life (shared by all players, `market_pressure` table). **Orders:** buy orders at the bid (or 1%
  over / 3% / 7% under), sell orders at the ask (or 1% under / 3% / 7% over); 1.5% broker fee up front, max 5.
  They fill at 5,000 Cr of NPC flow an hour × min(3, e^(−gap/2%)) where gap is how far from the best price
  they sit, checked in 15-minute steps whenever you load your character. Buys go to that station's hangar.
  **Intel:** you see other systems' prices only as of your last visit (the market scanner perk shows all).
- **Corp jobs** (`game/missions.py`, `data/corps.json`): Ferrocline (mining), Halvorsen-Teague (industry),
  Lantern Line (trade) and Quietus (navigation). Each station with an office posts 3 jobs every 8 h, seeded by
  station and slot. Rewards are ~1.3-2× the goods' value plus a flat sum, and 1-3 job units of PP (×40). (Courier jobs moved
  to Freight; ones already held still finish.)
- **Freight contracts** (`game/freight.py`): each market station's board (seeded by station and 4 h slot) has 2 parcels,
  2 loads, 1 bulk and 1 heavy contract to a market 1-6 jumps away (nearer ones likelier). Pay = (500 + m³ × jumps ×
  rate) × danger, rate 5 / 2.5 / 1.2 / 0.8 Cr per m³-jump by size, danger ×2 if the route touches low-sec, ×3 null-sec.
  Collateral 1.5× pay; 24 h deadline; 3 at a time; pays on docking at the destination with the containers aboard
  (Freight Containers: no market value, can't be sold or listed). PP 1/1/2/3 job units to Navigation.
- **Mining** (mini-game, `game/minigames.py`): a 4×5 rock face with 8 laser cycles (+1 per 15 minutes of
  Mining-board time perks). Rock richness 0-3 comes from 2 vein centres (3 in ore anomalies); each cycle mines
  one rock for richness × 12 × mining power (×2 in ore anomalies). 1-3 gas pockets (more in low security) cost
  2 extra cycles; a rock next to one "hisses". Korvium, Aetherite and Hollow Gas need Mining board unlocks.
  Refineries turn 10 ore into minerals. (Old timed runs still collect.)
- **Hacking** (mini-game, relic sites once a day): a 4×5 node grid. You start on an edge node and can only
  open nodes next to opened ones. Empty nodes show the distance to the core. 3-5 firewalls (22-40 coherence
  each), 3 data caches, 1 restoration node (+30). Coherence = 60 + 40 × scan strength. The core pays two
  rolls of the relic table and ends the hack; 0 coherence ends it with what you have.
- **Pirates:** each mini-game action adds threat 0.015 × (1 − sec)² (wormholes count as 0.0) and pirates
  arrive with probability = threat so far. Jumping into a system has a gate camp chance of 0.3 × (1 − sec)²,
  which stops the autopilot there. Either way you get 20 seconds to try to warp off before the fight starts by itself.
- **Death:** the active ship and all its cargo are destroyed. Each cargo stack has a 50% chance that 25-75% of
  it survives in a wreck (2 hours, lootable by anyone). No ships left: a free Calder Skiff. You wake up at the
  station where your clone is (move it for free at any cloning bay).
- **Class combos:** 28 pair titles and 56 trio titles for the class licenses you hold (`data/class_combos.json`).
- **Industry:** blueprints have no location (owned, usable at any industry office, never lost with a ship). Job fees, copy, research and invention fees drop 5% per standing point with the station's owner (up to 50%, plus home-territory and Trade Delegation extras). Blueprints are bought once; each job takes minerals from your hold, a station fee and
  time, and delivers gear, supplies, ship parts, trade goods or whole hulls.
- **Ships** (`data/ships.json`): T1 hulls anyone can fly: Rustwing (story), Mule (hauler), Prospector
  (mining barge), Lancer (combat), Wayfinder (explorer). Industrial tiers (License board node, sold
  at any shipyard): mining Bedrock 40k / Maw 260k, transport Packhorse 45k / Atlas 400k, gas Siphon 7k /
  Mistcaller 45k / Vortex 260k (`gas` rating = gas yield; other hulls harvest gas at half their mining).
  Each faction (Concord, Compact, Covenant) has its own frigate (14k), battlecruiser (70k), battleship
  (220k), marauder (650k) and titan (5M), sold only at that faction's shipyards (Halcyon Bastion,
  Aurel and Kessra for the Concord; Vashti Free Exchange and Vashti Free Port for the Compact; Ashfall Sanctum
  and the Ashen Cathedral for the Covenant) and only with standing +2 and the matching license. Upgrades swap freely; rigs are destroyed
  when removed. Every T1 upgrade and rig has a T2 (`<id>_t2`: bonuses ×1.6, price ×3); Fire Control,
  Gravimetric and Sleeper Core are the advanced rigs. Fitting any part needs its License board node. Ship
  combat stats count only in ship fights, never in ground missions.
- **Hull size and wormholes:** frigates, T1 hulls and the Siphon 1; BCs and tier II industrials 2;
  battleships and tier III industrials 3; marauders 4; titans 5. C1 holes pass up to
  BCs, C2 up to battleships, C3 up to marauders; titans never fit a wormhole.
- **Wormholes** (`game/jspace.py`): 30 fixed J-systems (`wh-j01`…`wh-j30`, 10 per class, seeded). Each has a
  static (kind fixed per system: highsec/lowsec/nullsec/Class N) living 20 h with a per-system phase; when it
  dies the next generation opens to a new random system of that kind. Every 4 h slot opens 6 wandering
  wormholes (16-24 h): 40% J↔known space (weighted by each system's `wormholes`), 60% J↔J. All seeded by time,
  so everyone sees the same network. Last 3 h = end of life. Scanning uses 1 probe (Wayfinder/Gravimetric
  Rig/Wormhole Theory give a chance to recover it) and resolves each hidden wormhole here with
  min(95%, 50% × scan strength); found ones are per-pilot bookmarks. Jumping lands you on the same wormhole's
  far side. Collapses never move you; stranded = in J-space with no live bookmark and no probes. Self-destruct
  = a normal death that always wakes you in known space. Helpers in the same system share bookmarks, and give
  up to 4 probes to pilots who have none.
- **Control towers** (`game/pos.py`, `towers` table): anchored at a moon (unique per moon and per owner).
  Fuel burns 3/h; online time runs the drill (silicates 10/h, cobaltine 6/h, ichor 4/h) into a 20,000 m³
  hangar, settled whenever someone looks. The clone bay stores `clone.pos`; on death you wake at the tower
  only if it's online (`db.clone_tower`). Unanchoring needs an empty hangar and returns kit and whole fuel.

## Combat: turn-based autoplay
- Every round, all fighters act in speed (SPD) order. Then anyone faster than the other side's average SPD (past
  a 1-point grace) gets 10% of an extra turn per point of difference (`tempo_gain`); a full ⚡ bar is an extra turn
  at the end of the round (at most one a round).
- No player input during a fight. Players can set a **combat priority** (🪪 Profile → ⚔️ Combat priority,
  `cogs/priority.py`): each turn they use the first ability in their order that's off cooldown and would do
  something (heals wait for someone under 50% HP, buffs aren't recast while active, debuffs skip targets that
  have them), else the smart choice below. Cooldowns are 2-5 of the fighter's own turns.
  Otherwise each fighter picks an action itself:
  1. Heal if an ally is below 50% HP (or cleanse an ally locked down by crowd control)
  2. Fire a **combo finisher** if a target is primed for at least ×1.5 damage
  3. Self-buff (e.g. Provoke, Sentry Turret) if it isn't already active
  4. Debuff enemies that don't have that debuff yet (or have few stacks)
  5. Buff allies that don't have that buff yet
  6. Hit all enemies if 2+ are alive and an area attack is ready
  7. Otherwise use the strongest single-target ability (preferring Marked targets), or a basic attack
- Abilities have cooldowns (in rounds).
- **Hit chance** = 90% + attacker ACC − target EVA, kept between 20% and 100%. Stunned/frozen targets can't dodge.
- **Damage** = `stat × power − DEF × 0.5` (at least 10% of the hit), ±10% random, then multipliers:
  combo bonuses, Exposed stacks, passives, guard; a crit multiplies by CRIT DMG (base 150%).
- **RES** is the chance to shrug off a debuff (at most 75%). Crowd control (Stun, Freeze, Silence, Disarm,
  Confuse, Berserk, Fear) also can't land on a **Steady** fighter, which you become after a Stun or Freeze ends.
- **Status effects** (`data/statuses.json`) last a few of the target's turns and tick down at the start of each.
  Many **stack** (Blind up to 50, Bleed 20, Poison 25, Corroded 10, Static 10, Focus 10...), and re-applying
  adds stacks and refreshes the duration.
- **Combos:** primers + finishers. Static → Overload (stun at 5+), Fuel-Soaked → fire attacks (Ignite),
  5 Chill → Frozen → Psionic Shatter, Bleed → Eviscerate, Prone → Pile Driver, Marked → any sure crit,
  Psychic Rupture eats every debuff stack, Sticky Charge explodes on the next hit.
- The fight ends when one side is wiped out, or after 30 rounds (a draw).

## Character board (SP)
- 216 nodes in 8 wedge-shaped **regions**, one per class, in rings:
  Vanguard, Warden, Medic, Psion, Hacker, Shade, Gunner, Engineer.
  The inner rings link across wedges; the outer rings only link inside their own wedge.
- Each region has a **class license** (keystone, 1,000 SP) on the **outer rim**: a passive and 2 unique
  abilities, 9-16 steps from any other license. Behind it are 3 nodes reachable only through it: two
  "III" stat nodes and a mastery passive. You start owning your class's license and may hold **3**.
- Node kinds: **stat** (100 SP, e.g. +100 HP, +10 ATK, +2% CRIT; outer rings give 1.5×),
  **ability** (250 SP), **passive** (400 SP), **class license** (1,000 SP); 43,500 SP for the whole board
  (about level 42). Every SP spent also counts toward your level. Saves from the inject era get the SP they
  injected back as unspent SP, and their level is recomputed from the board (`sp_v` 2).
- **Reset board:** 250 Cr + 50 Cr × level refunds every SP spent and lets you pick a new starting class.

## License board (LP)
- 173 nodes in trees around `ship_root` (`tools/gen_shipboard.py` → `data/ship_board.json`; every position comes
  from the generator, never by hand). Each region is a slice of the board (`arc` in the board file): its nodes
  stay inside the slice and every branch runs outward from the centre. A spreading pass keeps nodes at least
  5 board units apart. The web page draws the slice borders; both the web page and the Discord picture leave
  out any name that would cover another name or node (zoom in to see it).
- Prices are flat (no depth surcharge, 196,500 LP for the whole board): basic skills and T1 parts 100-150 LP,
  T2 parts 400-500, T3 parts 1,200, piloting skills 150-600 (Capital Gunnery 1,500, Fleet Command 2,500), faction
  hulls frigate 300 → battlecruiser 4,000 → battleship 8,000 → marauder 12,000 → titan 16,000, Fitting / Rigging
  Mastery 2,000 / 3,000.
- **Ranked skills** (`ranks`, `rank_cost` in the node): bought up to 5 times at 100 / 200 / 300 / 400 / 500 LP.
  Each rank is one more copy of the node id in `c.ship_nodes`, so `perk()` counts it once per rank
  (`professions.ship_rank / ship_price / ship_available / unlock_ship`). Most sit between a T1 part and its T2:
  - Laser / Autocannon / Missile Specialization: +10% damage from that weapon family per rank (`laser_dmg`,
    `gun_dmg`, `missile_dmg`, weighted by your weapon mix); Weapon Upgrades +3% for all weapons (`weapon_dmg`).
  - Drone Specialization +10% drone damage (`drone_dmg`); Targeting Systems +2% ACC +1% CRIT; Shield
    Management / Armor Compensation / Hull Rigging +5% to that HP layer (`shield_pct`, `armor_pct`, `hull_pct`);
    Afterburner Mastery +2% EVA.
  - Piloting: Gunnery Drills (+8 ATK/TECH), Hull Training (+80 HP), Capacitor Management (+10 capacitor, +1
    recharge: `ship_cap`, `ship_cap_regen`). Industry: Mining Upgrades, Cargo Handling, Survey Analysis.
- Regions:
  - **Piloting**: Lancer (free), Gunnery I-III, Motion Prediction, Sharpshooter, Navigation, Evasive
    Maneuvering, Shield Operation, Armor Layering, Hull Upgrades, Resistance Phasing, Capital Gunnery and Fleet
    Command (+8% / +12% to all ship stats), plus the piloting ranks.
  - **Concord / Covenant / Compact**: the faction hull line, the faction's role cruiser, and faction skills
    that count only in that faction's hulls (keys like `concord.ship_hp`). Concord: lasers, armor, remote
    repair. Covenant: autocannons, drones, raw damage, crits. Compact: missiles, shields, speed.
  - **Faction hull skills** (`hs_<faction>_<size>`, behind each hull license): ranked, 5 ranks, priced by size
    (frigate 100-500 per rank up to titan 800-4,000). Each rank gives +5% to the faction's two specialities
    (Concord laser damage and armor HP, Compact missile damage and shield HP, Covenant autocannon and drone
    damage), only in that faction's hulls of that size (keys like `concord.s2.laser_dmg`; size 2 covers
    battlecruisers and the role cruisers).
  - **Modules / Rigs**: a gateway skill, then every T1 part, its ranked skill, T2 and T3; group licenses for
    drones, capacitor warfare, electronic warfare and logistics; the advanced rigs; the Mastery slots.
  - **Industry / Exploration**: Prospector, Mule and Wayfinder (free) lead to the mining, transport (blockade
    runners included) and gas hulls, and yield, cargo and scan skills.
- Perks: `ship_hp/def/dmg/acc/crit/critdmg/spd/eva/res/cap/cap_regen` add to your ship's fight stats
  (`universe.ship_fight`); `drones`, `remote_repair`, `pierce`, `aura_guard` become fight passives.
- Free nodes (`"free"` in the board file) are owned by everyone. Saves from the first board (`lp_v` < 3) keep
  their old licenses as the matching new nodes and get the LP for every other old node back. Saves at `lp_v` 3
  get back what they overpaid at the old prices (`data/license_prices_v3.json`) when they first load (`lp_v` 4).
- The board is generated by `tools/gen_board.py` into `data/skill_tree.json`.
- Characters from the old 37-node grid get their spent points back the first time they load.

## Stats
| Stat | Meaning |
|------|---------|
| HP   | Health |
| ATK  | Basic attacks (most classes) and weapon abilities (`str` in the data files) |
| TECH | Tech abilities, heals, damage over time, shields, turrets, bombs (`mag` in the data files) |
| DEF  | Each hit is cut by half your DEF |
| SPD  | Who acts first each round, and ⚡ extra turns when well ahead of the other side |
| CRIT / CRIT DMG | Crit chance (base 5%) / crit multiplier (base 150%) |
| ACC / EVA | Added to / taken off the 90% base hit chance |
| RES  | Chance to resist debuffs |

Each level (from SP spent on the board) gives the class's `growth` (e.g. Vanguard +150 HP, +8 ATK, +10 DEF,
+0.5% RES).

## Classes
| Class    | Starter? | Role           | License    |
|----------|----------|----------------|------------|
| Vanguard | yes      | Tank, melee    | Bulwark: guard + counter; Provoke, Shield Bash |
| Medic    | yes      | Healer, buffer | Triage: +healing, heals cleanse; Nano-Patch, Combat Stims |
| Hacker   | yes      | Debuffer       | Exploit: +dmg per debuff type; Corrode, Static Field |
| Gunner   | yes      | Ranged damage  | Deadeye: hits build Focus; Precision Shot, Paint Target |
| Engineer | no       | Gadgets        | Overclock: longer buffs, stronger gadgets; Sentry Turret, Sticky Charge |
| Psion    | no       | Mind, combos   | Resonance: +50% debuff stacks; Mind Spike, Psychic Rupture |
| Shade    | no       | Stealth, burst | Shadowstep: start in Stealth; Smoke Bomb, Eviscerate |
| Warden   | no       | Protector      | Aegis: team damage reduction, thorns; Mirror Ward, Sanctuary |

Medic and Hacker basic attacks use TECH (`attack_stat` in classes.json).

## Roadmap ideas
- PvP duels
- Picking an advanced class as your starting class after reaching some milestone
- Locked "gate" nodes that need a key item or a level

## Parties (`game/party.py`, `cogs/party.py`)
Up to 4 players. The leader invites from a player picker; the invitee gets a ping with Accept/Decline. Accepting
warns first if the autopilot route to the leader crosses low or null-sec, then flies them there. Members follow the
leader's jumps (if they were in the same system) and are pulled into every fight the leader starts once they've
caught up (docked at the leader's station for fights on foot, at the leader's site for ship fights). There are no
squad lobbies or mission-alert pings: fights start at once (ambushes give 20 seconds to warp off). Members can
leave any time; the leader can remove members or disband; any button press keeps a party alive, and a party whose
leader is idle for 20 minutes breaks up. Party state is shared world state (`world` table, key `parties`).

## Interactive ship fights (`combat.battle_steps`, `BattleCog.pilot_orders`)
Ship fights run a round at a time. The battle picture carries 🔥 Overheat and 💨 Warp out; a press queues an order
that runs before the next round. Overheat: the Overheated status (+30% ATK/TECH, +25% SPD, 2 turns) and one point of
module wear (`ship["heat"]`, max `MAX_HEAT` = 3, cleared by a station repair). Warp out: blocked while living
tacklers' scram points (`universe.SCRAMBLERS`) beat your Warp Core Stabilizers (`stab` bonus), otherwise
`escape_chance`. Fled pilots keep their ship and cargo and get no pay; if all flee the fight ends as "fled".

## Piracy contacts (`game/piracy.py`, `cogs/piracy.py`)
- Known-space systems below 1.0 security hold 0-2 NPC **haulers or mining crews** every 4 hours. They're in the warp
  list for everyone (no probing), and each pilot deals with each one once.
- **Offer protection:** a fee and a little standing with the system's holder. 35% of the time pirates turn up to
  threaten them: fight them off for more pay and double the standing.
- **Shake down** (Diplomacy): a toll if they believe you; a fight if they don't.
- **Rob:** they dump their hold, run, or fight. In low/null a friend of theirs may come to protect them.
- **High-sec is policed:** a robbery costs 0.25 standing with the system's holder and police jump you 60% of the time
  (a shakedown: half of both). Police fly at your level +3 and hit 30% harder.

## Xeno incursions (`game/incursion.py`)
- One in high-sec and one in low-sec, never Teshra. Each settles on a system for the day and moves at the daily
  rollover (world key `incursion`).
- While it holds a system, `has_service` is False for every NPC station there (docking still works).
- The incursion site needs a party of 2+ (`min_party`, checked in `open_lobby`): 5 waves of Xeno warships
  (Swarmer, Ravager, Spore Carrier; toughness 2.5 high / 1.6 low), then the Xeno Broodship boss. Levels start at
  28 high / 36 low. Every win pays a per-pilot bounty (2,500 / 5,000 Cr; the Broodship ×4); the Broodship kill also
  raises standing with the system's holder and reopens the ports for the rest of the day.

## Xeno Lure Beacons (`game/beacon.py`, `cogs/xeno.py`)
- `xeno_beacon` is a cargo item built from `bp_xeno_beacon` (advanced industry). Lit in null-sec space only
  (`usable_here`), it adds a shared site for LIFE_HOURS (world key `beacons`, at most 2 per system).
- The site is a boss fight: the Xeno Leviathan (level 55, toughness 0.7) with Ravager/Spore Carrier/Broodship
  escorts, `min_party` 3. Tuned so 3-4 titans win about 60% of the time; marauders can't.
- Each killer: 60,000 Cr bounty, standing with the system's holder, then a 25% Xeno exotic plan (`roll_exotic`),
  else a 45% blueprint at level 60. The kill puts the beacon out for everyone.
- Xeno exotic plans (tier 7: `bp_xeno_spore_launcher`, `bp_xeno_carapace`, `bp_xeno_nerve_link`) are drop-only
  copies and never come from ordinary `roll_blueprint` drops. Their modules need no license.

## Xeno colonies (`game/colony.py`)
- `hive_coordinates` (built from `bp_hive_coordinates`) opens a colony site in low/null-sec space for 3 hours,
  shared by everyone in the system (world key `colonies`, one per system). Level: 34 or the danger floor + 4.
- Stage 1, orbit: a ship fight against Xeno warships (toughness 1.4). Winning advances the colony.
- Stage 2, ground: `foot` + `landing`: an on-foot fight straight from space (no docking needed; party members
  catch up at the site, not a station) against the invasion's Xeno and the Brood Queen (toughness 1.2).
  Dying there is a death on foot: the ship is flown to the clone.
- The queen's killers: 25,000 Cr, then 45% a Xeno exotic plan, else 50% a blueprint at level +10.

## Lore (`game/lore.py`)
- The 📜 **Codex of the Reach** (Help group → Codex): 12 entries on the setting (the Gate, the three powers,
  clones, gates, Reavers, rogue drones, Sleepers, the Xeno, wormhole space, Port Calder).
- Every station has a description (`blurb` in universe.json), shown when docked; systems' descriptions now show
  in space too. The 📰 ticker carries a rotating rumour (a new one every 10 minutes).

## Gankers on auto-miners (`universe.gank_at`, `cogs/raids.gank_watch`)
- Outside high-sec (and in wormholes), starting auto-mining rolls `gank_at`: when pirates find the rig, at the
  mining-game ambush rate, never before 20 minutes, or never if past the 4-hour shutdown.
- From `gank_at` the lasers stop (`afk_units` is capped there) and the pilot can't warp, jump or travel
  (`afk_ganked`). A once-a-minute loop DMs them once. The belt button becomes ⚔️ **Fight the gankers**: it banks
  the ore cut before the gank and starts the fight (`gank` site: no pre-fight warp-off, starts at once, party joins).
- High-sec auto-mining keeps the old rule (a chance of pirates when you stop).


## 📖 Story & quests (`game/quests.py`, `data/quests/*.json`, `cogs/quests.py`)

Long arcs of 10-15 steps, written as data: WREN's Memory (after Juno's Last Run), one arc per faction (good
standing), alien arcs (Xeno, Sleepers, the Spore Choir) and an intro arc for every profession. Each step has story
text and one goal: talk, dock, visit, fight_ship (a site in your own warp list), fight_foot (from a station),
practice (profession rank xp gained since the step began), rank, or have (hand goods in). Fights are won like any
other (parties welcome) and pay event SP/LP; everything else is turned in from the journal. Steps pay as you go and
each arc ends with a big reward (a named ship, blueprints, a title shown on your profile). `quests.problems()`
checks every reference, and the tests require it to be empty.

Every arc has a giver: you start it by docking at the giver's station, and the journal says where. Quest bosses come
alone, scaled to the party, with no escorts (`escort_from` 99), so a trio never does worse than a duo.

## ⭐ Faction flagships (the three faction arcs)
- The ship at the end of each faction arc is a flagship built to the same rules for all three (`FLAGSHIPS` in `game/data.py`): a battlecruiser frame with one more rig slot, fight level 13 to start, +1 level per ~2.5 ranks of that faction's hull skills (any size) up to 21, a marauder's level (`universe.flagship_level`). Flying it needs only that faction's frigate license.
- Signatures (each AoE, power 1.1, every 4 turns): Concord **Final Invoice** (Corroded) + Audit Drones (2% squad repair a turn); Covenant **Purging Fire** (Burn) + Censer Drones (35% drones); Compact **Thornstorm** (Webbed) + Lantern Screen (squad takes 13% less damage). Tuned so each wins about a third more fights than its base hull.

## 🛸 Relic ships and 🛠️ profession ships (the other story arcs)
- The alien arcs' ships are relic ships (`RELICS` in `game/data.py`), built to the flagship rules: one more rig slot, fight level 13 to 21, a signature ability and passive. They grow with your **best** faction's hull skills, so any pilot can raise one. Xeno **Queensbane** (Privateer frame): **Brood Spit** (Poison) + Living Carapace (22% lifesteal). Sleeper **Glass Seam** (Rampart frame): **Null Lattice** (Jammed) + Glass Mending (~2% regen a turn). Spore **Silent Hymn** (Penitent frame): **Spore Bloom** (Blind) + Choir Thorns (32% thorns). Each tuned to win about a third more fights than its base, like the flagships.
- WREN's **Kade's Lance** is a Legacy Frigate on the same rules, fight level 10 to 16 (starts above a faction frigate): **Ghost Protocol** (Exposed) + Juno's Wingmen (30% drones). Needs no license.
- The nine profession arcs' ships (`PROF_SHIPS`) keep their base hull with +10% cargo and carry that profession's gear: while it's your active ship, each bonus is multiplied by your rank in that profession (1-10), so at rank 10 it's worth about one fully trained Profession board skill (`professions.ship_perk`).

## Crew (🧑 Character → 👥 Crew)
- Nobody is hired: crew join from events and stories, free. Derelicts: each run, one survivor you carried out may sign on
  (35%, role by who they are; a ship's medic joins as a Medic sidekick). Planet distress cleared with civilians saved: 30%
  sidekick. Protecting a hauler or mining crew from pirates: 30% ship crew. A Xeno colony's queen: 25% sidekick per pilot.
  Stories: Hands on Deck (a sidekick covering your class's weak spot, then a pilot and a gunner), WREN's Memory (Mags Kade,
  a Gunner sidekick), each faction arc (a rank 3 specialist). Crew never die or get lost.
- Crew XP: 20% extra of every SP, LP and PP you earn goes into one pool (only once someone has joined you).
- 🧑‍🤝‍🧑 Sidekicks (up to 4, one active): a class, and the Skill board's region for that class only (the class license is
  free; a node costs its SP price in crew XP). Stats: half of what a pilot of that class at your level with those nodes
  would have for HP/ATK/TECH/DEF/SPD; % stats keep the class base and get half of the nodes'. Passives at half (on/off
  switches whole), abilities whole. Each pilot's active sidekick fills an empty party slot on foot (real players first),
  and makes the hostiles 25% tougher up to level 12, fading to nothing by level 25 (a half-strength sidekick is
  worth less up there). Retrain refunds everything. Not in Juno's chapters or ship fights.
- 🛸 Ship crew: 8 roles (pilot, gunner, shield tech, armor mech, engineer, tactical officer, scanner, quartermaster),
  ranks 1-10 (rank n -> n+1 costs 150 x n crew XP). Crew slots by hull size: 1 (frigates and small ships), 3, 4, 6, 10
  (titans). Perks per rank only while that ship is your active one; same-role crew on one ship stack at 100/60/35/20%.
  A lost or sold ship's crew wait ashore. Old crew (before this) became ship crew in their post's role with all crew XP back.

## 💰 Loot extras
- Ship fights: 1% per pilot per win for a random Tech II module or rig (`universe.roll_t2_module`); found in space it rides aboard until you dock and is lost with the ship.
- Hacking: cracking a core pays 5-10k Cr (5% chance of a 50k jackpot) × the band's pay (low ×2, null and wormholes ×3) (`minigames.hack_credits`).
- Relic hunts pay 🏺 Relic Marks (2 / 5 / 10 by tier). The Collector's Exchange on any relic board trades 20 marks for a Tech II blueprint copy with twice an invented copy's runs (`relichunt.buy_plan`). Otherwise Tech II blueprints come only from invention, rare drops and story rewards.
- On foot: the wardrobe drop (1% blueprint, 0.4% piece per pilot per win) also holds 18 rare weapons and body armors (`tools/gen_wardrobe.py` ARMORY).
- Low-sec fights and derelicts drop Plundered Alloys (refine into Tritan to Isogen) and Contraband Isotopes; null-sec adds Capital Wreckage (refines into Mexal to Zydrine) and Black Box Cores (`universe.BAND_LOOT`).

## Party scaling on foot
- Open fights on foot (guild jobs, settlements, invasions): each pilot brings their own share of hostiles
  (`pick_enemies(even=True)`), so a duo meets about twice a solo's group, never three times. Each extra pilot makes
  them about 10% softer (`FOOT_SQUAD`), since both sides focus fire and bigger fights run harder on the players.
- Ship fights, contracts and boss fights keep their own scaling.
