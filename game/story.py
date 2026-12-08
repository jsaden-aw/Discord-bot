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

# The Rustwing's AI, after Juno is gone.
WREN_TALK = [
    "\"Hull integrity 94%. The other 6% is held together by Captain Kade's tape. Please don't remove it.\"",
    "\"Reminder: you have unspent SP. I am legally obligated to tell you that dying is bad.\"",
    "\"I've plotted a route. I have not been asked to plot a route. I plotted it anyway.\"",
    "\"Kessra buys ore. Aurel sells ships. Grave Drift kills people. I'd like to avoid the third one.\"",
    "\"Wormhole signatures detected in low-security space. My recommendation is no. My recommendation is "
    "always no.\"",
    "\"Captain Kade logged 4,112 jumps in this ship. You have logged considerably fewer.\"",
    "\"Your cargo hold contains ore, minerals and one sandwich of unknown age. I'm not responsible for the "
    "sandwich.\"",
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
]
WREN_WIN = [
    "Targets neutralised. Payment received. You may celebrate briefly.",
    "Clear. That went better than my projections.",
    "Contract complete. I've logged it in Captain Kade's old format. Out of habit.",
]
WREN_LOSS = [
    "Squad lost. Activating clone recovery. Please insure your clone more often.",
    "Pilot vitals: none. Waking your clone. This is the boring part for me.",
]


def radio(lines: list[str], rng: random.Random | None = None, wren: bool = False) -> str:
    rng = rng or random
    if wren:
        pool = WREN_CONTACT if lines is RADIO_CONTACT else WREN_WIN if lines is RADIO_WIN else WREN_LOSS
        return f"📻 **{SHIP_AI}:** \"{rng.choice(pool)}\""
    return f"📻 **{PILOT_SHORT}:** \"{rng.choice(lines)}\""


def pilot_line(level: int, rng: random.Random | None = None, wren: bool = False) -> str:
    rng = rng or random
    if wren:
        return rng.choice(WREN_TALK)
    unlocked = [text for lv, text in PILOT_TALK if lv <= level]
    newest = [text for lv, text in PILOT_TALK if lv == max(l for l, _ in PILOT_TALK if l <= level)]
    return rng.choice(newest if rng.random() < 0.5 else unlocked)
