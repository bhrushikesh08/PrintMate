# PrintMate Architecture

> **Tagline:** Smart Printing. Made Simple.

## 1. System Overview

PrintMate bridges a public-facing web ordering experience with a locally connected USB Epson printer on a Windows 10/11 shop computer without exposing the local machine or USB printer to the public internet.

```
+-----------------------+         HTTPS          +----------------------------+
|   Customer Browser    | ---------------------> |                            |
| (React + Vite SPA)    |                        |   FastAPI Cloud Backend    |
+-----------------------+                        |   (REST API + RBAC + PDF   |
                                                 |    Validation + Preview)   |
+-----------------------+         HTTPS          |                            |
| Mother's Admin Portal | ---------------------> |                            |
| (React + Vite SPA)    |                        +-------------+--------------+
+-----------------------+                                      |
                                                               |
                                           +-------------------+-------------------+
                                           |                                       |
                                           v                                       v
                              +-------------------------+             +-------------------------+
                              |  PostgreSQL Database    |             |  Private Object Storage |
                              | (Supabase / Local SQL)  |             | (Supabase Storage/Local)|
                              +-------------------------+             +-------------------------+
                                           ^
                                           | Outbound Authenticated HTTPS Polling
                                           | (Short-lived JWT + Refresh Token)
                              +------------+------------+
                              | PrintMate Windows Agent |
                              | (Python + PyMuPDF +     |
                              |  pywin32 + Tkinter UI)  |
                              +------------+------------+
                                           | Windows GDI / Print Spooler API
                                           v
                              +-------------------------+
                              |  Epson USB Printer      |
                              |  (Driver-Detected Caps) |
                              +-------------------------+
```

## 2. Core Design Principles

1. **Outbound-Only Agent Communication:**
   The Windows Desktop Agent never opens an inbound port or public endpoint. It authenticates outbound to the FastAPI backend using device registration credentials and short-lived JWTs, polling for `QUEUED` jobs and reporting printer capabilities and spooler status.
2. **Driver-Truth Capability Enforcement:**
   Printer features (duplex/double-sided printing, color mode, supported paper sizes) are dynamically probed from the installed Windows printer driver (`win32print.DeviceCapabilities` & `DEVMODE`). Unsupported options are hidden/disabled in the Customer UI and rejected by backend validation rather than silently ignored.
3. **Human-in-the-Loop Approval:**
   Customer orders always land in `READY_FOR_APPROVAL`. Only an authenticated Admin (Mother) can review the document preview and trigger **Approve** or **PRINT NOW** (with confirmation), moving the order to `QUEUED`.
4. **Honest Spooler Reporting & Duplicate Protection:**
   - Every print request uses idempotency keys and atomic database job claiming (`QUEUED` -> claimed by one `PrintJob`).
   - Print job states strictly distinguish `SUBMITTED_TO_SPOOLER`, `SPOOLING`, `SPOOLER_COMPLETED`, `FAILED`, and `UNKNOWN`.
   - Failed or uncertain print jobs are **never** automatically resubmitted to prevent wasted paper and duplicate prints.
5. **Private Document Handling:**
   - Uploaded PDFs are validated via `%PDF-` signature, PyMuPDF parsing, size limits, and SHA-256 hashing.
   - Files reside in private storage (`STORAGE_BACKEND=supabase` or private local directory). Customers and Admins view previews through authenticated/token-protected API endpoints. Internal database IDs and storage keys are never exposed to customers.
   - Desktop Agent downloads PDFs into a restricted temporary folder and cleans them up immediately after spooler submission completes or fails.

## 3. Order Lifecycle State Machine

```
RECEIVED -> PROCESSING -> READY_FOR_APPROVAL
                              |
                +-------------+-------------+
                |                           |
                v                           v
            REJECTED                    APPROVED
                                            |
                                            v
                                         QUEUED
                                            |
                                            v
                                   SUBMITTED_TO_SPOOLER
                                            |
                                            v
                                        SPOOLING
                                            |
                        +-------------------+-------------------+
                        |                   |                   |
                        v                   v                   v
                SPOOLER_COMPLETED        FAILED              UNKNOWN
                        |
                        v
                    COMPLETED
```

Only the operator can set `COMPLETED` (via `POST /api/admin/orders/{order_id}/complete`, also allowed from `FAILED` or `UNKNOWN` after verifying physical output). Every transition is recorded in `order_status_history` and `audit_logs`.

## 4. Component Breakdown

- **`backend/`**: Modular FastAPI application, SQLAlchemy 2.0 ORM, Alembic migrations, PyMuPDF PDF inspection/rendering, storage abstraction, RBAC JWT auth (`CUSTOMER`, `ADMIN`, `AGENT`), rate limiting, structured logging.
- **`frontend/`**: React + Vite + TypeScript + Tailwind CSS + Lucide Icons. Includes the Customer Portal (`/`), Order Tracker (`/track`), and Mother's Simplified Admin Dashboard (`/admin`). Localization-ready (`i18n` dictionary structure supporting English now and Telugu next).
- **`desktop-agent/`**: Windows Python application with `pywin32` spooler/driver engine, PyMuPDF page renderer, resilient HTTPS polling client, temporary file janitor, Tkinter operator UI, and PyInstaller build spec.
