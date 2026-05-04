#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-hourly}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ ! -d .venv ]]; then
  echo "Missing .venv. Run ./install.sh first." >&2
  exit 2
fi

source .venv/bin/activate
if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

exec python -m scout.main --mode "$MODE" --config config.yaml
