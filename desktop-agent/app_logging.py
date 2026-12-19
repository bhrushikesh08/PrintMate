import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app_paths import log_file


def _has_file_handler(root: logging.Logger, target: Path) -> bool:
    for h in root.handlers:
        if isinstance(h, RotatingFileHandler):
            try:
                if Path(h.baseFilename).resolve() == target:
                    return True
            except OSError:
                continue
    return False


def configure_logging(level: str = "INFO") -> None:
    target = log_file().resolve()
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    if _has_file_handler(root, target):
        return

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    handlers: list[logging.Handler] = []
    target.parent.mkdir(parents=True, exist_ok=True)
    fh = RotatingFileHandler(
        target, maxBytes=5_000_000, backupCount=3, encoding="utf-8"
    )
    fh.setFormatter(formatter)
    handlers.append(fh)

    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(formatter)
        handlers.append(sh)

    root.handlers.clear()
    for h in handlers:
        root.addHandler(h)
