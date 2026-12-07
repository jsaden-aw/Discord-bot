# Discord RPG Bot

A multiplayer RPG for Discord: create a hero with menus and buttons, team up
in auto-playing battles and grow your character across a large shared
**skill grid**. See [DESIGN.md](DESIGN.md) for the game rules.

## Commands
| Command | What it does |
|---------|--------------|
| `/create` | Pick a class and name your character |
| `/profile [player]` | Show your stats, or another player's |
| `/skilltree` | View the grid and spend AP to unlock linked nodes |
| `/fight` | Open a battle lobby. Others click **Join**, then it auto-plays |
| `/delete` | Delete your character |

## Setup
1. **Create the bot account**
   - Go to <https://discord.com/developers/applications> → **New Application**.
   - Open **Bot** → **Reset Token**, then copy the token. Keep it secret.
   - Open **OAuth2 → URL Generator**, tick `bot` and `applications.commands`,
     then under bot permissions tick *Send Messages* and *Embed Links*.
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
cogs/             Discord commands and UI (menus, buttons, forms)
game/             game rules: no Discord code, easy to test
data/             classes, abilities, enemies, skill grid (JSON, edit freely)
tests/            run with: pytest
```

## Adding content
- **New skill node:** add it to `nodes` in `data/skill_tree.json` and link it
  in `links`. Run `pytest` to check the grid is still fully connected.
- **New ability:** add it to `data/abilities.json`, then point a node at it.
- **New enemy:** add it to `data/enemies.json`.
