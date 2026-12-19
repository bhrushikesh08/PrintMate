# PrintMate — Intelligent Printing Automation System

> **Smart Printing. Made Simple.**

PrintMate is a complete local printing management and Windows desktop automation system built for a home or small shop printing business. One Windows 10/11 shop PC runs the FastAPI backend, the web interface, local SQLite database, private PDF storage, and the Windows Print Spooler loop. Customers upload PDFs from a phone over the shop Wi-Fi, the operator (Mother) reviews the document preview and clicks **PRINT NOW**, and PrintMate prints directly to the USB-connected Epson printer.

---

## Features

- **All-in-One Local Windows App (`desktop-agent/`):**
  - First-run setup wizard (sets operator password, port, and Windows autostart), single-instance lock, system tray icon, status window, and LAN phone upload link.
  - Embeds the FastAPI backend, built React frontend, SQLite database, and Windows USB printing loop into one standalone installer (`PrintMate-Setup.exe`).
- **Customer Web Portal (`frontend/`):**
  - Drag-and-drop PDF upload with signature validation, file size check, page counting, and instant local PDF preview.
  - Dynamic print preferences (**Black & White / Colour**, **Copies**, **Paper Size**, **Single / Double-sided**, **All / Custom page range**) driven by real Windows printer driver capabilities.
  - Idempotent order submission with unique Order ID (`PM-...`) and secure private tracking token (`/track`).
- **Mother's Operator Admin Dashboard (`frontend/src/pages/AdminDashboardPage.tsx`):**
  - High-clarity, beginner-friendly UI with large buttons, live counts (**New Orders**, **Waiting for Approval**, **Printing**, **Completed Orders**, **Today's Total Orders**), and live Printer Status Banner (**Printer Connected**, **Printer Offline**, **Printer Error**, **Agent Disconnected**).
  - Embedded Print Preview modal with page-by-page image view, full PDF view, estimated sheet count, a prominent **PRINT NOW** button with confirmation dialog, and **Mark as Completed** handover closeout.
  - Searchable & filterable Completed Orders history.
- **Modular FastAPI Backend (`backend/`):**
  - Role-Based Access Control (`CUSTOMER`, `ADMIN`, `AGENT`) with JWT access tokens, same-origin httpOnly refresh cookies, and bcrypt password hashing.
  - SQLite (local shop mode) and PostgreSQL (hosted mode) with Alembic migrations.
  - PyMuPDF validation, metadata extraction, private page preview rendering, and automatic document retention purging.
  - Controlled order lifecycle (`RECEIVED` -> `PROCESSING` -> `READY_FOR_APPROVAL` -> `APPROVED` -> `QUEUED` -> `SUBMITTED_TO_SPOOLER` -> `SPOOLING` -> `SPOOLER_COMPLETED` -> `COMPLETED` (operator closes the job) / `FAILED` / `UNKNOWN`) with atomic job claiming and duplicate-print protection.
- **Windows Printing Engine (`desktop-agent/printing/`):**
  - Real Windows `pywin32` (`win32print` + `win32ui`) printer discovery, `DeviceCapabilities` inspection, GDI PDF printing, and Windows Spooler job tracking.

---

## Project Structure

```
printmate/
├── desktop-agent/     # Unified Windows app shell (launcher, tray, wizard, printing engine)
├── backend/           # FastAPI + SQLAlchemy 2.0 + Alembic + PyMuPDF
├── frontend/          # React + Vite + TypeScript + Tailwind CSS + Lucide Icons
├── installer/         # Inno Setup 6 installer script (PrintMate-Setup.exe)
├── docs/              # Local install, local build, architecture, API reference
└── docker-compose.yml
```

---

## Quick Start (Local Windows Shop App)

### Option 1: Install `PrintMate-Setup.exe` (No Python / No CLI)
See [docs/local-install.md](docs/local-install.md) for the shop PC setup, or [docs/local-build.md](docs/local-build.md) to build `PrintMate-Setup.exe` using `desktop-agent\build_local_installer.ps1`.

### Option 2: Run the Unified Local App from Source
1. Build the frontend once so FastAPI can serve it:
   ```powershell
   cd frontend
   npm.cmd install
   npm.cmd run build
   ```
2. Launch the local app from `desktop-agent/`:
   ```powershell
   cd ..\desktop-agent
   .\.venv\Scripts\python.exe main.py
   ```
   *(Pass `--mock-printer` if testing without a physical Epson printer connected.)*

---

## Documentation
- [Shop PC Installation Guide](docs/local-install.md)
- [Windows Installer Build Guide](docs/local-build.md)
- [Architecture Overview](docs/architecture.md)
- [REST API Reference](docs/api.md)

---

## Legacy: Hosted Cloud Deployment (Vercel + Render + Supabase)

If you want to run the frontend and backend in the cloud instead of all-in-one on the shop PC, see [docs/deployment.md](docs/deployment.md) and run `backend/` (`uvicorn app.main:app`), `frontend/` (`npm.cmd run dev`), and `desktop-agent/` separately.
