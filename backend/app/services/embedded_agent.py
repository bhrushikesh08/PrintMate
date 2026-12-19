import os
import sys
from pathlib import Path
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("printmate.embedded_agent")
_active_service: Optional[Any] = None


def get_embedded_agent() -> Optional[Any]:
    return _active_service


def _ensure_desktop_agent_on_path() -> None:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "desktop-agent")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "desktop-agent")
            candidates.append(Path(meipass))
    candidates.append(Path(__file__).resolve().parents[3] / "desktop-agent")

    for candidate in candidates:
        if candidate.is_dir():
            s = str(candidate)
            if s not in sys.path:
                sys.path.insert(0, s)


def start_embedded_agent() -> Optional[Any]:
    settings = get_settings()
    if not settings.EMBEDDED_AGENT:
        return None

    try:
        _ensure_desktop_agent_on_path()
        from agent.config import AgentConfig
        from agent.service import PrintMateAgentService
        from communication.client import BackendClient
        from printing.windows_provider import WindowsPrinterProvider

        kwargs: dict[str, Any] = {
            "PRINTMATE_BACKEND_URL": settings.AGENT_BACKEND_URL,
            "PRINTMATE_BOOTSTRAP_SECRET": settings.PRINTMATE_BOOTSTRAP_SECRET,
        }
        for env_key in (
            "PRINTMATE_DEVICE_ID",
            "PRINTMATE_AGENT_NAME",
            "PRINTMATE_SELECTED_PRINTER",
            "PRINTMATE_TEMP_DIR",
            "PRINTMATE_SECRET_FILE",
        ):
            val = os.environ.get(env_key)
            if val is not None and val != "":
                kwargs[env_key] = val

        cfg = AgentConfig(**kwargs)
        client = BackendClient(cfg)
        provider = WindowsPrinterProvider()
        service = PrintMateAgentService(
            config=cfg, client=client, printer_provider=provider
        )
        service.start()
        global _active_service
        _active_service = service
        logger.info("Embedded print agent started")
        return service
    except Exception:
        logger.exception("Failed to start embedded print agent; web app will continue without printing")
        return None


def stop_embedded_agent(handle: Optional[Any]) -> None:
    global _active_service
    if handle is None:
        _active_service = None
        return
    try:
        handle.stop()
        logger.info("Embedded print agent stopped")
    except Exception:
        logger.exception("Error while stopping embedded print agent")
    finally:
        _active_service = None
