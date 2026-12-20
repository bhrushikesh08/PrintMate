import logging
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

from PIL import Image, ImageTk

from app_qr import build_qr_image, upload_url

logger = logging.getLogger("printmate.qr_window")

_active_qr_window: Optional[tk.Toplevel] = None


def show_qr_window(root: tk.Tk, port: int) -> None:
    global _active_qr_window

    url = upload_url(port)
    if _active_qr_window is not None:
        try:
            if _active_qr_window.winfo_exists():
                updater = getattr(_active_qr_window, "_update_qr_url", None)
                if callable(updater):
                    updater(url)
                _active_qr_window.deiconify()
                _active_qr_window.lift()
                _active_qr_window.focus_force()
                return
        except tk.TclError:
            pass
        _active_qr_window = None

    win = tk.Toplevel(root)
    _active_qr_window = win
    win.title("PrintMate QR code")
    win.resizable(False, False)
    win.configure(bg="#0F1E3A")

    def _on_destroy(event: tk.Event) -> None:
        global _active_qr_window
        if event.widget is win and _active_qr_window is win:
            _active_qr_window = None

    win.bind("<Destroy>", _on_destroy)

    header = tk.Frame(win, bg="#0F1E3A", padx=20, pady=14)
    header.pack(fill="x")
    tk.Label(
        header,
        text="PrintMate Customer QR Code",
        font=("Segoe UI", 13, "bold"),
        fg="white",
        bg="#0F1E3A",
    ).pack(anchor="w")
    tk.Label(
        header,
        text="Customers on the shop Wi-Fi can scan this to open the upload page.",
        font=("Segoe UI", 9),
        fg="#CBD5E1",
        bg="#0F1E3A",
    ).pack(anchor="w", pady=(2, 0))

    body = tk.Frame(win, bg="#0F1E3A", padx=20, pady=6)
    body.pack(fill="both", expand=True)

    qr_slot = tk.Frame(body, bg="#0F1E3A")
    qr_slot.pack(fill="x")

    url_entry = tk.Entry(
        body,
        font=("Segoe UI", 10, "bold"),
        fg="#F8FAFC",
        bg="#1E293B",
        readonlybackground="#1E293B",
        selectbackground="#2563EB",
        selectforeground="white",
        relief="flat",
        bd=8,
        justify="center",
        width=max(len(url) + 4, 34),
    )
    url_entry.pack(fill="x", pady=(0, 8))

    status_var = tk.StringVar(value="")
    tk.Label(
        body,
        textvariable=status_var,
        font=("Segoe UI", 9),
        fg="#93C5FD",
        bg="#0F1E3A",
    ).pack(pady=(0, 10))

    btn_row = tk.Frame(win, bg="#0F1E3A", padx=20, pady=14)
    btn_row.pack(fill="x")

    state: dict[str, object] = {"url": url, "pil": None}

    def _save_png() -> None:
        qr_pil = state.get("pil")
        if not isinstance(qr_pil, Image.Image):
            messagebox.showerror(
                "Save Failed",
                "QR code image is unavailable.",
                parent=win,
            )
            return
        desktop_dir = Path.home() / "Desktop"
        dialog_kwargs = {
            "parent": win,
            "title": "Save PrintMate QR Code",
            "defaultextension": ".png",
            "filetypes": [("PNG Image", "*.png")],
            "initialfile": "printmate-qr.png",
        }
        if desktop_dir.is_dir():
            dialog_kwargs["initialdir"] = str(desktop_dir)
        target_path = filedialog.asksaveasfilename(**dialog_kwargs)
        if not target_path:
            return
        try:
            qr_pil.save(target_path, format="PNG")
            status_var.set(f"Saved PNG: {Path(target_path).name}")
        except Exception as exc:
            logger.exception("Failed to save QR PNG to %s", target_path)
            messagebox.showerror("Save Failed", str(exc), parent=win)

    def _copy_link() -> None:
        current_url = str(state.get("url", ""))
        try:
            win.clipboard_clear()
            win.clipboard_append(current_url)
            win.update()
            status_var.set("Link copied to clipboard.")
        except Exception:
            url_entry.focus_set()
            url_entry.selection_range(0, tk.END)
            status_var.set("Press Ctrl+C to copy the selected link.")

    save_btn = tk.Button(
        btn_row,
        text="Save PNG",
        font=("Segoe UI", 9, "bold"),
        bg="#2563EB",
        fg="white",
        activebackground="#1D4ED8",
        activeforeground="white",
        disabledforeground="#94A3B8",
        relief="flat",
        padx=14,
        pady=7,
        command=_save_png,
    )
    save_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))

    tk.Button(
        btn_row,
        text="Copy link",
        font=("Segoe UI", 9, "bold"),
        bg="#1E293B",
        fg="white",
        activebackground="#334155",
        activeforeground="white",
        relief="flat",
        padx=14,
        pady=7,
        command=_copy_link,
    ).pack(side="left", expand=True, fill="x", padx=(0, 6))

    tk.Button(
        btn_row,
        text="Close",
        font=("Segoe UI", 9, "bold"),
        bg="#334155",
        fg="white",
        activebackground="#475569",
        activeforeground="white",
        relief="flat",
        padx=14,
        pady=7,
        command=win.destroy,
    ).pack(side="left", expand=True, fill="x")

    def _update_qr_url(target_url: str) -> None:
        state["url"] = target_url
        status_var.set("")

        url_entry.configure(state="normal", width=max(len(target_url) + 4, 34))
        url_entry.delete(0, tk.END)
        url_entry.insert(0, target_url)
        url_entry.configure(state="readonly")

        for child in qr_slot.winfo_children():
            child.destroy()

        qr_pil: Optional[Image.Image] = None
        photo: Optional[ImageTk.PhotoImage] = None
        try:
            qr_pil = build_qr_image(target_url)
            photo = ImageTk.PhotoImage(qr_pil)
        except Exception:
            logger.exception("Failed to generate QR code for %s", target_url)
            qr_pil = None
            photo = None

        state["pil"] = qr_pil
        if qr_pil is not None and photo is not None:
            setattr(win, "_qr_photo", photo)
            setattr(win, "_qr_image", qr_pil)
            qr_frame = tk.Frame(qr_slot, bg="white", padx=8, pady=8)
            qr_frame.pack(pady=(4, 12))
            tk.Label(qr_frame, image=photo, bg="white").pack()
            save_btn.configure(state="normal")
        else:
            setattr(win, "_qr_photo", None)
            setattr(win, "_qr_image", None)
            tk.Label(
                qr_slot,
                text="QR code could not be drawn. Use the upload link below.",
                font=("Segoe UI", 10, "bold"),
                fg="#FCA5A5",
                bg="#1E293B",
                padx=16,
                pady=24,
                wraplength=320,
                justify="center",
            ).pack(fill="x", pady=(4, 12))
            save_btn.configure(state="disabled")

    setattr(win, "_update_qr_url", _update_qr_url)
    _update_qr_url(url)

    win.lift()
    win.focus_force()
