import sys
from pathlib import Path
from typing import Optional

from app.core.config import get_settings


def resolve_frontend_dist() -> Optional[Path]:
    settings = get_settings()
    if settings.FRONTEND_DIST_DIR:
        explicit = Path(settings.FRONTEND_DIST_DIR).resolve()
        if (explicit / "index.html").is_file():
            return explicit
        return None

    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "frontend_dist")
    candidates.append(Path(sys.executable).resolve().parent / "frontend_dist")
    candidates.append(Path(__file__).resolve().parents[3] / "frontend" / "dist")

    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return None
