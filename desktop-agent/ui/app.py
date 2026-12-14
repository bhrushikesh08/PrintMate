import tkinter as tk
from tkinter import messagebox, ttk

from agent.service import PrintMateAgentService
from agent.startup import is_windows_startup_enabled, set_windows_startup


class PrintMateDesktopUI:
    def __init__(self, service: PrintMateAgentService) -> None:
        self.service = service
        self.root = tk.Tk()
        self.root.title("PrintMate Desktop Agent")
        self.root.geometry("540x520")
        self.root.resizable(False, False)
        self.root.configure(bg="#F8FAFC")

        self.agent_status_var = tk.StringVar(value="Stopped")
        self.backend_status_var = tk.StringVar(value="Disconnected")
        self.printer_status_var = tk.StringVar(value="Checking...")
        self.pending_jobs_var = tk.StringVar(value="0")
        self.last_sync_var = tk.StringVar(value="Never")
        self.message_var = tk.StringVar(value="Ready")
        self.selected_printer_var = tk.StringVar(value=self.service.selected_printer_name)
        self.autostart_var = tk.BooleanVar(value=is_windows_startup_enabled())

        self._build_ui()
        self._schedule_refresh()

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg="#0F1E3A", pady=14, padx=20)
        header.pack(fill="x")
        tk.Label(
            header,
            text="PrintMate Desktop Agent",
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

        card = tk.Frame(body, bg="white", bd=1, relief="solid", padx=16, pady=14)
        card.pack(fill="x")

        rows = [
            ("PrintMate Agent Status:", self.agent_status_var),
            ("Backend Connection:", self.backend_status_var),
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

        printer_frame = tk.Frame(body, bg="#F8FAFC", pady=12)
        printer_frame.pack(fill="x")
        tk.Label(
            printer_frame,
            text="Select Shop Printer (USB Epson):",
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
        self.printer_combo.pack(fill="x", pady=(6, 0))
        self.printer_combo.bind("<<ComboboxSelected>>", self._on_printer_selected)

        btn_row = tk.Frame(body, bg="#F8FAFC", pady=10)
        btn_row.pack(fill="x")

        self.toggle_btn = tk.Button(
            btn_row,
            text="Start Agent",
            font=("Segoe UI", 11, "bold"),
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            relief="flat",
            padx=18,
            pady=10,
            command=self._toggle_agent,
        )
        self.toggle_btn.pack(side="left", expand=True, fill="x", padx=(0, 8))

        self.test_btn = tk.Button(
            btn_row,
            text="Test Print",
            font=("Segoe UI", 11, "bold"),
            bg="#0F1E3A",
            fg="white",
            activebackground="#1E293B",
            relief="flat",
            padx=18,
            pady=10,
            command=self._on_test_print,
        )
        self.test_btn.pack(side="left", expand=True, fill="x", padx=(8, 0))

        startup_chk = tk.Checkbutton(
            body,
            text="Start PrintMate automatically when Windows starts",
            variable=self.autostart_var,
            command=self._on_toggle_autostart,
            font=("Segoe UI", 9),
            bg="#F8FAFC",
            fg="#334155",
        )
        startup_chk.pack(anchor="w", pady=(8, 4))

        tk.Label(
            body,
            textvariable=self.message_var,
            font=("Segoe UI", 9),
            fg="#475569",
            bg="#F8FAFC",
            wraplength=480,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))

    def _on_printer_selected(self, _event=None) -> None:
        chosen = self.selected_printer_var.get()
        if chosen:
            self.service.select_printer(chosen)

    def _toggle_agent(self) -> None:
        if self.service.snapshot.running:
            self.service.stop()
        else:
            self.service.start()
        self._update_fields()

    def _on_test_print(self) -> None:
        outcome = self.service.send_test_print()
        if outcome.status.value == "SPOOLER_COMPLETED":
            messagebox.showinfo(
                "Test Print Sent",
                f"Test page sent to Windows Print Spooler (Job ID: {outcome.spooler_job_id}).",
            )
        else:
            messagebox.showerror(
                "Test Print Failed",
                outcome.error_message or "Could not print test page.",
            )

    def _on_toggle_autostart(self) -> None:
        try:
            set_windows_startup(self.autostart_var.get())
        except Exception as exc:
            messagebox.showerror("Startup Setting Error", str(exc))
            self.autostart_var.set(is_windows_startup_enabled())

    def _update_fields(self) -> None:
        snap = self.service.snapshot
        self.agent_status_var.set("Running" if snap.running else "Stopped")
        self.toggle_btn.configure(
            text="Stop Agent" if snap.running else "Start Agent",
            bg="#DC2626" if snap.running else "#2563EB",
        )
        self.backend_status_var.set("Connected" if snap.backend_connected else "Disconnected")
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
            caps = []
            if active_p.supports_color:
                caps.append("Color")
            else:
                caps.append("B&W")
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
        self.service.start()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()

    def _on_close(self) -> None:
        self.service.stop()
        self.root.destroy()
