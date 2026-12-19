# PrintMate Local Windows Build Guide (Developer / Release Machine)

This guide is for building the single-installer Windows release (`PrintMate-Setup.exe`) from source.

## 1. Prerequisites on the Build Machine
- Windows 10 or Windows 11 (64-bit)
- **Node.js** (v18+ / v22+ with `npm`)
- **Python 3.12** (64-bit)
- **Inno Setup 6** installed in the default location (`C:\Program Files (x86)\Inno Setup 6\ISCC.exe` or `C:\Program Files\Inno Setup 6\ISCC.exe`)

## 2. One-Command Release Build

Run from the repository root in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File desktop-agent\build_local_installer.ps1
```

### What `build_local_installer.ps1` Does
1. Builds the React/Vite frontend (`frontend\dist`) and stages it into `desktop-agent\frontend_dist`.
2. Checks `desktop-agent\assets\printmate.ico` (generates a placeholder icon if missing).
3. Installs both `desktop-agent\requirements.txt` and `backend\requirements.txt` into `desktop-agent\.venv`.
4. Runs PyInstaller using [printmate_local.spec](file:///C:/Users/LENOVO/Desktop/under%20development%20HM/Printmate%20MOM/printmate/desktop-agent/printmate_local.spec) (`one-dir`, `--noconfirm`, no console window) producing `desktop-agent\dist\PrintMate\PrintMate.exe`.
5. Compiles [printmate_local.iss](file:///C:/Users/LENOVO/Desktop/under%20development%20HM/Printmate%20MOM/printmate/installer/printmate_local.iss) with Inno Setup 6 (`ISCC.exe`) producing `installer\Output\PrintMate-Setup.exe`.

## 3. Port & Firewall Coupling
- By default, the installer opens Windows Firewall TCP port **`8000`** (`netsh advfirewall firewall add rule name="PrintMate" dir=in action=allow protocol=TCP localport=8000`) so phones on the shop Wi-Fi can reach the upload page.
- If you change `AppPort` in `installer\printmate_local.iss` or the shop changes the port in the first-run wizard, update the Windows Firewall rule to match the new port.

## 4. Release Checklist
- [ ] `frontend` tests and `npm run build` pass.
- [ ] `backend` and `desktop-agent` `pytest` suites pass.
- [ ] `desktop-agent\dist\PrintMate\PrintMate.exe` launches the setup wizard cleanly without a console window.
- [ ] `installer\Output\PrintMate-Setup.exe` installs cleanly on a fresh Windows 10/11 PC with no Python installed.
