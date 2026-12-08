#!/usr/bin/env bash
# Pulls the latest code from GitHub and restarts the bot. Run as root on the VPS:
#
#   bash /opt/nebulizer/deploy/update.sh
#
# Your .env (token) and game.db (the save) aren't in git, so a pull never touches them.
set -euo pipefail
cd /opt/nebulizer
# The folder belongs to the bot's own user; root is allowed to update it.
git -c safe.directory=/opt/nebulizer pull --ff-only
exec bash deploy/install.sh "$@"
