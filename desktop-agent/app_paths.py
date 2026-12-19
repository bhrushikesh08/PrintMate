import os
import sys
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("PRINTMATE_DATA_DIR")
    if override:
        base = Path(override).expanduser().resolve()
    else:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            base = Path(local_app_data) / "PrintMate"
        else:
            base = Path.home() / ".printmate" / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def db_file() -> Path:
    return data_dir() / "printmate.db"


def storage_dir() -> Path:
    path = data_dir() / "storage"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def temp_dir() -> Path:
    path = data_dir() / "temp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file() -> Path:
    return logs_dir() / "printmate.log"


def config_file() -> Path:
    return data_dir() / "config.json"


def frontend_dist() -> Path:
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "frontend_dist")
    candidates.append(Path(sys.executable).resolve().parent / "frontend_dist")
    here = Path(__file__).resolve().parent
    candidates.append(here / "frontend_dist")
    candidates.append(here.parent / "frontend" / "dist")
    for c in candidates:
        if (c / "index.html").is_file():
            return c.resolve()
    return candidates[-1]


def assets_dir() -> Path:
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets")
    candidates.append(Path(sys.executable).resolve().parent / "assets")
    candidates.append(Path(__file__).resolve().parent / "assets")
    for c in candidates:
        if c.is_dir():
            return c.resolve()
    return candidates[-1]
