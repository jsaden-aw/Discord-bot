# Hosting Nebulizer on a VPS

The bot lives in a **private GitHub repo**. The VPS (Ubuntu 22.04+ or Debian 12) keeps a copy of it and runs it
24/7 as a service that starts on boot and restarts if it crashes. Updating is: push from your PC, then pull on
the VPS.

Your token (`.env`) and the save (`game.db`) are listed in `.gitignore`, so they never go to GitHub. Each machine
keeps its own.

## Everyday: shipping an update

On your PC, from this folder:

```powershell
git add -A
git commit -m "What changed"
git push
```

Then on the VPS:

```powershell
ssh root@YOUR.VPS.IP "bash /opt/nebulizer/deploy/update.sh"
```

That pulls the new code, installs any new Python packages, and restarts the bot.

## One-time setup

### 1. Log in to the VPS

```powershell
ssh root@YOUR.VPS.IP
```

The commands in steps 2–4 run **on the VPS**, inside that SSH session. If your provider gave you a user like
`ubuntu` instead of `root`, log in as that user and run `sudo -i` first.

### 2. Give the VPS read access to the repo (a deploy key)

```bash
apt-get update && apt-get install -y git
ssh-keygen -t ed25519 -N "" -f ~/.ssh/nebulizer_deploy -C nebulizer-vps
cat ~/.ssh/nebulizer_deploy.pub
```

Copy the line it prints. On GitHub, open the repo → **Settings → Deploy keys → Add deploy key**. Paste the line
and leave **Allow write access** unticked. This key can only read this one repo.

### 3. Download the bot

Replace `YOU/REPO` with your GitHub name and repo name:

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/nebulizer_deploy -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new" \
  git clone git@github.com:YOU/REPO.git /opt/nebulizer
git -C /opt/nebulizer config core.sshCommand "ssh -i /root/.ssh/nebulizer_deploy -o IdentitiesOnly=yes"
```

### 4. Install it

```bash
bash /opt/nebulizer/deploy/install.sh YOUR.VPS.IP
```

The script:
- installs Python;
- runs the bot as a locked-down `nebulizer` user;
- serves the web pages at `https://YOUR.VPS.IP.sslip.io` with a free HTTPS certificate. If you own a domain,
  point it at the VPS and pass the domain instead of the IP. Leave the address off to keep the web pages private.

Then type `exit` to go back to your PC.

### 5. Move your save over (optional, once)

Only one copy of the bot can use the token at a time. Two copies would both answer every button. So first stop
the bot on your PC (Ctrl+C in its terminal). Then, **from your PC**:

```powershell
scp game.db root@YOUR.VPS.IP:/opt/nebulizer/game.db
ssh root@YOUR.VPS.IP "chown nebulizer: /opt/nebulizer/game.db"
```

Skip this step to start the VPS with a fresh world. After this, the VPS has the live save. Don't copy it over
again, or you'll overwrite your players' progress.

### 6. Put your token on the VPS

The token isn't in git. Type it in on the server yourself:

```powershell
ssh -t root@YOUR.VPS.IP "nano /opt/nebulizer/.env"
```

Set `DISCORD_TOKEN=...`. Set `DEV_GUILD_ID` to your server's ID, or leave it blank for every server. Save with
Ctrl+O, Enter, then Ctrl+X. Then start the bot:

```powershell
ssh root@YOUR.VPS.IP "systemctl restart nebulizer"
```

## Other handy commands

| What | Command |
|---|---|
| Watch the bot's log | `ssh root@YOUR.VPS.IP "journalctl -u nebulizer -f"` |
| Restart / stop / start | `ssh root@YOUR.VPS.IP "systemctl restart nebulizer"` (or `stop` / `start`) |
| Download a backup of the save | `scp root@YOUR.VPS.IP:/opt/nebulizer/game.db .\game-backup.db` |
| Undo a bad update | `git revert HEAD`, push, then run `update.sh` again |

## If something goes wrong

- **The bot is offline in Discord:** look at the log. A line about `DISCORD_TOKEN` means the token in `.env` is
  missing or mistyped.
- **`git pull` says "Permission denied (publickey)":** the deploy key isn't on the repo, or was pasted into your
  account's SSH keys instead of the repo's **Deploy keys**.
- **The web page won't open:** check that your VPS provider's firewall allows ports 80 and 443. The script opens
  them in `ufw` but can't change your provider's own firewall panel. Caddy needs both ports to get its certificate.
- **Pictures look a little different:** Windows fonts like Segoe UI and Bahnschrift aren't available on Linux,
  so the bot draws with DejaVu Sans instead.
