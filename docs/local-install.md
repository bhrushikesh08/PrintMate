# PrintMate Shop PC Installation & User Guide

PrintMate runs completely on your Windows shop computer (no internet, no cloud account, and no Python setup required). Customers on the same shop Wi-Fi upload PDFs from their phone directly to your shop PC, and you approve and print them to your USB Epson printer with one click.

---

## 1. Before You Install
- Ensure your **Epson USB printer** is plugged in, turned on, and its official Windows printer driver is installed in **Windows Settings → Bluetooth & devices → Printers & scanners**.

## 2. Install PrintMate (Once per PC)
1. Double-click **`PrintMate-Setup.exe`** and accept the Windows administrator prompt (needed to install into Program Files and open the local Wi-Fi firewall rule on port `8000`).
2. Follow **Next → Install → Finish** (keep **"Start PrintMate automatically when Windows starts"** checked).
3. On first launch, the **PrintMate First-Time Setup** wizard opens:
   - Choose your **Operator Dashboard Password** (at least 12 characters). **Write this down** — it cannot be reset from inside the app.
   - Keep **Port** at `8000` (unless port `8000` is already in use on your PC).
   - Click **Finish Setup**.
4. The dashboard opens at `http://127.0.0.1:8000/admin` (or your chosen port) — sign in with username **`admin`** and the password you chose in the wizard.

## 3. Daily Shop Workflow
- Look for the **PrintMate icon** in the Windows system tray (bottom-right near the clock).
- Right-click the tray icon to:
  - **Open dashboard** (`http://127.0.0.1:8000/admin`)
  - **Copy phone link** (`http://<your-shop-pc-ip>:8000`) to share with customers or open on the shop phone over Wi-Fi
  - **Show QR code** to display the counter QR code, click **Save PNG**, and print it for your shop counter (the QR follows your PC's current Wi-Fi IP, so re-save and re-print it if your PC's IP changes)
  - **Show status window**, choose your **Printer**, run **Test print**, or **Start / Stop printing**
- When a customer uploads a PDF from the phone link, it appears on your dashboard. Click **View Document** → **PRINT NOW** → then **Mark as Completed** once printed and handed over.

## 4. Where Your Data Lives & How to Back Up
All shop data lives in:
```text
%LOCALAPPDATA%\PrintMate\
```
Inside that folder:
- `printmate.db` — order history and your hashed operator login
- `storage\` — active uploaded PDFs (automatically purged after retention)
- `config.json` — port, selected printer, and internal device secrets (no plain password is stored)
- `logs\printmate.log` — application diagnostics

To back up your shop history, copy `%LOCALAPPDATA%\PrintMate\` to a USB drive.

## 5. Uninstalling & Reinstalling
- Uninstalling PrintMate removes the Program Files binary, Start Menu shortcut, Windows Startup entry, and the Windows Firewall rule.
- **Uninstalling NEVER deletes `%LOCALAPPDATA%\PrintMate\`**, so if you reinstall or upgrade later, your operator account and order history remain intact.
