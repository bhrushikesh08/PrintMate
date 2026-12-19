import argparse
import logging
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

from app_config import ensure_defaults, load_config, save_config
from app_logging import configure_logging
from app_paths import config_file, data_dir, db_file, frontend_dist, log_file, storage_dir, temp_dir
from app_single_instance import acquire_single_instance
from ui.setup_wizard import has_existing_admin, run_setup_wizard

logger = logging.getLogger("printmate.launcher")


def _ensure_backend_on_path() -> None:
    if getattr(sys, "frozen", False):
        return
    repo_backend = Path(__file__).resolve().parent.parent / "backend"
    if repo_backend.is_dir():
        s = str(repo_backend)
        if s not in sys.path:
            sys.path.insert(0, s)


def _export_environment(cfg: dict, *, embedded_agent: bool) -> int:
    port = int(cfg.get("port", 8000))
    os.environ["APP_ENV"] = "development"
    os.environ["DEBUG"] = "false"
    os.environ["SECRET_KEY"] = str(cfg["secret_key"])
    os.environ["PRINTMATE_BOOTSTRAP_SECRET"] = str(cfg["bootstrap_secret"])
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file().as_posix()}"
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["LOCAL_STORAGE_PATH"] = str(storage_dir())
    os.environ["LOG_FILE"] = str(log_file())
    os.environ["CORS_ORIGINS"] = f"http://127.0.0.1:{port},http://localhost:{port}"
    os.environ["TRUST_PROXY_HEADERS"] = "false"
    os.environ["EMBEDDED_AGENT"] = "true" if embedded_agent else "false"
    os.environ["AGENT_BACKEND_URL"] = f"http://127.0.0.1:{port}/api"
    os.environ["PRINTMATE_BACKEND_URL"] = f"http://127.0.0.1:{port}/api"
    os.environ["PRINTMATE_DEVICE_ID"] = str(cfg["device_id"])
    os.environ["PRINTMATE_AGENT_NAME"] = str(cfg["agent_name"])
    os.environ["PRINTMATE_SELECTED_PRINTER"] = str(cfg.get("selected_printer", ""))
    os.environ["PRINTMATE_TEMP_DIR"] = str(temp_dir())
    os.environ["PRINTMATE_SECRET_FILE"] = str(data_dir() / "agent_secret")
    os.environ["FRONTEND_DIST_DIR"] = str(frontend_dist())
    return port


def main() -> int:
    parser = argparse.ArgumentParser(description="PrintMate Local Server & Printer Agent")
    parser.add_argument("--headless", action="store_true", help="Run without Tray / Tk UI")
    parser.add_argument(
        "--mock-printer",
        action="store_true",
        help="Use mocked printer provider instead of Windows Print Spooler",
    )
    parser.add_argument("--setup", action="store_true", help="Force the setup wizard")
    parser.add_argument(
        "--reset-config",
        action="store_true",
        help="Move existing config.json aside and re-run setup wizard",
    )
    args = parser.parse_args()

    # 1. Logging first
    configure_logging()

    # 2. Single instance guard
    if not acquire_single_instance():
        if not args.headless:
            try:
                import tkinter as tk
                from tkinter import messagebox

                tmp_root = tk.Tk()
                tmp_root.withdraw()
                messagebox.showinfo(
                    "PrintMate",
                    "PrintMate is already running. Check your system tray.",
                )
                tmp_root.destroy()
            except Exception:
                pass
        logger.info("Another PrintMate instance is already running; exiting.")
        return 0

    # 3. Load / initialize config
    if args.reset_config and config_file().exists():
        backup = config_file().with_suffix(f".json.bak.{int(time.time())}")
        config_file().replace(backup)
        logger.info("Moved existing config.json to %s", backup)

    cfg = ensure_defaults()

    wizard_error: Optional[str] = None
    while True:
        # 4. First-run setup wizard (or --setup)
        if (not cfg.get("first_run_complete") or args.setup or wizard_error) and not args.headless:
            completed, wizard_password, cfg = run_setup_wizard(
                cfg, db_file(), error_message=wizard_error
            )
            wizard_error = None
            if not completed:
                logger.info("Setup wizard cancelled by user; exiting.")
                return 0
            if wizard_password:
                os.environ["INITIAL_ADMIN_PASSWORD"] = wizard_password
        else:
            cfg = load_config() or cfg

        # 5. Export environment BEFORE importing anything from app.*
        port = _export_environment(cfg, embedded_agent=not args.mock_printer)

        _ensure_backend_on_path()
        import uvicorn
        from app.core.config import get_settings
        from app.services.embedded_agent import get_embedded_agent

        get_settings.cache_clear()

        # 6. Start single-worker uvicorn in a background thread
        server_holder: dict[str, object] = {}
        server_ready_event = threading.Event()

        def _run_uvicorn() -> None:
            try:
                import app.main  # noqa: F401
            except Exception:
                logger.exception(
                    "Failed to import app.main - the backend is not bundled correctly"
                )
                server_holder["server"] = SimpleNamespace(
                    started=False, should_exit=False, import_failed=True
                )
                server_ready_event.set()
                return
            srv = uvicorn.Server(
                uvicorn.Config(
                    "app.main:app",
                    host="0.0.0.0",
                    port=port,
                    workers=1,
                    log_config=None,
                )
            )
            server_holder["server"] = srv
            server_ready_event.set()
            srv.run()

        server_thread = threading.Thread(
            target=_run_uvicorn, name="PrintMateUvicorn", daemon=True
        )
        server_thread.start()

        mock_service: Optional[object] = None

        def _get_service():
            if args.mock_printer:
                return mock_service
            return get_embedded_agent()

        def _is_server_started() -> bool:
            srv = server_holder.get("server")
            return bool(srv and getattr(srv, "started", False))

        def _has_import_failed() -> bool:
            srv = server_holder.get("server")
            return bool(srv and getattr(srv, "import_failed", False))

        def _wait_for_server(timeout_s: float = 30.0) -> bool:
            server_ready_event.wait(timeout=min(timeout_s, 10.0))
            if _has_import_failed():
                return False
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                if _has_import_failed():
                    return False
                if _is_server_started():
                    return True
                if not server_thread.is_alive():
                    return False
                time.sleep(0.15)
            return _is_server_started()

        if args.mock_printer:
            _wait_for_server(30.0)
            from agent.config import AgentConfig
            from agent.service import PrintMateAgentService
            from communication.client import BackendClient
            from printing.mock_provider import MockPrinterProvider

            mock_cfg = AgentConfig()
            mock_service = PrintMateAgentService(
                config=mock_cfg,
                client=BackendClient(mock_cfg),
                printer_provider=MockPrinterProvider(),
            )
            mock_service.start()

        if args.headless:
            if not _wait_for_server(30.0):
                logger.error("Backend server failed to start within 30 seconds.")
                return 1
            try:
                while server_thread.is_alive():
                    time.sleep(1.0)
            except KeyboardInterrupt:
                pass
            finally:
                if mock_service is not None:
                    mock_service.stop()  # type: ignore[attr-defined]
                srv = server_holder.get("server")
                if srv is not None:
                    srv.should_exit = True
                server_thread.join(timeout=5.0)
            return 0

        # 7. Main thread: hidden Tk root + pystray icon in daemon thread
        import tkinter as tk
        from ui.app import PrintMateDesktopUI
        from ui.tray import PrintMateTrayApp

        root = tk.Tk()
        root.withdraw()

        status_window = PrintMateDesktopUI(
            get_service=_get_service,
            is_server_running=_is_server_started,
            port=port,
            parent_root=root,
        )

        def _shutdown() -> None:
            if mock_service is not None:
                mock_service.stop()  # type: ignore[attr-defined]
            srv = server_holder.get("server")
            if srv is not None:
                setattr(srv, "should_exit", True)

        tray = PrintMateTrayApp(
            root=root,
            status_window=status_window,
            port=port,
            get_service=_get_service,
            is_server_running=_is_server_started,
            on_exit=_shutdown,
        )
        tray.start_detached()

        admin_missing_retry = {"flag": False}
        admin_missing_event = threading.Event()

        def _startup_browser_opener() -> None:
            if _wait_for_server(30.0):
                if not has_existing_admin(db_file()):
                    logger.error(
                        "No ADMIN account exists in %s after server startup.", db_file()
                    )
                    cfg["first_run_complete"] = False
                    save_config(cfg)
                    admin_missing_retry["flag"] = True
                    admin_missing_event.set()
                    return
                if not cfg.get("first_run_complete"):
                    cfg["first_run_complete"] = True
                    save_config(cfg)
                webbrowser.open(f"http://127.0.0.1:{port}/admin")
            else:
                logger.error("Backend server did not start within 30 seconds.")
                tray.notify_error(
                    "PrintMate Startup Error",
                    f"Web server failed to start on port {port}. Check logs for details.",
                )

        def _poll_admin_missing() -> None:
            if not admin_missing_event.is_set():
                root.after(250, _poll_admin_missing)
                return
            try:
                if tray.icon is not None:
                    try:
                        tray.icon.stop()
                    except Exception:
                        logger.exception("Failed to stop tray icon during admin recovery")
                _shutdown()
                root.quit()
            except Exception:
                logger.exception("Failed during admin recovery; forcing exit")
                try:
                    _shutdown()
                except Exception:
                    pass
                try:
                    root.destroy()
                except Exception:
                    os._exit(1)

        root.after(250, _poll_admin_missing)

        threading.Thread(
            target=_startup_browser_opener, name="PrintMateStartupCheck", daemon=True
        ).start()

        try:
            root.mainloop()
        finally:
            if tray.icon is not None:
                try:
                    tray.icon.stop()
                except Exception:
                    pass
            _shutdown()
            server_thread.join(timeout=5.0)
            try:
                root.destroy()
            except Exception:
                pass

        if admin_missing_retry["flag"]:
            wizard_error = "The dashboard account was not created. Please try again."
            args.setup = False
            continue
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
