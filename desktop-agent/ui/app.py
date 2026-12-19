import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from typing import Callable, Optional

from agent.service import PrintMateAgentService
from agent.startup import is_windows_startup_enabled, set_windows_startup
from app_config import load_config, save_config
from app_net import pick_lan_ip


class PrintMateDesktopUI:
    def __init__(
        self,
        service: Optional[PrintMateAgentService] = None,
        *,
        get_service: Optional[Callable[[], Optional[PrintMateAgentService]]] = None,
        is_server_running: Optional[Callable[[], bool]] = None,
        port: int = 8000,
        parent_root: Optional[tk.Tk] = None,
    ) -> None:
        self._direct_service = service
        self._get_service = get_service or (lambda: self._direct_service)
        self._is_server_running = is_server_running or (lambda: True)
        self.port = port
        self._embedded_window = parent_root is not None

        if parent_root is not None:
            self.root = tk.Toplevel(parent_root)
            self.root.withdraw()
        else:
            self.root = tk.Tk()

        self.root.title("PrintMate Status")
        self.root.geometry("560x570")
        self.root.resizable(False, False)
        self.root.configure(bg="#F8FAFC")

        self.server_status_var = tk.StringVar(value="Starting...")
        self.agent_status_var = tk.StringVar(value="Stopped")
        self.printer_status_var = tk.StringVar(value="Checking...")
        self.pending_jobs_var = tk.StringVar(value="0")
        self.last_sync_var = tk.StringVar(value="Never")
        self.phone_link_var = tk.StringVar(value=f"http://127.0.0.1:{self.port}")
        self.message_var = tk.StringVar(value="Ready")

        svc = self._get_service()
        self.selected_printer_var = tk.StringVar(
            value=svc.selected_printer_name if svc else ""
        )
        self.autostart_var = tk.BooleanVar(value=is_windows_startup_enabled())

        self._build_ui()
        self._schedule_refresh()

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg="#0F1E3A", pady=14, padx=20)
        header.pack(fill="x")
        tk.Label(
            header,
            text="PrintMate Local Server & Printer",
            font=("Segoe UI", 15, "bold"),
            fg="white",
            bg="#0F1E3A",
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Smart Printing. Made Simple.",
            font=("Segoe UI", 9),
            fg="#CBD5E1",
            bg="#0F1E3A",
        ).pack(anchor="w")

        body = tk.Frame(self.root, bg="#F8FAFC", padx=20, pady=16)
        body.pack(fill="both", expand=True)

        card = tk.Frame(body, bg="white", bd=1, relief="solid", padx=16, pady=12)
        card.pack(fill="x")

        rows = [
            ("Web Server:", self.server_status_var),
            ("Printing Loop:", self.agent_status_var),
            ("Connected Printer:", self.printer_status_var),
            ("Pending Print Jobs:", self.pending_jobs_var),
            ("Last Synchronization:", self.last_sync_var),
        ]
        for idx, (label, var) in enumerate(rows):
            tk.Label(
                card,
                text=label,
                font=("Segoe UI", 10, "bold"),
                fg="#334155",
                bg="white",
            ).grid(row=idx, column=0, sticky="w", pady=4)
            tk.Label(
                card,
                textvariable=var,
                font=("Segoe UI", 10),
                fg="#0F1E3A",
                bg="white",
            ).grid(row=idx, column=1, sticky="w", padx=(12, 0), pady=4)

        phone_frame = tk.Frame(body, bg="white", bd=1, relief="solid", padx=14, pady=10)
        phone_frame.pack(fill="x", pady=(10, 0))
        tk.Label(
            phone_frame,
            text="Phone Upload Link (same shop Wi-Fi):",
            font=("Segoe UI", 9, "bold"),
            fg="#334155",
            bg="white",
        ).pack(anchor="w")
        link_row = tk.Frame(phone_frame, bg="white")
        link_row.pack(fill="x", pady=(4, 0))
        tk.Label(
            link_row,
            textvariable=self.phone_link_var,
            font=("Segoe UI", 10, "bold"),
            fg="#2563EB",
            bg="white",
        ).pack(side="left")
        tk.Button(
            link_row,
            text="Copy",
            font=("Segoe UI", 9, "bold"),
            bg="#EFF6FF",
            fg="#1D4ED8",
            relief="flat",
            padx=12,
            pady=4,
            command=self._copy_phone_link,
        ).pack(side="right")

        printer_frame = tk.Frame(body, bg="#F8FAFC", pady=10)
        printer_frame.pack(fill="x")
        tk.Label(
            printer_frame,
            text="Select Shop Printer:",
            font=("Segoe UI", 10, "bold"),
            fg="#0F1E3A",
            bg="#F8FAFC",
        ).pack(anchor="w")

        self.printer_combo = ttk.Combobox(
            printer_frame,
            textvariable=self.selected_printer_var,
            state="readonly",
            width=55,
        )
        self.printer_combo.pack(fill="x", pady=(4, 0))
        self.printer_combo.bind("<<ComboboxSelected>>", self._on_printer_selected)

        btn_row = tk.Frame(body, bg="#F8FAFC", pady=8)
        btn_row.pack(fill="x")

        self.toggle_btn = tk.Button(
            btn_row,
            text="Start printing",
            font=("Segoe UI", 10, "bold"),
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            relief="flat",
            padx=14,
            pady=9,
            command=self._toggle_agent,
        )
        self.toggle_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.test_btn = tk.Button(
            btn_row,
            text="Test print",
            font=("Segoe UI", 10, "bold"),
            bg="#0F1E3A",
            fg="white",
            activebackground="#1E293B",
            relief="flat",
            padx=14,
            pady=9,
            command=self._on_test_print,
        )
        self.test_btn.pack(side="left", expand=True, fill="x", padx=(6, 6))

        self.dash_btn = tk.Button(
            btn_row,
            text="Open dashboard",
            font=("Segoe UI", 10, "bold"),
            bg="#059669",
            fg="white",
            activebackground="#047857",
            relief="flat",
            padx=14,
            pady=9,
            command=self._open_dashboard,
        )
        self.dash_btn.pack(side="left", expand=True, fill="x", padx=(6, 0))

        startup_chk = tk.Checkbutton(
            body,
            text="Start PrintMate automatically when Windows starts",
            variable=self.autostart_var,
            command=self._on_toggle_autostart,
            font=("Segoe UI", 9),
            bg="#F8FAFC",
            fg="#334155",
        )
        startup_chk.pack(anchor="w", pady=(6, 2))

        tk.Label(
            body,
            textvariable=self.message_var,
            font=("Segoe UI", 9),
            fg="#475569",
            bg="#F8FAFC",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

    def show(self) -> None:
        self._update_fields()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self) -> None:
        self.root.withdraw()

    def _copy_phone_link(self) -> None:
        link = self.phone_link_var.get().split(" ")[0]
        self.root.clipboard_clear()
        self.root.clipboard_append(link)
        self.message_var.set(f"Copied phone link: {link}")

    def _open_dashboard(self) -> None:
        webbrowser.open(f"http://127.0.0.1:{self.port}/admin")

    def _on_printer_selected(self, _event=None) -> None:
        chosen = self.selected_printer_var.get()
        svc = self._get_service()
        if chosen and svc:
            svc.select_printer(chosen)
            cfg = load_config()
            cfg["selected_printer"] = chosen
            save_config(cfg)

    def _toggle_agent(self) -> None:
        svc = self._get_service()
        if not svc:
            return
        if svc.snapshot.running:
            svc.stop()
        else:
            svc.start()
        self._update_fields()

    def _on_test_print(self) -> None:
        svc = self._get_service()
        if not svc:
            messagebox.showerror("Test Print Failed", "Print service is not running yet.", parent=self.root)
            return
        outcome = svc.send_test_print()
        if outcome.status.value == "SPOOLER_COMPLETED":
            messagebox.showinfo(
                "Test Print Sent",
                f"Test page sent to Windows Print Spooler (Job ID: {outcome.spooler_job_id}).",
                parent=self.root,
            )
        else:
            messagebox.showerror(
                "Test Print Failed",
                outcome.error_message or "Could not print test page.",
                parent=self.root,
            )

    def _on_toggle_autostart(self) -> None:
        try:
            enabled = self.autostart_var.get()
            set_windows_startup(enabled)
            cfg = load_config()
            cfg["autostart"] = enabled
            save_config(cfg)
        except Exception as exc:
            messagebox.showerror("Startup Setting Error", str(exc), parent=self.root)
            self.autostart_var.set(is_windows_startup_enabled())

    def _update_fields(self) -> None:
        srv_ok = self._is_server_running()
        self.server_status_var.set(
            f"Running on port {self.port}" if srv_ok else "Starting..."
        )

        lan_ip, has_lan = pick_lan_ip()
        if has_lan:
            self.phone_link_var.set(f"http://{lan_ip}:{self.port}")
        else:
            self.phone_link_var.set(
                f"http://127.0.0.1:{self.port} (No Wi-Fi LAN IP detected)"
            )

        svc = self._get_service()
        if svc is None:
            self.agent_status_var.set("Initializing...")
            self.printer_status_var.set("Waiting for service...")
            return

        snap = svc.snapshot
        self.agent_status_var.set("Running" if snap.running else "Stopped")
        self.toggle_btn.configure(
            text="Stop printing" if snap.running else "Start printing",
            bg="#DC2626" if snap.running else "#2563EB",
        )
        self.pending_jobs_var.set(str(snap.pending_jobs_count))
        self.last_sync_var.set(
            snap.last_sync_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
            if snap.last_sync_at
            else "Never"
        )
        self.message_var.set(snap.last_message)

        printer_names = [p.name for p in snap.printers]
        self.printer_combo["values"] = printer_names
        if snap.selected_printer_name:
            self.selected_printer_var.set(snap.selected_printer_name)

        active_p = next((p for p in snap.printers if p.name == snap.selected_printer_name), None)
        if active_p:
            caps = ["Color" if active_p.supports_color else "B&W"]
            if active_p.supports_duplex:
                caps.append("Duplex")
            self.printer_status_var.set(
                f"{active_p.name} ({active_p.status.value}, {', '.join(caps)})"
            )
        else:
            self.printer_status_var.set("No printer detected")

    def _schedule_refresh(self) -> None:
        self._update_fields()
        self.root.after(1000, self._schedule_refresh)

    def run(self) -> None:
        svc = self._get_service()
        if svc:
            svc.start()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()

    def _on_close(self) -> None:
        if self._embedded_window:
            self.hide()
            return
        svc = self._get_service()
        if svc:
            svc.stop()
        self.root.destroy()
