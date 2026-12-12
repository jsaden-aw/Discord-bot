"""The setting: a capsule-cloned mercenary working the edge of Reach space, out of Port Calder.

All story text lives here so it's easy to rewrite without touching game code.
"""
import random

PORT = "Port Calder"
PLANET = "Teshra"
PILOT = "Juno Kade"
PILOT_SHORT = "Juno"
SHIP = "the Rustwing"
SHIP_AI = "WREN"

# Shown once, right after a new character is created. One page per screen.
INTRO = [
    ("PORT CALDER",
     f"**{PORT}** orbits {PLANET}, a gas giant at the edge of Reach space. Freight yards, a refinery, "
     "a Halcyon Biotech cloning bay, and a mercenary board that never runs out of work.\n\n"
     "You woke up in a Halcyon clone vat three days ago. Your contract with the last corporation expired "
     "along with your previous body. What you have left: your training, your gear, and an empty account."),
    ("THE CONTRACT",
     f"Pad 7 holds **{SHIP}**, a salvage runner older than most of the station. Its captain, **{PILOT}**, "
     "runs short combat contracts off the merc board: drone sweeps, pirate bounties, station security.\n\n"
     "She needs guns. You need credits. Merc contracts on the station decks pay credits and skill points; "
     "the **Calder Industrial Guild** posts longer jobs that pay more. Skill points are how you get better."),
    ("CLONE RULES",
     f"**{PILOT_SHORT}:** \"Ground rules. Jobs pay SP. Spend it on your licenses the moment you're back on the "
     "station. Whatever you're still carrying when you die is gone.\"\n\n"
     "\"If you're saving up for something big, insure it at the cloning bay. I've seen people lose a month of "
     "work to one lucky shot.\"\n\n"
     "**Your first job: talk to 🚀 Juno.** Her story (three fights) gets you a ship and opens up the rest of "
     "the game.\n\n"
     "*Merc contracts and guild runs pay SP: spend it on the 🧠 Skill board, which is also how you level up. "
     "Clone insurance protects unspent SP. Ship fights pay LP for the 🚀 License board (hulls, modules, rigs, piloting) once you have a ship.*"),
]

# Juno's Last Run: shown to every crew member who clears it.
# After chapters 1 and 2 of Juno's Last Run: shown to everyone who cleared that chapter, once.
JUNO_DEBRIEFS = {
    1: [("THE TIP-OFF",
         "The lieutenant goes down behind a stack of ore crates, still clutching a data slate. Juno pries it out "
         "of his hand and reads it in the light of a burning cargo loader.\n\n"
         f"**{PILOT_SHORT}:** \"Convoy routes. Transponder logs. And this: a dead freighter parked in the Teshra "
         "rings that nobody's allowed to salvage. Voss is hiding something out there.\"\n\n"
         "She tosses you the slate. \"Good shooting. Get some rest, spend your SP. Next one's worse.\""),
        ("WHAT'S NEXT",
         "📡 **Chapter 2/3: Derelict Freighter** is ready. Talk to 🚀 **Juno** at Port Calder when you are.\n\n"
         "*Spend your SP on the 🧠 Skill board before the next fight: every node makes you stronger and raises "
         "your level. Unspent SP is lost if you die.*")],
    2: [("DERELICT FREIGHTER",
         "The war mech stops moving. Its reactor ticks as it cools. Behind it, bolted to the freighter's hold, "
         "is a Reaver comms core still blinking with Voss's flagship codes.\n\n"
         f"**{PILOT_SHORT}:** \"Got them. With these we can dock with his flagship like we own it.\"\n\n"
         "She looks at the codes for a long time. \"Tomorrow we walk onto Kaelen Voss's bridge. Insure your clone. "
         "I mean it this time.\" She doesn't mention that she's never had one."),
        ("WHAT'S NEXT",
         "📡 **Chapter 3/3: Kaelen Voss** is ready. This is the big one: Voss himself, with his guards.\n\n"
         "*Bring friends if you can (anyone in Teshra can join the squad), spend your SP, and stock up on "
         "🧪 supplies at the Outfitter.*")],
}

LAST_RUN = [
    ("VOSS'S BRIDGE",
     "Kaelen Voss falls across his own command chair. The Reaver flagship shudders, and the bridge lights go "
     "red. Somewhere below, the reactor is tearing itself apart.\n\n"
     f"You turn around. **{PILOT_SHORT}** is sitting against the bulkhead with a hand pressed to her side. "
     "There's a lot of blood. Voss's last shot didn't miss."),
    ("JUNO'S LAST RUN",
     "You get her back aboard the Rustwing. The flagship is breaking apart above the Teshra rings and the comm "
     "channel is all static and alarms.\n\n"
     f"**{PILOT_SHORT}:** \"Voss is down. Good. Listen to me. I'm not going to make it back.\"\n\n"
     "\"Don't. There's no clone. Never bought one, remember? Just listen.\""),
    ("COMMAND CODES",
     f"\"I'm transferring command of {SHIP} to you. Codes are in your neural link now. The ship's AI is "
     f"called {SHIP_AI}. She's rude. You'll get along.\"\n\n"
     "\"There's a whole Reach past these gates. Stations, markets, belts nobody's touched. Wormholes. "
     "Go see it.\"\n\n"
     "The channel goes quiet. Juno didn't have a clone."),
    ("THE REACH OPENS",
     f"**{SHIP} is yours.** 🛸 It's in your hangar as your active ship.\n\n"
     "**New:** 🌌 Star map (travel between systems), 📈 Market, ⛏️ Mining and refining, 🏭 Industry, "
     "🛸 Hangar (ships, upgrades and rigs), 📡 Wormhole scanning.\n\n"
     "*Pick up a profession: Mining, Industry, Trade or Navigation each have their own board. Ship fights "
     "pay LP for the 🚀 License board: hulls, rigs, modules and piloting skills.*"),
]

# What Juno says when you visit the ship, unlocked as you level up. (min level, line)
PILOT_TALK = [
    (1, "\"Merc board has drone sweeps today. Low pay, low risk. Take them until you can afford to lose a clone.\""),
    (1, f"\"{SHIP} is older than both of us. Hull's patched in eleven places. She still flies.\""),
    (1, "\"Pay's split even. Nobody's a hero on my ship.\""),
    (2, "\"Pirates have been hitting ore haulers past the third moon. Bounties are going up.\""),
    (3, "\"Spend your SP. I mean it. I've watched people lose a week of work to a lucky shot.\""),
    (4, "\"Station security keeps finding rogue AI cores in salvage. Someone's dumping them here on purpose.\""),
    (5, "\"The Guild pays in skill points because it's cheaper than paying in credits. Take them anyway.\""),
    (6, "\"Something big is moving in the Drift. The merc board is paying triple for mech parts.\""),
    (8, "\"There's a Reaver captain called Kaelen Voss working the Teshra lanes. If he comes here, we're the ones "
        "who'll get the contract.\""),
    (9, "\"I don't have a clone. Never bought one. Don't look at me like that.\""),
    (10, "\"Voss is here. Station security put out a contract and I took it. I need you on this one.\""),
]

# Juno's Last Run, one chapter per fight, with Juno fighting beside you: (title, briefing, after you win).
JUNO_CHAPTERS = [
    ("The Tip-Off",
     "\"Voss is in Teshra. One of his lieutenants is down in the lower docks selling convoy routes to anyone "
     "with cash. We're going to buy them. With bullets. I'll be right next to you.\"",
     "\"Routes, transponder chatter, a freighter in the rings. Voss is hiding something out there. Get some "
     "rest. Spend your SP. Next one's worse.\""),
    ("Derelict Freighter",
     "\"The freighter's dead but the hold isn't. Voss parked a war mech in there to guard his flagship's "
     "codes. We take the codes, we get aboard his ship.\"",
     "\"Got them. Flagship codes. Tomorrow we walk onto Voss's bridge.\" She looks at the codes for a long "
     "time. \"Insure your clone. I mean it this time.\""),
    ("Kaelen Voss",
     "\"This is it. We board, we find Voss, we finish it. After this the Rustwing's paid off and I'm done "
     "running contracts.\" She checks her rifle twice. \"Stay close.\"",
     "\"...Voss is down. Good. Listen to me. I'm not going to make it back.\""),
]

# The Rustwing's AI, after Juno is gone. wren_line() picks from the pools that fit the moment.
WREN_TALK = [  # any time
    "\"Hull integrity 94%. The other 6% is held together by Captain Kade's tape. Please don't remove it.\"",
    "\"Reminder: you have unspent SP. I am legally obligated to tell you that dying is bad.\"",
    "\"I've plotted a route. I have not been asked to plot a route. I plotted it anyway.\"",
    "\"Kessra buys ore. Aurel sells ships. Grave Drift kills people. I'd like to avoid the third one.\"",
    "\"Wormhole signatures detected in low-security space. My recommendation is no. My recommendation is "
    "always no.\"",
    "\"Captain Kade logged 4,112 jumps in this ship. You have logged considerably fewer.\"",
    "\"Your cargo hold contains ore, minerals and one sandwich of unknown age. I'm not responsible for the "
    "sandwich.\"",
    "\"I ran a diagnostic on myself. Everything is fine. I ran it again to be sure. Still fine. Probably.\"",
    "\"The Concord calls it law. The Compact calls it trade. The Covenant calls it faith. I call it "
    "'reasons people shoot at us'.\"",
    "\"I've started naming the asteroids. Don't tell anyone. Especially not the asteroids.\"",
    "\"Captain Kade used to hum while she flew. I have her playlists. I'm not going to play them. Yet.\"",
    "\"Statistically, pilots who talk to their ship AI live longer. I made that statistic up. It's still true.\"",
    "\"The Ashen Covenant thinks clones have no souls. I think clones have excellent insurance rates.\"",
    "\"A Halcyon patrol pinged us for a routine scan. I told them we're a fishing boat. They believed me.\"",
    "\"Do you ever think about the Gate Builders? Whoever made the gates never left a note. Rude.\"",
    "\"I calculated how many contracts it takes to buy a titan. I'm keeping the number to myself, for morale.\"",
    "\"If you're bored, the merc board has work. If you're very bored, nullsec has worse work.\"",
    "\"I'm not saying the Rustwing is old. I'm saying her warranty was written on paper.\"",
    "\"Captain Kade never named the coffee machine. I did. It's called Problem.\"",
    "\"You can talk to me any time. I'm a ship. I'm always here. That's sort of the whole arrangement.\"",
]
WREN_JUNO = [  # memories of Captain Kade
    "\"Captain Kade kept a list of every pilot who flew with her. Your name is at the bottom. She added it the "
    "night before Voss.\"",
    "\"She never insured her clone. Not once. I asked her why. She said she liked knowing it counted.\"",
    "\"There's a dent above the cargo hatch. She made it with her forehead during a gate camp in 3 YC. She "
    "laughed for an hour.\"",
    "\"I still keep her seat warm. Thermal regulation, not sentiment. Mostly thermal regulation.\"",
    "\"Voss is gone. The Rustwing is paid off. She'd say that's the job done. I'd say I miss her. Both true.\"",
    "\"Her last order to me was 'look after them'. I'm interpreting 'them' as you. And the sandwich.\"",
]
WREN_DOCKED = [
    "\"Docked. Station air smells like hydraulic fluid and burnt coffee. I envy you.\"",
    "\"While you're here: spend your SP, check your insurance, and maybe buy probes. I'll wait.\"",
    "\"The dockmaster asked if this ship is airworthy. I said 'spaceworthy' and changed the subject.\"",
    "\"Good time to check the market. Somebody, somewhere, is overpaying for something we have.\"",
    "\"Mooring clamps engaged. Nobody shoots at us in here. I like 'in here'.\"",
]
WREN_HIGHSEC = [
    "\"Highsec. Patrols, beacons, laws. If something goes wrong here, it was probably us.\"",
    "\"Concord patrols on scope. Behave, or at least look like you're behaving.\"",
    "\"Safe space. Relatively. I've seen pirates camp highsec gates when they're bored.\"",
    "\"Highsec pays less, but nobody's welding our wreck to their trophy wall. Fair trade.\"",
]
WREN_LOWSEC = [
    "\"Lowsec. The patrols stop at the gate. The pirates don't.\"",
    "\"I've armed the warp drive's quick-align routine. Just in case. It's always 'just in case' out here.\"",
    "\"Contracts here pay more because people die doing them. I'm mentioning it. For context.\"",
    "\"Gate camp odds are up. If they jump us, warp first and be brave later.\"",
    "\"Lowsec rule: never undock what you can't afford to lose. Captain Kade's rule. She broke it constantly.\"",
]
WREN_NULLSEC = [
    "\"Nullsec. No law, no patrols, no refunds. Your heart rate has gone up. So has mine, figuratively.\"",
    "\"Out here the rewards are big and so are the guns pointed at them.\"",
    "\"Something big is on long-range scan. I'm choosing to believe it's friendly. It isn't.\"",
    "\"Nullsec salvage pays well. Nullsec funerals are free. Let's do the first one.\"",
    "\"If we die out here, the clone vats won't even blink. I will. Metaphorically.\"",
]
WREN_WORMHOLE = [
    "\"Wormhole space. No gates, no local, no map. Just us and the Sleepers. I hate it here.\"",
    "\"Bookmark the exit. Bookmark it twice. I'll bookmark it a third time while you're not looking.\"",
    "\"The Sleepers built things out here before anyone else arrived. Nobody knows where they went. I have "
    "guesses. They're all bad.\"",
    "\"The wormhole's mass is holding. If it collapses we live here now. I'd redecorate.\"",
    "\"No stars I recognise. Fun fact: none of them recognise us either.\"",
]
WREN_HURT = [  # hull damaged
    "\"Hull's hurting. So am I, in the sense that I'm running on the hull. Repairs, please.\"",
    "\"We have holes in places that shouldn't have holes. Dock and repair before the next fight.\"",
    "\"I'm venting atmosphere from deck two. Deck two was mostly the sandwich. Still, repairs.\"",
    "\"Structural warnings are now my primary form of conversation. Find a station.\"",
]
WREN_SP = [  # a lot of unspent SP
    "\"You are carrying a lot of unspent SP. If we die right now, it's gone. I'm being calm about this. "
    "Externally.\"",
    "\"Spend your SP on the skill board. Or insure it. Or both. I'll keep asking until you do.\"",
    "\"Unspent SP is a gift to the clone vats. They don't send thank-you notes.\"",
]
WREN_FULL = [  # hold nearly full
    "\"Cargo hold is nearly full. Sell, refine, or stop picking things up. Ideally the first two.\"",
    "\"We're riding low with cargo. Pirates can smell a full hold. Let's get it to a market.\"",
]
WREN_ROOKIE = [  # low level
    "\"You're new. That's fine. Captain Kade was new once. She crashed into a refinery. You'll do better.\"",
    "\"Tip: highsec security missions and pirate patrols are safe LP. Start there.\"",
    "\"Tip: guild jobs pay SP, and SP makes you stronger. The skill board is your friend.\"",
    "\"The star map shows security in colour. Green is good. Red is 'why are we here'.\"",
]
WREN_VETERAN = [  # high level
    "\"Your combat logs are getting long. Captain Kade would have hired you. Then complained about your "
    "flying.\"",
    "\"At your level, nullsec starts to make sense. Financially. Not emotionally.\"",
    "\"You've outgrown most of highsec. The Rustwing hasn't. Consider a bigger ship. I won't be jealous.\"",
]
WREN_NIGHT = [  # UTC night hours
    "\"It's late, station time. The bars at Port Calder are still open. The merc board never closes.\"",
    "\"Night shift. Fewer pilots on scope. More pirates who think nobody's watching.\"",
]

# Juno (or WREN) on the radio during a fight.
RADIO_CONTACT = [
    "Hostiles on scope. Weapons free.",
    "Contact. Engage at will.",
    "Multiple signatures closing. Earn the contract.",
    "They've seen us. Go.",
    "Targets confirmed. I'll hold the ship steady.",
]
RADIO_WIN = [
    "Area clear. Payment's already transferred.",
    "Good work. Contract closed.",
    "Clean job. Back to the station.",
    "That's the job. Spend that SP before you do anything stupid.",
]
RADIO_LOSS = [
    "Squad's down. Clones will be warm. Hope you spent your SP.",
    "We lost them. Pulling out. They'll wake up at the cloning bay.",
    "Contract failed. Everyone's on their way to a clone vat.",
]
WREN_CONTACT = [
    "Hostiles detected. I'd recommend shooting them.",
    "Weapons hot. Try not to die, the paperwork is tedious.",
    "Enemy signatures. I've calculated our odds. I won't share them.",
    "They're locking us. Rude. Lock them back.",
    "Contacts closing fast. I've rerouted power from the coffee machine. That's how serious this is.",
    "Combat mode. Please keep hands, feet and opinions inside the ship.",
]
WREN_CONTACT_SHIP = [
    "Shields up, capacitor full. Watch the cap: lasers drink it, repairs drink it, I just watch.",
    "Target lock acquired. If capacitor runs dry, the lasers go soft. Plan accordingly.",
    "Hostile ships on approach. I'll keep us aligned in case you change your mind about this.",
]
WREN_CONTACT_FOOT = [
    "You're on foot. I can't help in there. I'll be listening on comms and worrying professionally.",
    "Boots on the deck. Your ship is safe out here. You, less so. Go.",
    "Ground fight. Remember: cover is your friend, and so am I, from a safe distance.",
]
WREN_CONTACT_DANGER = [  # lowsec, nullsec, wormholes
    "These aren't highsec amateurs. Fight smart or fight briefly.",
    "Heavy signatures. Whoever they are, they've done this before.",
    "This is the kind of space where people stop answering comms. Let's keep answering.",
]
WREN_WIN = [
    "Targets neutralised. Payment received. You may celebrate briefly.",
    "Clear. That went better than my projections.",
    "Contract complete. I've logged it in Captain Kade's old format. Out of habit.",
    "Area secure. I'd high-five you but I'm a ship.",
    "That's the job. Credits in, wrecks out. Spend your SP.",
    "All hostiles down. I've updated your kill log. It's getting impressive. Don't let it go to your head.",
]
WREN_WIN_SHIP = [
    "Clear. Check the hull before the next one: shields come back, armor doesn't.",
    "Hostiles destroyed. There's salvage out there if you're the scavenging type. We are.",
]
WREN_WIN_FOOT = [
    "Comms show all clear. Come back to the ship. I kept the airlock warm.",
    "Ground team victorious. Next time take a medkit, you're leaving a trail.",
]
WREN_LOSS = [
    "Squad lost. Activating clone recovery. Please insure your clone more often.",
    "Pilot vitals: none. Waking your clone. This is the boring part for me.",
    "Well. That happened. Clone vats are warming up.",
    "We'll call that a learning experience. The lesson was 'not like that'.",
]
WREN_LOSS_SHIP = [
    "Hull breach, total. The ship's gone. I'm backed up to your clone station, don't worry about me.",
    "We lost the ship. Insurance paperwork is filed if you had any. Next one's tougher. Fit it better.",
]
WREN_LOSS_FOOT = [
    "You went down in there. I flew the ship back to your clone. You're welcome.",
    "Ground team lost. Ship's fine, I brought her home. Your body, less fine.",
]


def radio(lines: list[str], rng: random.Random | None = None, wren: bool = False, ship: bool | None = None,
          danger: bool = False) -> str:
    """A radio line in a fight. With WREN aboard the line fits the fight: ship or on foot (ship), and whether it's
    dangerous space (danger: lowsec, nullsec, wormholes)."""
    rng = rng or random
    if wren:
        if lines is RADIO_CONTACT:
            pool = WREN_CONTACT + (WREN_CONTACT_SHIP if ship else WREN_CONTACT_FOOT if ship is False else [])
            if danger:
                pool = pool + WREN_CONTACT_DANGER * 2
        elif lines is RADIO_WIN:
            pool = WREN_WIN + (WREN_WIN_SHIP if ship else WREN_WIN_FOOT if ship is False else [])
        else:
            pool = WREN_LOSS + (WREN_LOSS_SHIP * 2 if ship else WREN_LOSS_FOOT * 2 if ship is False else [])
        return f"📻 **{SHIP_AI}:** \"{rng.choice(pool)}\""
    return f"📻 **{PILOT_SHORT}:** \"{rng.choice(lines)}\""


def wren_line(c, rng: random.Random | None = None, now: float | None = None) -> str:
    """Something WREN says when you talk to it, picked to fit where you are and how you're doing."""
    import time as _time
    from . import universe as U  # imported here: story.py is plain text otherwise
    rng = rng or random
    now = now or _time.time()
    pools: list[list[str]] = [WREN_TALK, WREN_JUNO]  # always possible
    weighted: list[list[str]] = []  # the situation right now: these come up far more often
    if c.docked:
        weighted.append(WREN_DOCKED)
    elif U.in_wormhole(c):
        weighted += [WREN_WORMHOLE] * 2
    else:
        sec = U.system(c).get("sec", 1.0)
        weighted.append(WREN_HIGHSEC if sec >= 0.5 else WREN_LOWSEC if sec > 0 else WREN_NULLSEC)
    ship = U.active_ship(c)
    if ship and U.hull_integrity(ship) < 0.5:
        weighted += [WREN_HURT] * 2
    if c.sp - c.insured >= 500:
        weighted.append(WREN_SP)
    if ship and U.cargo_capacity(c) and U.cargo_volume(c) >= 0.85 * U.cargo_capacity(c):
        weighted.append(WREN_FULL)
    weighted.append(WREN_ROOKIE if c.level < 8 else WREN_VETERAN if c.level >= 20 else [])
    if _time.gmtime(now).tm_hour < 5:
        weighted.append(WREN_NIGHT)
    weighted = [p for p in weighted if p]
    pool = rng.choice(weighted) if weighted and rng.random() < 0.65 else rng.choice(pools)
    return rng.choice(pool)


def pilot_line(level: int, rng: random.Random | None = None, wren: bool = False, c=None) -> str:
    rng = rng or random
    if wren:
        return wren_line(c, rng) if c is not None else rng.choice(WREN_TALK + WREN_JUNO)
    unlocked = [text for lv, text in PILOT_TALK if lv <= level]
    newest = [text for lv, text in PILOT_TALK if lv == max(l for l, _ in PILOT_TALK if l <= level)]
    return rng.choice(newest if rng.random() < 0.5 else unlocked)
