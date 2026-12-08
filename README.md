# LYARI HERITAGE – Digital Museum & Cultural Archive

> **Every Street Has a Story. Every Building Has a History. Every Talent Deserves Recognition.**

- **Founder Organization / Project Director:** Mehir Ghar Lyari
- **Super Admin:** Orangzaib Baloch (`orangzaibjan11@gmail.com`)
- **Languages:** English (LTR), Urdu (RTL), Balochi (RTL)

## Key Features Implemented
- **13 Independent Research Departments** (`/departments`, `/departments/<slug>`): Lyari History, Heritage Buildings Protection, Historical Roads & Chowks, Football & Sports, Political Research, Culture & Traditions, Writers/Poets/Artists, Community Problems & Solutions, Old Lyari vs Modern Lyari, Oral History, Research Library, Interactive Heritage Map, and Government Heritage Protection & Action Desk.
- **Old vs Modern Lyari Slider** (`/old-vs-modern`): Interactive before-and-after photo comparison slider.
- **Team & Governance** (`/team`): Preserves exact team spelling variations (`Fahaim Shad` / `Fahim Shad`, `Amjid Buladi` / `Amjid Bulaidi`) without auto-merging.
- **8-Stage Editorial Workflow & Verification Labels**: `Draft → Submitted → Editorial Review → Correction Requested → Resubmitted → Approved → Published → Archived`, with `Verified`, `Partially Verified`, `Oral History`, `Disputed`, and `Unverified` labels.
- **Public Contribution & Tracking** (`/contribute`, `/contribute/track`): Private moderation queue with tracking code lookup and mandatory consent & copyright declarations.
- **Grounded AI Heritage Research Assistant** (`/assistant`, `/api/assistant`): Searches only published public records and never leaks private submissions or confidential protection cases.
- **Government Heritage Protection & Action Desk** (`/action-desk`): Confidential case management and printable/PDF-ready dossiers.

## Quick Start (Local Development)

```powershell
cd C:\Users\Student\.gemini\antigravity\scratch\lyari-heritage
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5050` in your browser (or double-click `start_website.bat`).

## Run Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Production Deployment (Render + Supabase / Persistent Storage)
1. Push this folder to a GitHub repository.
2. On [Render](https://render.com), choose **New → Blueprint** (uses `render.yaml`) or **New → Web Service**:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT`
3. Configure environment variables from `.env.example` (set `LYARI_SECRET_KEY`, `LYARI_HIDE_DEMO_CREDS=1`, and change default admin passwords immediately).
4. **Important Persistence Note:** Free ephemeral filesystems reset on redeploy. Attach a Render Persistent Disk (`LYARI_DB_PATH=/var/data/lyari_heritage.db`, `LYARI_UPLOAD_DIR=/var/data/uploads`) or apply `supabase/migrations/001_lyari_heritage_schema.sql` in Supabase PostgreSQL.
