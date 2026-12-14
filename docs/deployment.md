# PrintMate Cloud Deployment Guide

PrintMate separates the cloud web stack (Frontend + FastAPI Backend + Supabase PostgreSQL + Supabase Storage) from the local Windows Desktop Agent.

## 1. Supabase Setup (PostgreSQL + Private Storage)
1. Create a Supabase project at https://supabase.com.
2. In **Project Settings -> Database**, copy the connection string and format it for SQLAlchemy + psycopg:
   ```
   postgresql+psycopg://postgres:<DB_PASSWORD>@db.<PROJECT_REF>.supabase.co:5432/postgres?sslmode=require
   ```
3. In **Storage**, create a **Private** bucket named `printmate-documents` (ensure **Public bucket** is OFF).
4. Copy your **Project URL** (`SUPABASE_URL`) and **Service Role Key** (`SUPABASE_SERVICE_ROLE_KEY`) from **Project Settings -> API**.

## 2. Backend Deployment (Render)
1. Create a new **Web Service** on Render pointing to `backend/`.
2. Build Command:
   ```bash
   pip install -r requirements.txt
   ```
3. Start Command:
   ```bash
   alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```
4. Set Environment Variables (never hardcode secrets):
   - `APP_ENV=production`
   - `DEBUG=false`
   - `SECRET_KEY=<64-char random hex>`
   - `DATABASE_URL=<Supabase PostgreSQL URI>`
   - `STORAGE_BACKEND=supabase`
   - `SUPABASE_URL=<your-supabase-url>`
   - `SUPABASE_SERVICE_ROLE_KEY=<your-service-role-key>`
   - `SUPABASE_STORAGE_BUCKET=printmate-documents`
   - `CORS_ORIGINS=https://your-app.vercel.app`
   - `PRINTMATE_BOOTSTRAP_SECRET=<strong random secret>`
   - `INITIAL_ADMIN_EMAIL=mother@yourshop.com`
   - `INITIAL_ADMIN_PASSWORD=<strong password>`
   - `INITIAL_ADMIN_NAME=Shop Operator`

## 3. Frontend Deployment (Vercel)
1. Import the repository in Vercel with Root Directory set to `frontend`.
2. Framework Preset: **Vite** (`npm run build`, output `dist`).
3. Add Environment Variable:
   - `VITE_API_BASE_URL=https://your-backend.onrender.com/api`
4. Add `frontend/vercel.json` rewrite rule if needed for SPA routing (`/admin`, `/track/...` -> `/index.html`).

## 4. Security Checklist Before Going Live
- Verify `DEBUG=false` and `SECRET_KEY` is unique and >= 32 characters.
- Change `INITIAL_ADMIN_PASSWORD` and `PRINTMATE_BOOTSTRAP_SECRET` from example defaults.
- Confirm the Supabase bucket is **Private** (not public).
- Ensure the Windows Desktop Agent uses `https://` (`PRINTMATE_VERIFY_TLS=true`).
