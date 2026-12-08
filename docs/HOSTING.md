# Hosting Nebulizer on a Windows Server

The code lives on GitHub at <https://github.com/jsaden-aw/Discord-bot> (public). The server keeps a copy in
`C:\nebulizer` and runs it 24/7 as a scheduled task: it starts at boot, and comes back within 5 minutes if it
ever stops. Updating is: push from your PC, then pull on the server.

Your token (`.env`) and the save (`game.db`) are listed in `.gitignore`, so they never go to GitHub. Each machine
keeps its own.

Since it's Windows, the server has the same fonts as your PC, so the pictures look exactly the same.

## Everyday: shipping an update

On your PC, from this folder:

```powershell
git add -A
git commit -m "What changed"
git push
```

Then on the server, in an **Administrator** PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File C:\nebulizer\deploy\windows\update.ps1
```

That pulls the new code, installs any new Python packages, and restarts the bot.

## One-time setup

### 1. Connect to the server

Use **Remote Desktop** (search "Remote Desktop Connection" in your Start menu) with the IP, user and password
from your VPS provider. On the server, right-click the Start button and open **Terminal (Admin)** or
**Windows PowerShell (Admin)**. Every server command below goes in that window.

### 2. Install everything

Change `YOUR.VPS.IP` to the server's IP address, then paste:

```powershell
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/jsaden-aw/Discord-bot/main/deploy/windows/install.ps1 -OutFile $env:TEMP\neb-install.ps1; powershell -ExecutionPolicy Bypass -File $env:TEMP\neb-install.ps1 -Web YOUR.VPS.IP
```

It takes a few minutes. It installs Git and Python 3.12, downloads the bot into `C:\nebulizer`, installs its
packages, and creates the **Nebulizer** scheduled task. The task runs as Windows' low-privilege LOCAL SERVICE
account, not as an admin.

`-Web YOUR.VPS.IP` also serves the browser pages at `https://YOUR.VPS.IP.sslip.io`, with a free HTTPS
certificate from Caddy, and opens ports 80 and 443 in Windows Firewall. If you own a domain, point it at the
server and pass `-Web grid.yourdomain.com` instead. Leave `-Web ...` off to skip the web pages.

### 3. Move your save over (optional, once)

Only one copy of the bot can use the token at a time. Two copies would both answer every button. So first stop
the bot on your PC (Ctrl+C in its terminal).

Then copy `game.db` from your PC's bot folder to `C:\nebulizer\game.db` on the server. In Remote Desktop you can
copy the file on your PC and paste it into the server's File Explorer.

Skip this step to start the server with a fresh world. After this, the server has the live save. Don't copy it
over again, or you'll overwrite your players' progress.

### 4. Put your token on the server

The token isn't in git. Type it in on the server yourself:

```powershell
notepad C:\nebulizer\.env
```

Set `DISCORD_TOKEN=...`. Set `DEV_GUILD_ID` to your Discord server's ID, or leave it blank for every server.
Save and close Notepad. Then start the bot:

```powershell
Enable-ScheduledTask Nebulizer; Start-ScheduledTask Nebulizer
```

Check it logged in. You should see `Logged in as ...` within a few seconds:

```powershell
Get-Content C:\nebulizer\bot.log -Tail 20
```

## Other handy commands (Administrator PowerShell on the server)

| What | Command |
|---|---|
| Watch the bot's log | `Get-Content C:\nebulizer\bot.log -Tail 20 -Wait` (Ctrl+C to stop watching) |
| Is it running? | `Get-ScheduledTask Nebulizer \| Select-Object State` |
| Restart | `Stop-ScheduledTask Nebulizer; Start-ScheduledTask Nebulizer` |
| Stop it for a while | `Disable-ScheduledTask Nebulizer; Stop-ScheduledTask Nebulizer` |
| Start it again | `Enable-ScheduledTask Nebulizer; Start-ScheduledTask Nebulizer` |
| Back up the save | `Copy-Item C:\nebulizer\game.db C:\nebulizer-backup-$(Get-Date -Format yyyy-MM-dd).db` |
| Undo a bad update | on your PC: `git revert HEAD`, `git push`, then run `update.ps1` on the server |

To stop it, disable the task as well as stopping it. Otherwise the 5-minute check starts it again.

## If something goes wrong

- **The bot is offline in Discord:** look at the log. A line about `DISCORD_TOKEN` means the token in `.env` is
  missing or mistyped. If `bot.log` doesn't exist at all, open **Task Scheduler**, find **Nebulizer** and look at
  its **Last Run Result**.
- **The web page won't open:** check that your VPS provider's own firewall panel allows ports 80 and 443. The
  script opens them in Windows Firewall but can't change your provider's settings. Caddy needs both ports to get
  its certificate.
- **The script says to run as administrator:** close PowerShell and open it again with **Run as administrator**.

## Linux instead

If you ever move to an Ubuntu or Debian server, `deploy/install.sh` and `deploy/update.sh` do the same job there
with systemd: clone the repo into `/opt/nebulizer` and run `bash /opt/nebulizer/deploy/install.sh YOUR.IP`.
