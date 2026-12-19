import json
import os
import secrets
import socket
from typing import Any, Dict

from app_paths import config_file


def load_config() -> Dict[str, Any]:
    path = config_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(values: Dict[str, Any]) -> Dict[str, Any]:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(values, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)
    return values


def ensure_defaults() -> Dict[str, Any]:
    cfg = load_config()
    changed = not config_file().exists()

    defaults: Dict[str, Any] = {
        "secret_key": secrets.token_hex(32),
        "bootstrap_secret": secrets.token_hex(32),
        "device_id": f"{socket.gethostname().lower()}-{secrets.token_hex(4)}",
        "port": 8000,
        "agent_name": socket.gethostname(),
        "selected_printer": "",
        "autostart": True,
        "first_run_complete": False,
    }
    for key, val in defaults.items():
        if key not in cfg or (key in ("secret_key", "bootstrap_secret", "device_id") and not cfg[key]):
            cfg[key] = val
            changed = True

    if changed:
        save_config(cfg)
    return cfg
