#!/usr/bin/env bash
# Sets up (or updates) Nebulizer on an Ubuntu or Debian VPS. Safe to run again after every update.
# Run it as root after cloning the repo into /opt/nebulizer (deploy/update.sh runs it after every git pull):
#
#   sudo bash /opt/nebulizer/deploy/install.sh                 # bot only, web pages stay private
#   sudo bash /opt/nebulizer/deploy/install.sh 203.0.113.7     # also serve the web pages over HTTPS
#   sudo bash /opt/nebulizer/deploy/install.sh grid.example.com
#
# With an IP address, the pages are served at https://<ip>.sslip.io (a free name that points at your IP,
# so you get a real HTTPS certificate without buying a domain). It never reads or changes your bot token.
set -euo pipefail

APP=/opt/nebulizer
ADDR="${1:-}"
SITE=""
if [[ -n "$ADDR" ]]; then
  if [[ "$ADDR" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then SITE="$ADDR.sslip.io"; else SITE="$ADDR"; fi
fi

echo "==> Installing Python and fonts"
apt-get update -qq
apt-get install -y -qq git python3 python3-venv python3-pip fonts-dejavu-core >/dev/null

echo "==> App user and folder"
id nebulizer &>/dev/null || useradd --system --home-dir "$APP" --shell /usr/sbin/nologin nebulizer
chown -R nebulizer:nebulizer "$APP"

echo "==> Python packages"
[[ -x "$APP/.venv/bin/python" ]] || sudo -u nebulizer python3 -m venv "$APP/.venv"
sudo -u nebulizer "$APP/.venv/bin/pip" install -q --upgrade pip
sudo -u nebulizer "$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"

if [[ ! -f "$APP/.env" ]]; then
  cp "$APP/.env.example" "$APP/.env"
  echo "==> Made $APP/.env from .env.example"
fi
chown nebulizer:nebulizer "$APP/.env"
chmod 600 "$APP/.env"

if [[ -n "$SITE" ]]; then
  echo "==> HTTPS for the web pages at https://$SITE (Caddy)"
  if ! command -v caddy >/dev/null; then
    apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https curl gpg >/dev/null
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
      | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq
    apt-get install -y -qq caddy >/dev/null
  fi
  printf '%s {\n\treverse_proxy 127.0.0.1:8080\n}\n' "$SITE" > /etc/caddy/Caddyfile
  systemctl reload-or-restart caddy
  if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
    ufw allow 80/tcp >/dev/null && ufw allow 443/tcp >/dev/null
  fi
  # Point the bot's login links at the HTTPS address (this line is not a secret).
  if grep -q '^PUBLIC_URL=' "$APP/.env"; then
    sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=https://$SITE|" "$APP/.env"
  else
    echo "PUBLIC_URL=https://$SITE" >> "$APP/.env"
  fi
fi

echo "==> Service"
cp "$APP/deploy/nebulizer.service" /etc/systemd/system/nebulizer.service
systemctl daemon-reload
systemctl enable nebulizer >/dev/null

if grep -qE '^DISCORD_TOKEN=(paste-your-bot-token-here)?$' "$APP/.env"; then
  echo
  echo "!! Almost done: put your bot token in the settings file, then start the bot:"
  echo "     sudo nano $APP/.env        (set DISCORD_TOKEN=..., save with Ctrl+O, Enter, Ctrl+X)"
  echo "     sudo systemctl restart nebulizer"
else
  systemctl restart nebulizer
  echo
  echo "==> Nebulizer is running. Logs: sudo journalctl -u nebulizer -f"
fi
[[ -n "$SITE" ]] && echo "==> Web pages: https://$SITE"
exit 0
