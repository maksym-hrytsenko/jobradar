#!/usr/bin/env bash
# Deploy a version of Job Radar CZ on the server.
# Usage (as root): deploy.sh [branch-or-tag]   (default: main)
set -euo pipefail

APP_DIR=/home/bot/jobradar
REF="${1:-main}"

as_bot() { sudo -u bot -H bash -c "cd '$APP_DIR' && $1"; }

echo "==> Backing up the database"
if [ -f "$APP_DIR/data/jobradar.db" ]; then
    as_bot "mkdir -p data/backups && sqlite3 data/jobradar.db \".backup data/backups/jobradar-\$(date +%Y%m%d-%H%M%S).db\" \
        && ls -1t data/backups/*.db | tail -n +8 | xargs -r rm --"
fi

echo "==> Fetching $REF"
as_bot "git fetch --quiet --tags --force origin"
if as_bot "git rev-parse --quiet --verify 'refs/remotes/origin/$REF'" >/dev/null; then
    target="origin/$REF"
else
    target="$REF"
fi
as_bot "git checkout --quiet --detach '$target'"

echo "==> Installing dependencies"
as_bot "[ -d .venv ] || python3 -m venv .venv"
# The [ai] extra (anthropic SDK) is only needed for TRANSLATOR=claude.
if grep -qE '^TRANSLATOR=claude' "$APP_DIR/.env" 2>/dev/null; then
    as_bot ".venv/bin/pip install --quiet --disable-pip-version-check -e '.[ai]'"
else
    as_bot ".venv/bin/pip install --quiet --disable-pip-version-check -e ."
fi
as_bot "mkdir -p data"

echo "==> Checking sources from this server"
as_bot ".venv/bin/jobradar check-sources" || echo "(some sources failed, see above; the bot skips them and retries)"

echo "==> Restarting the bot"
cp "$APP_DIR/deploy/jobradar.service" /etc/systemd/system/jobradar.service
systemctl daemon-reload
systemctl enable --quiet jobradar
systemctl restart jobradar
sleep 75  # the first heartbeat is written within a minute

if ! (systemctl is-active --quiet jobradar && as_bot ".venv/bin/jobradar healthcheck"); then
    echo "!!! Job Radar CZ is NOT healthy. Last log lines:"
    journalctl -u jobradar -n 30 --no-pager
    exit 1
fi
echo "==> Job Radar CZ $(as_bot 'git rev-parse --short HEAD') is running"
