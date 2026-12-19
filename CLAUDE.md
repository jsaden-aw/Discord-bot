# Nebulizer: notes for Claude

A multiplayer space RPG Discord bot (Python, discord.py). Game rules live in `DESIGN.md`, setup in `README.md`.

## How the owner works
- Push straight to `main` (no pull requests unless asked). The live bot runs on a Windows VPS and is updated with
  `powershell -ExecutionPolicy Bypass -File C:\nebulizer\deploy\windows\update.ps1`.
- Run the whole test suite before every push (`python -m pytest -q`); it includes a test that starts the bot.
- Never ask for or paste the Discord bot token. It lives only in `.env` on the server.

## After every push: patch notes
End the reply with a short, friendly update the owner can paste straight into their Discord group:
- A heading like `🚀 Nebulizer update` and a few bullet points of what players will notice.
- Player-facing language only: no file names, code or test counts. Keep it under ~10 lines.
- Put it in a code block so it copies cleanly.

## Web pages
- Shared scripts are loaded as `/static/nav.js?v=N` (also page.js, play.js; currently v=19). When you change one, bump `v` in every
  `web/static/*.html`, so phones that cached the old file fetch the new one.
