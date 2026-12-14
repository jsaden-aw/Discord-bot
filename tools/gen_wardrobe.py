"""Writes data/wardrobe.json: the 👕 wardrobe, on-foot clothing for the head, hands and feet slots, and a blueprint
for each rare piece. game/data.py merges it into ITEMS and BLUEPRINTS. Re-run after editing WARDROBE.

Three pieces (one per slot) are sold by outfitters. The rest are rare: they only come from winning fights on foot,
as a blueprint (build it in 🏭 Industry) or, rarer still, the piece itself (see game/wardrobe.py)."""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# id: (name, slot, tier 1-4, stats, colour, description)   tier ≈ the enemy level it drops from: 1 any, 2 10+,
# 3 20+, 4 30+
WARDROBE = {
    # ---- head
    "spacer_cap": ("Spacer Cap", "head", 0, {"hp": 40, "acc": 2}, (150, 160, 180),
                   "A knit cap with a comm bead sewn in. Every dockhand has one."),
    "salvager_goggles": ("Salvager Goggles", "head", 1, {"acc": 5, "crit": 2}, (230, 190, 90),
                         "Cracked lenses, perfect focus. Smells of cutting torches."),
    "reaver_skullmask": ("Reaver Skullmask", "head", 1, {"str": 12, "crit": 3}, (220, 60, 60),
                         "Painted bone-white over a riot visor. Makes people hesitate. That's the point."),
    "tac_visor": ("Tac Visor", "head", 2, {"acc": 8, "crit": 4, "def": 10}, (110, 200, 255),
                  "Threat markers, range finders and a tiny map. Concord marines swear by it."),
    "ashen_hood": ("Ashen Hood", "head", 2, {"res": 10, "hp": 120, "mag": 15}, (200, 120, 70),
                   "Sewn from a pilgrim's shroud. Smells faintly of smoke, always."),
    "neural_crown": ("Neural Crown", "head", 3, {"mag": 35, "acc": 8, "spd": 1}, (190, 120, 255),
                     "A circlet of contacts that talks to your nerves before you do."),
    "sleeper_halo": ("Sleeper Halo", "head", 3, {"res": 18, "def": 25, "crit": 5}, (140, 240, 255),
                     "A ring of Sleeper glass that hums when danger is near. Nobody knows who wore it first."),
    "brood_crest": ("Brood Crest", "head", 4, {"str": 40, "hp": 250, "crit": 6}, (120, 230, 90),
                    "A Xeno queen's crest, hollowed and lined. It still twitches sometimes."),
    # ---- hands
    "work_gloves": ("Work Gloves", "hands", 0, {"def": 8, "str": 6}, (170, 140, 100),
                    "Thick, stained and patched. They've held a lot of wrenches."),
    "knuckle_wraps": ("Knuckle Wraps", "hands", 1, {"str": 14, "critdmg": 8}, (200, 80, 70),
                      "Tape and steel shot. Pit-fighter chic."),
    "splicer_gloves": ("Splicer Gloves", "hands", 1, {"mag": 14, "acc": 3}, (120, 220, 255),
                       "Fingertip probes for hot-wiring anything with a port."),
    "grav_gauntlets": ("Grav Gauntlets", "hands", 2, {"str": 25, "def": 15}, (160, 170, 200),
                       "Mag-assisted grip. Doors are suggestions now."),
    "arc_gloves": ("Arc Gloves", "hands", 2, {"mag": 25, "crit": 4}, (110, 240, 200),
                   "Every handshake is a warning."),
    "duelist_gauntlets": ("Duelist Gauntlets", "hands", 3, {"str": 30, "crit": 6, "critdmg": 15}, (255, 200, 80),
                          "Compact parade gear, balanced for one perfect strike."),
    "void_grips": ("Void Grips", "hands", 3, {"mag": 30, "critdmg": 20, "acc": 5}, (120, 90, 200),
                   "Cold to the touch, even in a furnace. Your shots find seams that aren't there."),
    "talon_gauntlets": ("Talon Gauntlets", "hands", 4, {"str": 45, "mag": 45, "crit": 6}, (120, 230, 90),
                        "Xeno talons set into a pilot's glove. Grown, not forged."),
    # ---- feet
    "dock_boots": ("Dock Boots", "feet", 0, {"hp": 50, "eva": 2}, (120, 110, 100),
                   "Steel toes, grippy soles, and a decade of oil stains."),
    "mag_boots": ("Mag Boots", "feet", 1, {"def": 12, "res": 5}, (150, 160, 180),
                  "Clamp to any deck. Hard to knock down, harder to trip."),
    "runner_soles": ("Runner Soles", "feet", 1, {"spd": 1, "eva": 5}, (255, 170, 80),
                     "Smuggler's shoes: light, quiet, and fast when the customs men show up."),
    "strider_boots": ("Strider Boots", "feet", 2, {"spd": 1, "eva": 6, "hp": 100}, (110, 200, 255),
                      "Servo-assisted ankles. You stop walking and start striding."),
    "warden_greaves": ("Warden Greaves", "feet", 2, {"def": 25, "hp": 150, "spd": -1}, (230, 160, 70),
                       "Covenant shrine-guard greaves. Heavy on purpose: they do not retreat."),
    "phase_treads": ("Phase Treads", "feet", 3, {"spd": 2, "eva": 10}, (190, 120, 255),
                     "They step a half-second out of sync with the world. Hits land where you were."),
    "sleeper_striders": ("Sleeper Striders", "feet", 3, {"def": 30, "res": 15, "spd": 1}, (140, 240, 255),
                         "Sleeper-glass soles that never quite touch the floor."),
    "hive_stalkers": ("Hive Stalkers", "feet", 4, {"spd": 2, "eva": 12, "str": 25}, (120, 230, 90),
                      "Boots of Xeno chitin. You move like something that hunts in the dark."),
}
# ⚔️ The armory: rare weapons and body armor, on the same rules as the clothing (blueprints and, rarer, the piece
# itself from fights on foot). id: (name, slot, tier 1-4, stats, colour, description, icon)
ARMORY = {
    # ---- weapons (ATK for fighters, TECH for casters)
    "reaver_cleaver": ("Reaver Cleaver", "weapon", 1, {"str": 65, "crit": 5, "critdmg": 10}, (220, 70, 60),
                       "A ship's hull-cutter with a handle welded on. The Reavers call it a negotiation.", "blade"),
    "needle_pistol": ("Needle Pistol", "weapon", 1, {"str": 55, "acc": 8, "spd": 1}, (170, 200, 230),
                      "Fires slivers of tungsten faster than you can blink. Smugglers love the quiet.", "pistol"),
    "ion_wand": ("Ion Wand", "weapon", 1, {"mag": 65, "acc": 5}, (110, 200, 255),
                 "A maintenance probe somebody overclocked. It arcs if you look at it wrong.", "spike"),
    "concord_carbine": ("Concord Carbine", "weapon", 2, {"str": 100, "acc": 8, "crit": 4}, (110, 170, 255),
                        "Marine-issue, serial intact. Somebody is very unhappy it's missing.", "rifle"),
    "pyre_brand": ("Pyre Brand", "weapon", 2, {"str": 95, "critdmg": 25, "hp": 150}, (240, 120, 60),
                   "A Covenant ritual blade that never quite cools. Wounds from it smell of incense.", "blade"),
    "storm_coil": ("Storm Coil", "weapon", 2, {"mag": 100, "crit": 5, "res": 8}, (120, 240, 210),
                   "A Compact field generator, turned around to face the enemy.", "emitter"),
    "rail_lance": ("Rail Lance", "weapon", 3, {"str": 140, "acc": 10, "critdmg": 20, "spd": -1}, (200, 210, 230),
                   "A man-portable mass driver. The recoil is a lifestyle choice.", "cannon"),
    "sleeper_scepter": ("Sleeper Scepter", "weapon", 3, {"mag": 140, "acc": 8, "res": 12}, (140, 240, 255),
                        "Sleeper glass grown around a light that has never gone out.", "spike"),
    "brood_talon": ("Brood Talon", "weapon", 4, {"str": 190, "crit": 8, "critdmg": 30}, (120, 230, 90),
                    "Torn from a Brood Queen's foreleg and sharpened on its own carapace.", "blade"),
    "voidglass_staff": ("Voidglass Staff", "weapon", 4, {"mag": 190, "crit": 6, "spd": 1}, (170, 120, 255),
                        "Deep-wormhole glass that bends light, and occasionally the people near it.", "emitter"),
    # ---- body armor
    "scrap_mail": ("Scrap Mail", "armor", 1, {"hp": 450, "def": 45}, (170, 160, 140),
                   "Hull plate, cable ties and optimism. Better than it looks.", "vest"),
    "smuggler_coat": ("Smuggler's Coat", "armor", 1, {"hp": 250, "def": 25, "eva": 8, "spd": 1}, (120, 100, 80),
                      "Long, dark and full of hidden pockets. Some of them stop bullets.", "jacket"),
    "marine_carapace": ("Marine Carapace", "armor", 2, {"hp": 700, "def": 75, "res": 8}, (110, 170, 255),
                        "Concord marine armor, the paint scraped off. Still remembers its drills.", "plate"),
    "veil_suit": ("Veil Suit", "armor", 2, {"hp": 400, "def": 40, "eva": 12, "spd": 1}, (140, 140, 190),
                  "Light-bending weave. People tend to aim slightly to your left.", "weave"),
    "sleeper_shell": ("Sleeper Shell", "armor", 3, {"hp": 1000, "def": 105, "res": 15}, (140, 240, 255),
                      "Plates of Sleeper glass that knit back together between fights.", "plate"),
    "phase_harness": ("Phase Harness", "armor", 3, {"hp": 650, "def": 60, "eva": 15, "spd": 1, "mag": 30},
                      (190, 120, 255), "A rig of phase emitters strapped over a flight suit. Mostly here.", "weave"),
    "hive_plate": ("Hive Plate", "armor", 4, {"hp": 1400, "def": 145, "res": 20, "str": 30}, (120, 230, 90),
                   "Xeno chitin, layered like the queen's own. It's still warm.", "plate"),
    "warden_aegis": ("Warden Aegis", "armor", 4, {"hp": 1000, "def": 110, "res": 25, "eva": 10}, (230, 200, 110),
                     "Old-empire ceremonial armor, found in a vault no map remembers.", "vest"),
}
ICON = {"head": "helmet", "hands": "gloves", "feet": "boots"}
PRICE = {0: 60, 1: 220, 2: 600, 3: 1500, 4: 4000}  # what it sells back for (base value)
MATS = {0: {"tritan": 20}, 1: {"tritan": 40, "pyron": 15}, 2: {"tritan": 60, "pyron": 30, "mexal": 10},
        3: {"pyron": 50, "mexal": 25, "isogen": 10, "salvaged_parts": 5},
        4: {"mexal": 40, "isogen": 20, "xeno_tissue": 12, "zydrine": 5}}


def main() -> None:
    items, bps = {}, {}
    pieces = {k: v + (ICON[v[1]],) for k, v in WARDROBE.items()} | ARMORY
    for iid, (name, slot, tier, stats, color, desc, icon) in pieces.items():
        items[iid] = {"name": name, "slot": slot, "price": PRICE[tier] * (2 if tier else 1), "stats": stats,
                      "color": list(color), "icon": icon, "description": desc, "wardrobe": tier,
                      "base_price": PRICE[tier]}
        if tier:  # the rare ones: never in shops
            items[iid]["crafted"] = True
            bps[f"bp_{iid}"] = {"makes": ["item", iid, 1], "price": PRICE[tier] * 3, "minutes": 10 + 10 * tier,
                                "fee": 10 * tier, "mats": MATS[tier], "drop_only": True, "wardrobe": tier,
                                **({"needs": "bp_tier2"} if tier >= 3 else {})}
    out = {"_doc": "Made by tools/gen_wardrobe.py: edit that and re-run it.", "items": items, "blueprints": bps}
    (DATA / "wardrobe.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(pieces)} pieces, {len(bps)} blueprints")


if __name__ == "__main__":
    main()
