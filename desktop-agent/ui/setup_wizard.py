import socket
import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from typing import Any, Dict, Optional, Tuple

from agent.startup import set_windows_startup
from app_config import save_config

# Keep in sync with backend/app/core/config.py DEFAULT_INITIAL_ADMIN_PASSWORD
DEFAULT_INITIAL_ADMIN_PASSWORD = "ChangeMeStrongPassword123!"


def has_existing_admin(db_path: Path) -> bool:
    if not db_path.exists():
        return False
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute(
                "SELECT 1 FROM users WHERE role='ADMIN' LIMIT 1"
            ).fetchone()
            return row is not None
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def is_port_free(port: int) -> bool:
    if port < 1024 or port > 65535:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def run_setup_wizard(
    cfg: Dict[str, Any],
    db_path: Path,
    error_message: Optional[str] = None,
) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """
    Displays the first-run setup wizard modally.
    Returns (completed, admin_password_or_none, updated_cfg).
    Never stores the plain password on disk.
    """
    existing_admin = has_existing_admin(db_path)
    result: Dict[str, Any] = {"completed": False, "password": None}

    root = tk.Tk()
    root.title("PrintMate First-Time Setup")
    base_h = 490 if not existing_admin else 360
    if error_message:
        base_h += 48
    root.geometry(f"480x{base_h}")
    root.resizable(False, False)
    root.configure(bg="#F8FAFC")

    header = tk.Frame(root, bg="#0F1E3A", pady=14, padx=20)
    header.pack(fill="x")
    tk.Label(
        header,
        text="Welcome to PrintMate",
        font=("Segoe UI", 15, "bold"),
        fg="white",
        bg="#0F1E3A",
    ).pack(anchor="w")
    tk.Label(
        header,
        text="One-time setup for this shop computer.",
        font=("Segoe UI", 9),
        fg="#CBD5E1",
        bg="#0F1E3A",
    ).pack(anchor="w")

    body = tk.Frame(root, bg="#F8FAFC", padx=22, pady=18)
    body.pack(fill="both", expand=True)

    if error_message:
        err_box = tk.Frame(body, bg="#FEF2F2", bd=1, relief="solid", padx=10, pady=8)
        err_box.pack(fill="x", pady=(0, 10))
        tk.Label(
            err_box,
            text=error_message,
            font=("Segoe UI", 9, "bold"),
            fg="#991B1B",
            bg="#FEF2F2",
            wraplength=410,
            justify="left",
        ).pack(anchor="w")

    pw_var = tk.StringVar()
    pw2_var = tk.StringVar()
    port_var = tk.StringVar(value=str(cfg.get("port", 8000)))
    autostart_var = tk.BooleanVar(value=bool(cfg.get("autostart", True)))

    if existing_admin:
        notice = tk.Frame(body, bg="#ECFDF5", bd=1, relief="solid", padx=12, pady=10)
        notice.pack(fill="x", pady=(0, 14))
        tk.Label(
            notice,
            text="Existing shop data found",
            font=("Segoe UI", 10, "bold"),
            fg="#065F46",
            bg="#ECFDF5",
        ).pack(anchor="w")
        tk.Label(
            notice,
            text="Your existing operator account and order history will be preserved.",
            font=("Segoe UI", 9),
            fg="#047857",
            bg="#ECFDF5",
            wraplength=400,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))
    else:
        tk.Label(
            body,
            text="Operator Dashboard Password (min 12 characters):",
            font=("Segoe UI", 10, "bold"),
            fg="#0F1E3A",
            bg="#F8FAFC",
        ).pack(anchor="w")
        pw_entry = tk.Entry(body, textvariable=pw_var, show="*", font=("Segoe UI", 10), width=40)
        pw_entry.pack(fill="x", pady=(4, 8))
        pw_entry.focus_set()

        tk.Label(
            body,
            text="Confirm Password:",
            font=("Segoe UI", 10, "bold"),
            fg="#0F1E3A",
            bg="#F8FAFC",
        ).pack(anchor="w")
        tk.Entry(body, textvariable=pw2_var, show="*", font=("Segoe UI", 10), width=40).pack(
            fill="x", pady=(4, 4)
        )

        tk.Label(
            body,
            text="Write this down. It cannot be reset from inside the app.",
            font=("Segoe UI", 8),
            fg="#B45309",
            bg="#F8FAFC",
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(
            body,
            text="Dashboard username: admin",
            font=("Segoe UI", 9, "bold"),
            fg="#0F1E3A",
            bg="#F8FAFC",
        ).pack(anchor="w")
        tk.Label(
            body,
            text="You will use this with your password to sign in.",
            font=("Segoe UI", 8),
            fg="#475569",
            bg="#F8FAFC",
        ).pack(anchor="w", pady=(0, 10))

    port_row = tk.Frame(body, bg="#F8FAFC")
    port_row.pack(fill="x", pady=(4, 10))
    tk.Label(
        port_row,
        text="Port (Advanced):",
        font=("Segoe UI", 9, "bold"),
        fg="#334155",
        bg="#F8FAFC",
    ).pack(side="left")
    tk.Entry(port_row, textvariable=port_var, font=("Segoe UI", 9), width=10).pack(
        side="left", padx=(8, 0)
    )

    tk.Checkbutton(
        body,
        text="Start PrintMate when Windows starts",
        variable=autostart_var,
        font=("Segoe UI", 9),
        bg="#F8FAFC",
        fg="#0F1E3A",
    ).pack(anchor="w", pady=(4, 14))

    btn_row = tk.Frame(body, bg="#F8FAFC")
    btn_row.pack(fill="x", side="bottom")

    def on_cancel() -> None:
        result["completed"] = False
        root.destroy()

    def on_finish() -> None:
        if not existing_admin:
            p1 = pw_var.get()
            p2 = pw2_var.get()
            if p1.strip().lower() == DEFAULT_INITIAL_ADMIN_PASSWORD.lower():
                messagebox.showerror(
                    "Sample Password Not Allowed",
                    "That password is the built-in sample. Choose your own.",
                    parent=root,
                )
                return
            if len(p1) < 12:
                messagebox.showerror(
                    "Weak Password",
                    "Please enter a password of at least 12 characters.",
                    parent=root,
                )
                return
            if p1 != p2:
                messagebox.showerror(
                    "Password Mismatch",
                    "The two passwords do not match.",
                    parent=root,
                )
                return
            result["password"] = p1

        try:
            port_num = int(port_var.get().strip())
        except ValueError:
            messagebox.showerror(
                "Invalid Port",
                "Port must be a number between 1024 and 65535.",
                parent=root,
            )
            return

        if not is_port_free(port_num):
            messagebox.showerror(
                "Port In Use",
                f"Port {port_num} is already in use by another program. Please choose another port.",
                parent=root,
            )
            return

        cfg["port"] = port_num
        cfg["autostart"] = bool(autostart_var.get())
        save_config(cfg)

        try:
            set_windows_startup(cfg["autostart"])
        except Exception:
            pass

        result["completed"] = True
        root.destroy()

    tk.Button(
        btn_row,
        text="Cancel",
        font=("Segoe UI", 10),
        bg="#E2E8F0",
        fg="#0F1E3A",
        relief="flat",
        padx=16,
        pady=8,
        command=on_cancel,
    ).pack(side="left")

    tk.Button(
        btn_row,
        text="Finish Setup",
        font=("Segoe UI", 10, "bold"),
        bg="#2563EB",
        fg="white",
        activebackground="#1D4ED8",
        relief="flat",
        padx=20,
        pady=8,
        command=on_finish,
    ).pack(side="right")

    root.protocol("WM_DELETE_WINDOW", on_cancel)
    root.mainloop()
    return bool(result["completed"]), result["password"], cfg
