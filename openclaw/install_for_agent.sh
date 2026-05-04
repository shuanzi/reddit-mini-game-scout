#!/usr/bin/env bash
set -euo pipefail

# Run this from the extracted project directory. It installs the project into
# $INSTALL_DIR, creates a dedicated OpenClaw agent workspace when possible,
# installs the local skill, initializes SQLite state, runs an offline smoke test,
# and registers hourly/daily cron jobs.

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_DIR="${INSTALL_DIR:-$HOME/reddit-mini-game-scout}"
OPENCLAW_AGENT="${OPENCLAW_AGENT:-reddit-scout}"
OPENCLAW_WORKSPACE="${OPENCLAW_WORKSPACE:-$HOME/.openclaw/workspace-$OPENCLAW_AGENT}"

mkdir -p "$INSTALL_DIR"
rsync -a --delete --exclude='.venv' --exclude='state.sqlite' --exclude='reports' "$SOURCE_DIR/" "$INSTALL_DIR/"
cd "$INSTALL_DIR"
./install.sh

mkdir -p "$OPENCLAW_WORKSPACE/skills"
rm -rf "$OPENCLAW_WORKSPACE/skills/reddit-mini-game-scout"
cp -R "$INSTALL_DIR/openclaw/skills/reddit-mini-game-scout" "$OPENCLAW_WORKSPACE/skills/"

if command -v openclaw >/dev/null 2>&1; then
  if ! openclaw agents list 2>/dev/null | grep -q "${OPENCLAW_AGENT}"; then
    openclaw agents add "$OPENCLAW_AGENT" --workspace "$OPENCLAW_WORKSPACE" --non-interactive || true
  fi

  HOURLY_MSG="Use exec to run: cd \"$INSTALL_DIR\" && ./run.sh hourly. Use only the local Python worker, Reddit official Data API, and Feishu OpenAPI. Do not browse Reddit pages, scrape public .json endpoints, use browser automation, rotate proxies, post, vote, comment, or DM. If the script exits 0, reply exactly: NO_REPLY. If it fails, summarize the shell error briefly."
  DAILY_MSG="Use exec to run: cd \"$INSTALL_DIR\" && ./run.sh daily. Use only the local Python worker, Reddit official Data API, and Feishu OpenAPI. Do not browse Reddit pages, scrape public .json endpoints, use browser automation, rotate proxies, post, vote, comment, or DM. If the script exits 0, reply exactly: NO_REPLY. If it fails, summarize the shell error briefly."

  openclaw cron add \
    --name "reddit-mini-game-scout-hourly" \
    --cron "7 * * * *" \
    --tz "Asia/Singapore" \
    --session isolated \
    --light-context \
    --no-deliver \
    --message "$HOURLY_MSG"

  openclaw cron add \
    --name "reddit-mini-game-scout-daily" \
    --cron "0 10 * * *" \
    --tz "Asia/Singapore" \
    --session isolated \
    --light-context \
    --no-deliver \
    --message "$DAILY_MSG"

  echo "Cron jobs registered. Review with: openclaw cron list"
  echo "If you want to pin them to the $OPENCLAW_AGENT agent and your OpenClaw version supports it, run:"
  echo "  openclaw cron edit <job-id> --agent $OPENCLAW_AGENT"
else
  echo "openclaw CLI not found. Project installed, but cron jobs were not registered." >&2
fi

echo "Installed at: $INSTALL_DIR"
echo "Next: fill $INSTALL_DIR/.env and $INSTALL_DIR/config.yaml before live runs."
