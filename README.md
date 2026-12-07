# Discord RPG Bot

A multiplayer RPG for Discord: create a hero with menus and buttons, team up
in auto-playing battles and grow your character across a large shared
**skill grid**. See [DESIGN.md](DESIGN.md) for the game rules.

![Skill grid screen](docs/grid-preview.png)

## How players use it
Everything is buttons and menus:
1. An admin runs **`/setup_panel`** once in a channel. That posts a permanent
   **Adventure Board** with a 🎮 **Play** button. Pin it!
2. A player presses **Play** and gets a private menu only they can see:
   - ✨ **Create Character**: pick a class from a menu, then name your hero in a pop-up form
   - ⚔️ **Fight**: opens a battle lobby in the channel that others can **Join**.
     The battle then plays itself out with live HP bars.
   - 🗺️ **Skill Grid**: a drawn map of the grid. Pick a glowing node from the menu to unlock it.
   - 📖 **How to Play** and 🔄 **Refresh**

Slash commands still work as shortcuts: `/play`, `/fight`, `/skilltree`,
`/profile [player]`, `/create`, `/delete`.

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

## Project layout
```
bot.py            starts the bot
cogs/             Discord UI: menu.py is the main menu, plus character, skilltree, battle
game/             game rules + render.py (draws the skill grid image)
data/             classes, abilities, enemies, skill grid (JSON, edit freely)
tests/            run with: pytest
```

## Adding content
- **New skill node:** add it to `nodes` in `data/skill_tree.json` and link it
  in `links`, and give it a `pos` [x, y] from 0 to 100 for its place on the map. Run `pytest` to check the grid is still fully connected.
- **New ability:** add it to `data/abilities.json`, then point a node at it.
- **New enemy:** add it to `data/enemies.json`.
