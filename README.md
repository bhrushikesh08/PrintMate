# PrintMate — Intelligent Printing Automation System

> **Smart Printing. Made Simple.**

PrintMate is a production-oriented web printing management and Windows desktop automation system built for a home-based printing business. Customers upload PDFs and select print preferences online; the shop operator (Mother) reviews an instant preview on a simplified dashboard and clicks one large **PRINT NOW** button; the local Windows Desktop Agent securely fetches the approved PDF and prints it to a USB-connected Epson printer via the Windows Print Spooler.

---

## Features

- **Customer Web Portal** (`frontend/`):
  - Drag-and-drop PDF upload with signature validation, file size check, page counting, and instant local PDF preview.
  - Dynamic print preferences (**Black & White / Colour**, **Copies**, **Paper Size**, **Single / Double-sided**, **All / Custom page range**) driven by real Windows printer driver capabilities.
  - Idempotent order submission with unique Order ID (`PM-...`) and secure private tracking token (`/track`).
- **Mother's Operator Admin Dashboard** (`frontend/src/pages/AdminDashboardPage.tsx`):
  - High-clarity, beginner-friendly UI with large buttons, live counts (**New Orders**, **Waiting for Approval**, **Printing**, **Completed Orders**, **Today's Total Orders**), and live Printer Status Banner (**Printer Connected**, **Printer Offline**, **Printer Error**, **Agent Disconnected**).
  - Embedded Print Preview modal with page-by-page image view, full PDF view, estimated sheet count, and a prominent **PRINT NOW** button with confirmation dialog.
  - Searchable & filterable Completed Orders history.
- **Modular FastAPI Backend** (`backend/`):
  - Role-Based Access Control (`CUSTOMER`, `ADMIN`, `AGENT`) with JWT access/refresh tokens and bcrypt password hashing.
  - PostgreSQL (production / Supabase) and SQLite (local dev) with Alembic migrations.
  - PyMuPDF validation, metadata extraction, and private page preview rendering.
  - Private storage abstraction supporting local private directory and Supabase Storage.
  - Controlled order lifecycle (`RECEIVED` -> `PROCESSING` -> `READY_FOR_APPROVAL` -> `APPROVED` -> `QUEUED` -> `SUBMITTED_TO_SPOOLER` -> `SPOOLING` -> `SPOOLER_COMPLETED` / `FAILED` / `UNKNOWN`) with atomic job claiming and duplicate-print protection.
- **Windows Desktop Agent** (`desktop-agent/`):
  - Outbound-only authenticated HTTPS polling (never exposes a public printing endpoint).
  - Real Windows `pywin32` (`win32print` + `win32ui`) printer discovery, `DeviceCapabilities` inspection, GDI PDF printing, and Windows Spooler job tracking.
  - Local processed-job ledger + automatic temporary file cleanup + optional Windows Startup toggle + PyInstaller spec (`printmate_agent.spec`).

---

## Project Structure

```
printmate/
├── frontend/          # React + Vite + TypeScript + Tailwind CSS + Lucide Icons
├── backend/           # FastAPI + SQLAlchemy 2.0 + Alembic + PyMuPDF
├── desktop-agent/     # Windows Python Agent + pywin32 + PyMuPDF + Tkinter UI
├── docs/              # Architecture, API Reference, Windows Install, Cloud Deployment
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## Quick Start (Local Development)

### 1. Backend (FastAPI + SQLite + PyMuPDF)
```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```
Open `http://localhost:5173` for the Customer Website and `http://localhost:5173/admin` for Mother's Dashboard.

### 3. Windows Desktop Agent
```powershell
cd desktop-agent
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

---

## Documentation
- [Architecture Overview](docs/architecture.md)
- [REST API Reference](docs/api.md)
- [Windows Desktop Agent Installation](docs/installation.md)
- [Cloud Deployment Guide (Vercel + Render + Supabase)](docs/deployment.md)
