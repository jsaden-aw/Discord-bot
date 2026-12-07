# Game Design

A multiplayer Discord RPG. Players build a character with Discord UI
(buttons, menus, forms), grow it through a large shared **skill grid** and
fight **auto-battles** with other players.

## Core loop
1. `/create`: pick a starting class and a name.
2. `/fight`: open a battle lobby. Other players click **Join** (party of up
   to 4). The battle then plays itself out turn by turn, and everyone sees
   the result.
3. Earn XP and gold. Each level gives **AP** (ability points).
4. `/skilltree`: spend AP to unlock nodes next to ones you already own.
5. Repeat, against harder enemies as your level rises.

## Combat: turn-based autoplay
- Every round, all fighters act in speed (SPD) order.
- No player input during a fight. Each fighter picks an action itself:
  1. Heal if an ally is below 50% HP and a heal is ready
  2. Hit all enemies if 2+ are alive and an area attack is ready
  3. Otherwise use the strongest single-target ability that's ready
  4. Otherwise do a basic attack
- Abilities have cooldowns (in rounds).
- Damage = `stat × power − DEF × 0.5`, ±10% random, ×1.5 on a crit.
- The fight ends when one side is wiped out, or after 30 rounds (a draw).

## Skill grid (like a license board / sphere grid)
- One connected map of nodes split into 4 **regions**: Might, Shadow,
  Arcana and Faith.
- Each class starts on its region's core node (already unlocked).
- You can unlock a node only if it **links** to one you already own, so you
  "travel" across the grid.
- **Bridge** nodes join neighbouring regions in a ring:
  Might ↔ Shadow ↔ Arcana ↔ Faith ↔ Might.
  A Warrior can head into Shadow for crits, or into Faith to pick up healing.
- Node kinds:
  - **stat**: e.g. +2 STR (1 AP)
  - **ability**: a new combat move (2 AP)
  - **passive**: an always-on effect (3 AP)
  - **bridge**: a gateway into another region (3 AP)
- All grid content lives in `data/skill_tree.json`. Adding nodes needs no
  code changes.

## Stats
| Stat | Meaning |
|------|---------|
| HP   | Health |
| STR  | Physical damage |
| MAG  | Spell damage and healing |
| DEF  | Lowers damage taken |
| SPD  | Who acts first each round |

Each level gives +5 HP, +1 to the class's main stat and +3 AP.

## Classes
| Class   | Starts in | Main stat |
|---------|-----------|-----------|
| Warrior | Might     | STR |
| Rogue   | Shadow    | STR/SPD |
| Mage    | Arcana    | MAG |
| Cleric  | Faith     | MAG (healing) |

## Roadmap ideas
- Skill grid shown as a picture (drawn with Pillow)
- Gear and a `/shop`
- Zones/dungeons with bosses (`/explore`)
- PvP duels
- Locked "gate" nodes that need a key item or a level
