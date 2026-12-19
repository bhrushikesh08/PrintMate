# PrintMate Installation Guide

PrintMate ships as a **one-click local Windows desktop application** (`PrintMate-Setup.exe`) that runs the web portal, database, local PDF storage, and Epson USB printing loop together on one Windows 10/11 shop PC.

- **Shop Operators (End Users):** See [local-install.md](file:///C:/Users/LENOVO/Desktop/under%20development%20HM/Printmate%20MOM/printmate/docs/local-install.md) for installing `PrintMate-Setup.exe` and connecting your shop phone over Wi-Fi.
- **Developers / Release Builds:** See [local-build.md](file:///C:/Users/LENOVO/Desktop/under%20development%20HM/Printmate%20MOM/printmate/docs/local-build.md) for building `PrintMate-Setup.exe` using `desktop-agent\build_local_installer.ps1`.

---

## Running from Source (Development)

```powershell
# From desktop-agent/ (starts unified FastAPI + SPA + Embedded Print Agent + Tray)
cd desktop-agent
.\.venv\Scripts\python.exe main.py --mock-printer
```

Pass `--headless` to run without the system tray UI, or `--setup` to re-open the first-run wizard.

---

## Legacy Hosted Deployment (Vercel + Render + Supabase)

If you prefer hosting the web portal and database in the cloud instead of running everything locally on the shop PC, follow [deployment.md](file:///C:/Users/LENOVO/Desktop/under%20development%20HM/Printmate%20MOM/printmate/docs/deployment.md).
