import logging
import os
import subprocess
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox
from typing import Callable, Optional

import pystray
from PIL import Image, ImageDraw
from pystray import Menu, MenuItem

from agent.service import PrintMateAgentService
from app_config import load_config, save_config
from app_net import pick_lan_ip
from app_paths import assets_dir, data_dir, log_file
from ui.app import PrintMateDesktopUI

logger = logging.getLogger("printmate.tray")


def _load_tray_icon() -> Image.Image:
    ico_path = assets_dir() / "printmate.ico"
    if ico_path.is_file():
        try:
            return Image.open(ico_path)
        except Exception as exc:
            logger.warning("Failed to open %s: %s", ico_path, exc)
    else:
        logger.warning("Tray icon %s not found; drawing placeholder icon.", ico_path)

    img = Image.new("RGBA", (64, 64), (15, 30, 58, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([(10, 22), (54, 46)], radius=6, fill=(37, 99, 235, 255))
    draw.rectangle([(18, 10), (46, 22)], fill=(255, 255, 255, 255))
    draw.rectangle([(18, 36), (46, 54)], fill=(255, 255, 255, 255))
    return img


def _open_path_in_shell(path: Path) -> None:
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except AttributeError:
        subprocess.Popen(["xdg-open", str(path)])


class PrintMateTrayApp:
    def __init__(
        self,
        *,
        root: tk.Tk,
        status_window: PrintMateDesktopUI,
        port: int,
        get_service: Callable[[], Optional[PrintMateAgentService]],
        is_server_running: Callable[[], bool],
        on_exit: Callable[[], None],
    ) -> None:
        self.root = root
        self.status_window = status_window
        self.port = port
        self.get_service = get_service
        self.is_server_running = is_server_running
        self.on_exit = on_exit
        self.icon: Optional[pystray.Icon] = None

    def _status_line(self, _item: MenuItem) -> str:
        if not self.is_server_running():
            return "Starting..."
        svc = self.get_service()
        if not svc or not svc.snapshot.running:
            return "Not printing"
        printer = svc.snapshot.selected_printer_name or "No printer"
        return f"Printing - {printer}"

    def _phone_link_text(self, _item: MenuItem) -> str:
        lan_ip, has_lan = pick_lan_ip()
        if has_lan:
            return f"Phone link: http://{lan_ip}:{self.port}"
        return f"Phone link: http://127.0.0.1:{self.port} (no LAN IP)"

    def _open_dashboard(self, _icon=None, _item=None) -> None:
        webbrowser.open(f"http://127.0.0.1:{self.port}/admin")

    def _copy_phone_link(self, _icon=None, _item=None) -> None:
        lan_ip, _ = pick_lan_ip()
        url = f"http://{lan_ip}:{self.port}"

        def _do_copy() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            self.root.update()

        self.root.after(0, _do_copy)

    def _show_qr_code(self, _icon=None, _item=None) -> None:
        def _open_qr() -> None:
            try:
                from ui.qr_window import show_qr_window

                show_qr_window(self.root, self.port)
            except Exception:
                logger.exception("Failed to open QR code window.")
                messagebox.showerror(
                    "PrintMate QR Code Unavailable",
                    "The QR code needs a rebuild of the app (the qrcode package is missing).",
                    parent=self.root,
                )

        self.root.after(0, _open_qr)

    def _show_status_window(self, _icon=None, _item=None) -> None:
        self.root.after(0, self.status_window.show)

    def _test_print(self, _icon=None, _item=None) -> None:
        svc = self.get_service()
        if not svc:
            self.root.after(
                0,
                lambda: messagebox.showerror(
                    "PrintMate", "Print service is not ready yet."
                ),
            )
            return
        outcome = svc.send_test_print()
        if outcome.status.value == "SPOOLER_COMPLETED":
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "PrintMate Test Print",
                    f"Test page sent to spooler (Job ID: {outcome.spooler_job_id}).",
                ),
            )
        else:
            msg = outcome.error_message or "Test print failed."
            self.root.after(
                0, lambda: messagebox.showerror("PrintMate Test Print", msg)
            )

    def _toggle_printing(self, _icon=None, _item=None) -> None:
        svc = self.get_service()
        if not svc:
            return
        if svc.snapshot.running:
            svc.stop()
        else:
            svc.start()

    def _toggle_label(self, _item: MenuItem) -> str:
        svc = self.get_service()
        return "Stop printing" if (svc and svc.snapshot.running) else "Start printing"

    def _select_printer_action(self, printer_name: str):
        def _handler(_icon, _item) -> None:
            svc = self.get_service()
            if svc:
                svc.select_printer(printer_name)
            cfg = load_config()
            cfg["selected_printer"] = printer_name
            save_config(cfg)

        return _handler

    def _is_printer_checked(self, printer_name: str):
        def _checked(_item: MenuItem) -> bool:
            svc = self.get_service()
            return bool(svc and svc.snapshot.selected_printer_name == printer_name)

        return _checked

    def _printer_submenu(self) -> Menu:
        svc = self.get_service()
        printers = svc.snapshot.printers if svc else []
        if not printers:
            return Menu(MenuItem("No printers detected", None, enabled=False))
        return Menu(
            *[
                MenuItem(
                    p.name,
                    self._select_printer_action(p.name),
                    checked=self._is_printer_checked(p.name),
                    radio=True,
                )
                for p in printers
            ]
        )

    def _open_data_folder(self, _icon=None, _item=None) -> None:
        _open_path_in_shell(data_dir())

    def _open_logs(self, _icon=None, _item=None) -> None:
        target = log_file()
        _open_path_in_shell(target if target.exists() else target.parent)

    def _exit_app(self, _icon=None, _item=None) -> None:
        if self.icon is not None:
            self.icon.stop()
        self.on_exit()
        self.root.after(0, self.root.quit)

    def notify_error(self, title: str, message: str) -> None:
        if self.icon is not None:
            try:
                self.icon.notify(message, title)
                return
            except Exception:
                pass
        self.root.after(0, lambda: messagebox.showerror(title, message))

    def start_detached(self) -> None:
        menu = Menu(
            MenuItem(self._status_line, None, enabled=False),
            Menu.SEPARATOR,
            MenuItem("Open dashboard", self._open_dashboard, default=True),
            MenuItem(self._phone_link_text, None, enabled=False),
            MenuItem("Copy phone link", self._copy_phone_link),
            MenuItem("Show QR code", self._show_qr_code),
            MenuItem("Show status window", self._show_status_window),
            Menu.SEPARATOR,
            MenuItem("Printer", self._printer_submenu()),
            MenuItem("Test print", self._test_print),
            MenuItem(self._toggle_label, self._toggle_printing),
            Menu.SEPARATOR,
            MenuItem("Open data folder", self._open_data_folder),
            MenuItem("Open logs", self._open_logs),
            Menu.SEPARATOR,
            MenuItem("Exit", self._exit_app),
        )
        self.icon = pystray.Icon(
            "PrintMate",
            _load_tray_icon(),
            "PrintMate",
            menu,
        )
        self.icon.run_detached()
