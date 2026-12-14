# PrintMate Windows Desktop Agent Installation Guide

This guide explains how to set up the **PrintMate Desktop Agent** on the Windows 10/11 computer connected to your Epson USB printer.

## 1. Prerequisites
- Windows 10 or Windows 11 (64-bit)
- Official Epson printer driver installed and working in Windows **Printers & scanners**
- USB cable connected from the Epson printer to the PC
- Internet access to reach your deployed PrintMate Backend API (`https://...`)

> **Important:** PrintMate never installs or alters printer drivers automatically. Always install your Epson driver from Epson's official installer first.

## 2. Running from Source (Development)

```powershell
cd desktop-agent
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `desktop-agent\.env`:

```env
PRINTMATE_BACKEND_URL=https://your-backend.onrender.com/api
PRINTMATE_AGENT_NAME=Home-Shop-Epson-PC
PRINTMATE_DEVICE_ID=home-shop-pc-01
PRINTMATE_BOOTSTRAP_SECRET=your-shared-bootstrap-secret
PRINTMATE_POLL_INTERVAL_SECONDS=4
```

Launch the desktop app:

```powershell
python main.py
```

## 3. Packaging as a Standalone Windows `.exe` (PyInstaller)

On a Windows machine with `desktop-agent\.venv` activated:

```powershell
cd desktop-agent
pyinstaller --clean printmate_agent.spec
```

The standalone executable will be generated at:
`desktop-agent\dist\PrintMateAgent.exe`

Place `PrintMateAgent.exe` in a dedicated folder (e.g. `C:\PrintMate\`) alongside a `.env` file containing the backend URL and bootstrap secret.

## 4. Operator Daily Workflow
1. Turn on the Epson USB printer and check paper/ink.
2. Open **PrintMate Desktop Agent** (or enable **"Start PrintMate automatically when Windows starts"** in the app window).
3. Verify the window shows:
   - **PrintMate Agent Status:** Running
   - **Backend Connection:** Connected
   - **Connected Printer:** Your Epson model (`CONNECTED`)
4. Optionally click **Test Print** once to confirm USB printing works.
5. Open Mother's Admin Dashboard in Chrome/Edge (`https://your-site.vercel.app/admin`) to preview incoming customer PDFs and click **PRINT NOW**.
