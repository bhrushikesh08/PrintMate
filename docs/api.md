# PrintMate REST API Reference

Base URL: `/api`

## Authentication
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/login` | Public (Rate-limited) | Login with username/email & password; returns access & refresh JWTs. |
| `POST` | `/api/auth/refresh` | Public | Exchange refresh JWT for a new access JWT. |
| `GET` | `/api/auth/me` | Authenticated | Get currently signed-in user profile. |

## Customer Portal
| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/orders/printer-capabilities` | Public | Returns live detected printer availability & supported features (color, duplex, paper sizes). |
| `POST` | `/api/orders/inspect` | Public (Rate-limited) | Validates PDF signature, size, encryption, and returns page count & dimensions. |
| `POST` | `/api/orders` | Public (Rate-limited) | Submits PDF & print settings (`Idempotency-Key` supported). Returns `order_code` and `tracking_token`. |
| `GET` | `/api/orders/{order_code}/status?token=...` | Tracking Token | Returns order status, print settings, and status timeline without internal DB IDs. |
| `GET` | `/api/orders/{order_code}/preview/page/{page}?token=...` | Tracking Token | Renders PNG preview of a specific PDF page. |

## Mother's Admin Dashboard
All endpoints require `Authorization: Bearer <admin_access_token>` (`ADMIN` role).

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/admin/dashboard` | Returns dashboard counters, printer indicator, and active order cards. |
| `GET` | `/api/admin/orders` | Search & filter orders (`scope=active|completed|all`, `status`, `search`). |
| `GET` | `/api/admin/orders/{order_id}` | Full order detail with status history. |
| `GET` | `/api/admin/orders/{order_id}/document/preview/{page}` | Renders PNG page preview via PyMuPDF. |
| `GET` | `/api/admin/orders/{order_id}/document/pdf` | Streams private PDF inline for embedded viewer. |
| `POST` | `/api/admin/orders/{order_id}/approve` | Approves order (`start_print=true` & `confirmed=true` enqueues `PrintJob`). |
| `POST` | `/api/admin/orders/{order_id}/reject` | Rejects order with reason. |
| `POST` | `/api/admin/orders/{order_id}/complete` | Marks a printed (`SPOOLER_COMPLETED`, `FAILED`, or `UNKNOWN`) order as `COMPLETED` after handover. |

## Windows Desktop Agent
All endpoints except `/register` and `/refresh` require `Authorization: Bearer <agent_access_token>` (`AGENT` role).

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/agent/register` | Registers/re-authenticates agent using `bootstrap_secret`; issues short-lived token + refresh token. |
| `POST` | `/api/agent/refresh` | Rotates short-lived agent access token. |
| `POST` | `/api/agent/heartbeat` | Updates online status and returns queued job count. |
| `GET` | `/api/agent/printer/status` | Lists printers registered under this agent. |
| `POST` | `/api/agent/printer/status` | Reports detected printers & driver capabilities (`supports_color`, `supports_duplex`, paper sizes). |
| `GET` | `/api/agent/jobs/next` | Atomically claims the oldest `QUEUED` print job and returns a single-use `claim_token`. |
| `GET` | `/api/agent/jobs/{job_id}/document` | Requires `X-Claim-Token` header; streams private PDF bytes. |
| `POST` | `/api/agent/jobs/{job_id}/acknowledge` | Marks job as `SUBMITTED_TO_SPOOLER`. |
| `POST` | `/api/agent/jobs/{job_id}/status` | Reports `SPOOLING`, `SPOOLER_COMPLETED`, `FAILED`, or `UNKNOWN`. |
