import json
import logging
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            payload.update(record.extra_data)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def _has_rotating_handler_for(root: logging.Logger, target_path: Path) -> bool:
    for h in root.handlers:
        if isinstance(h, RotatingFileHandler):
            try:
                if Path(h.baseFilename).resolve() == target_path:
                    return True
            except OSError:
                continue
    return False


def configure_logging(level: str = "INFO", log_file: Optional[str] = None) -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    if log_file:
        resolved = Path(log_file).expanduser().resolve()
        if _has_rotating_handler_for(root, resolved):
            return

    handlers: list[logging.Handler] = []
    if log_file:
        resolved = Path(log_file).expanduser().resolve()
        resolved.parent.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            resolved, maxBytes=5_000_000, backupCount=3, encoding="utf-8"
        )
        fh.setFormatter(JsonFormatter())
        handlers.append(fh)

    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(JsonFormatter())
        handlers.append(sh)

    root.handlers.clear()
    for handler in handlers:
        root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
