"""📖 The Codex of the Reach: the setting's history and its powers, readable from Help, plus the rumours that turn
up on the 📰 news ticker. Text only: nothing here changes the rules."""

from __future__ import annotations

import random

# key: (emoji, title, text)
CODEX = {
    "reach": ("🌌", "The Reach",
              "Three hundred years ago the colony fleets came through the Gate and found a cluster of dead stars, rich "
              "belts and nobody home. They called it the Reach because that's what it was: as far as anyone could "
              "get. The Gate closed behind them the same year. Nobody has opened it since, and nobody agrees on "
              "whether it closed or was closed.\n\nWhat the settlers built is still here: three powers in a triangle "
              "of war, a web of jump gates, the clone vats, and the ruins of whoever was here first."),
    "concord": ("🔷", "The Halcyon Concord",
                "A compact of the megacorporations that funded the colony fleets. They own the gates, the clone vats "
                "and most of the law, and they hold the debts of almost everyone else. The Concord doesn't conquer; "
                "it invoices.\n\nIts capital, Halcyon, has the biggest shipyard in the Reach, and its archive on "
                "Verity holds every clone record ever made. The Concord is at war with the Compact, whose free ports "
                "cost it a fortune in tariffs, and hunted by the Covenant, who call its vats an abomination."),
    "compact": ("🌹", "The Vashti Free Compact",
                "Free ports, free trade, free captains. The Compact began as the crews who refused to sign their "
                "ships over to the Concord when the Gate closed, and it still answers to nobody but its captains' "
                "council at the Rose Court.\n\nIts yards at Vashti Prime build the fastest hulls in the Reach, and "
                "its captains run the smuggling lanes everybody uses and nobody admits to. The Compact is at war "
                "with the Covenant over the Redline front, and hunted by the Concord, which wants its money back."),
    "covenant": ("🔥", "The Ashen Covenant",
                 "Descendants of the one colony fleet that arrived burning. Their world, Pyre, still glows from the "
                 "fire that killed most of them, and they have kept it burning on purpose ever since.\n\nThe "
                 "Covenant believes the soul dies with the body: a clone is a stranger wearing your face, and the "
                 "Concord that sells them is a church of murderers. Its pilots fly one life at a time, and fly it "
                 "like it. The Covenant is at war with the Concord along the Vigil line, and hunted by the Compact."),
    "clones": ("🧬", "Clones and the vats",
               "Every capsuleer in the Reach is backed up. When you die, the vats grow you again from your last scan "
               "and pour your memories into the new body. Whatever you hadn't filed with the clone (unspent skill) "
               "is gone.\n\nThe Concord runs the vats and keeps the records on Verity. The Covenant forbids them. "
               "The Compact rents them, and argues about the price. Some hospices keep vats in their basements "
               "regardless, and some captains have stopped counting how many times they've died."),
    "gates": ("🌀", "The jump gates",
              "The gates were here when the fleets arrived: a web of rings linking every system in the Reach, "
              "still working, built by nobody anyone has met. The Concord claimed them first and charges a toll "
              "for every jump.\n\nPast the last gate there is only wormhole space: holes that open and close on "
              "their own, into systems no gate reaches, where the Sleepers live."),
    "reavers": ("🏴‍☠️", "The Reavers",
                "Pirates, deserters and the people the three powers threw away. Reavers paint their hulls red, bolt "
                "spikes to them, and hunt anything slow. In high-sec they're a nuisance; in low-sec and null-sec "
                "they camp the gates, scramble your warp drive and take everything.\n\nThey drink at the Black Rose "
                "and refit at the Free Port, and the Compact pretends not to see them, as long as they hunt "
                "Covenant convoys."),
    "drones": ("🛸", "The rogue drones",
               "Mining and defence drones that stopped answering their owners, a long time ago. Somewhere out in "
               "the belts they build hives, and the hives build more drones. Nobody knows what they want; they "
               "seem to want metal.\n\nTheir chips carry bounties at every station, and their hives carry salvage "
               "worth stripping, if you can get past the swarm."),
    "sleepers": ("💠", "The Sleepers",
                 "Whoever built the gates, it was probably them. Sleeper machines still guard their wormhole "
                 "systems: smooth ancient hulls with glowing seams, faster and smarter than anything the colonies "
                 "build, and they adapt to how you fight.\n\nTheir relics and cores are the most valuable things in "
                 "the Reach: Tech III modules are made from them. Nobody has ever found a living Sleeper. Some "
                 "explorers think the drones in Obsidian Gulf are looking for one too."),
    "xeno": ("🦠", "The Xeno",
             "The Xeno came out of Grave Drift twenty years ago and have not stopped coming. They aren't built; they're "
             "grown: chitin, acid and nerve, ships with guts that glow. A Xeno brood can take a station in a night "
             "and hold it for days, and their war fleets settle on whole systems and shut every port down.\n\n"
             "They have colonies somewhere in the dark, hidden pockets that only the right coordinates reach. "
             "Somewhere past those, the scientists say, are the Leviathans: titans grown, not built, that answer "
             "the lure beacons the Covenant forbids and the Concord pays very well for."),
    "wormholes": ("🕳️", "Wormhole space",
                  "Holes in space that open and close on their own, leading to systems no gate reaches. No local "
                  "channel, no stations unless you anchor your own, and no way home unless you scanned one down.\n\n"
                  "Wormhole space is graded by class: the deeper you go, the older the Sleeper sites, the richer "
                  "the moons and the harder they hit. Classes 4 to 6 are only reached through deeper wormholes, and "
                  "the Sleeper Citadel Cores at the bottom have never been mapped."),
    "calder": ("🛰️", "Port Calder and the frontier",
               "Teshra was the last system the colony fleets settled, and Port Calder was built from the hulks of "
               "the ships that couldn't fly any further. It belongs to no power, which suits everyone who docks "
               "there: mercs, haulers, and pilots starting over.\n\nJuno flew out of Port Calder. Her last run is "
               "still the story everyone tells new pilots, and Wren, the AI in her old ship, still talks about her."),
}

RUMOURS = [
    "Rumour: a Concord archivist on Verity was fired for finding a clone record older than the colony fleets.",
    "Rumour: the Rose Court has a captain's seat nobody has sat in for fifty years. It's kept polished.",
    "Rumour: the cathedral-ships over Pyre have never landed because they can't. Nobody remembers why.",
    "Rumour: the Deepcut Dig's walls hum louder every time a wormhole opens in the Reach.",
    "Rumour: a Reaver crew at the Black Rose swears they saw the Gate light up for a second last year.",
    "Rumour: rogue drone hives near Kessra have started building ships that look like Concord haulers.",
    "Rumour: Xeno spores have been found in a sealed Sleeper relic. The finder has not been heard from since.",
    "Rumour: the Covenant pays any pilot who burns a lure beacon instead of lighting it. Nobody's collected.",
    "Rumour: every name on the Graveyard Relay's hull is still listed alive in the Verity archive.",
    "Rumour: Ashfall Sanctum's pilots fly without clones, and they've never lost a fight on their own ground.",
    "Rumour: the Hollow Spire's AI cores are building something on the sealed decks, a little more every night.",
    "Rumour: Juno Kade had a second ship stashed somewhere in Dead Meridian. Wren won't talk about it.",
    "Rumour: the Concord has a Leviathan carcass in orbit over Halcyon, under a cloak, and it's still warm.",
    "Rumour: Obsidian Gulf's glass asteroids are the shells of something that hatched.",
]


def entries() -> list[tuple[str, str, str, str]]:
    """[(key, emoji, title, text)] in reading order."""
    return [(k, e, t, x) for k, (e, t, x) in CODEX.items()]


def rumour(rng: random.Random | None = None) -> str:
    return (rng or random).choice(RUMOURS)
