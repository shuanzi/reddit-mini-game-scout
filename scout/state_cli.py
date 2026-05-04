from __future__ import annotations

import argparse
import json

from .config import get_cfg, load_config, resolve_path
from .state import StateStore


def main() -> None:
    parser = argparse.ArgumentParser(description="SQLite state helper for reddit-mini-game-scout")
    parser.add_argument("command", choices=["init", "cleanup", "stats"])
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    db_path = resolve_path(cfg, get_cfg(cfg, "state.path", "./state.sqlite"), "./state.sqlite")
    store = StateStore(db_path)
    try:
        if args.command == "init":
            store.init()
            print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
        elif args.command == "cleanup":
            deleted = store.cleanup(
                int(get_cfg(cfg, "state.ttl_days", 14)),
                int(get_cfg(cfg, "state.runs_ttl_days", 30)),
            )
            print(json.dumps({"deleted_seen_posts": deleted[0], "deleted_runs": deleted[1], **store.stats()}, ensure_ascii=False, indent=2))
        elif args.command == "stats":
            print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
