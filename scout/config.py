from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


class ConfigError(RuntimeError):
    pass


def load_config(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    load_dotenv(path.parent / ".env")
    with path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg["_config_path"] = str(path.resolve())
    cfg["_base_dir"] = str(path.resolve().parent)
    return cfg


def get_cfg(cfg: dict[str, Any], dotted: str, default: Any = None) -> Any:
    cur: Any = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def env_from_cfg(cfg: dict[str, Any], dotted_env_key: str, required: bool = False) -> str:
    env_name = get_cfg(cfg, dotted_env_key)
    if not env_name:
        if required:
            raise ConfigError(f"Missing env name config: {dotted_env_key}")
        return ""
    value = os.getenv(str(env_name), "").strip()
    if required and not value:
        raise ConfigError(f"Environment variable {env_name} is required")
    return value


def resolve_path(cfg: dict[str, Any], value: str | None, default: str) -> Path:
    base = Path(str(cfg.get("_base_dir", ".")))
    raw = value or default
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = base / p
    return p.resolve()


def validate_for_live_reddit(cfg: dict[str, Any]) -> None:
    required = [
        "reddit.client_id_env",
        "reddit.client_secret_env",
        "reddit.refresh_token_env",
    ]
    for key in required:
        env_from_cfg(cfg, key, required=True)
    ua = get_cfg(cfg, "reddit.user_agent", "")
    if not ua or "your_reddit_username" in ua or "com.yourcompany" in ua:
        raise ConfigError(
            "reddit.user_agent must be changed to a unique, descriptive Reddit User-Agent before live runs"
        )


def validate_for_feishu_publish(cfg: dict[str, Any]) -> None:
    required = [
        "feishu.app_id_env",
        "feishu.app_secret_env",
    ]
    for key in required:
        env_from_cfg(cfg, key, required=True)
    webhook_required = bool(get_cfg(cfg, "feishu.webhook_required", True))
    env_from_cfg(cfg, "feishu.webhook_url_env", required=webhook_required)
    tenant_domain = get_cfg(cfg, "feishu.tenant_domain", "")
    if "yourcompany" in tenant_domain:
        raise ConfigError("feishu.tenant_domain must be set before publishing")
