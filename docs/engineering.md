# Engineering, Operations & Deployment Runbook

This guide covers environment configuration, database seeding, automated verification, local workflows, AWS EC2 + Caddy TLS hosting, and Expo EAS Android `.apk` compilation for **Nivaran**.

---

## 1. Prerequisites

| Tool | Minimum Version | Used For |
| :--- | :--- | :--- |
| **Python + `uv`** | Python `3.12+`, `uv` latest | FastAPI backend, LangGraph agents, pytest suite |
| **Node.js & npm** | Node `20+` (`22` in Docker) | Officer Command Centre (`admin-web`) & Expo tooling (`citizen-app`) |
| **Docker & Compose** | Docker `24+` | Production parity multi-container deployment |
| **Expo EAS CLI** | `>= 12.0.0` (`eas-cli`) | Cloud Android `.apk` builds (`citizen-app/eas.json`) |

---

## 2. Environment Configuration & Secret Hygiene

Copy `.env.example` to `.env` at the repository root:

```bash
cp .env.example .env
```

Key configuration blocks (`backend/app/config.py`):

- **Core Runtime & RBAC:** `APP_ENV` (`development` | `staging` | `production`), `BACKEND_PORT` (`8000`), `JWT_SECRET` (`>=32` random chars outside dev), `DEMO_OFFICER_PASSCODE` (`>=16` random chars when officer demo auth is enabled), `OFFICER_TOKEN_EXPIRE_HOURS` (`8`), `TRUSTED_PROXY_IPS`, `ALLOWED_ORIGINS`
- **Database (`Supabase PostgreSQL + pgvector`):** `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`
  *(Leave `DATABASE_URL` blank for instant local/test execution against the CSV-seeded in-memory `RLock` repository.)*
- **AI & Multimodal Speech:** `GEMINI_API_KEY` (`gemini-2.5-flash` + `gemini-embedding-2` at `768` dimensions), `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`
- **Observability:** `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`
- **Outreach Channels:** `NOTIFICATION_MODE` (`mock` default or `live`), `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`
- **Policy Thresholds:** `AUTO_RESOLVE_CONFIDENCE_THRESHOLD=0.85`, `DUPLICATE_SIMILARITY_THRESHOLD=0.82`, `DUPLICATE_TIME_WINDOW_DAYS=14`

**Secret Hygiene Invariant:** Verify `.env` is ignored before any commit:
```bash
git check-ignore -v .env
```

---

## 3. Supabase Schema & Historical Dataset Seeding

1. Apply [`database/schema.sql`](../database/schema.sql) in the **Supabase SQL Editor** (enables `vector` and `pgcrypto`, creates tables, HNSW vector indexes, RLS on `citizen_vault`, and `match_*` similarity RPCs).
2. Seed the 20 departments, 30 statutory categories, and 800 baseline Nanded grievances with `gemini-embedding-2` 768-dim vectors:

```bash
cd backend
uv run python scripts/seed_supabase.py
```

---

## 4. Verification & Testing Pyramid

### Automated Backend Test Suite (`backend/tests/`)

```bash
cd backend
uv run pytest -v
```

| Test Module | Coverage Scope |
| :--- | :--- |
| `tests/test_policy_gate.py` | Verifies deterministic override across all sensitive categories (`C010`, `C017`, `C018`, `C026`, `C030`), confidence `< 0.85` holds, routine auto-workflow gating, and live DB policy updates |
| `tests/test_privacy.py` | Verifies regex PII scrubbing, Langfuse payload redaction, Pillow EXIF GPS stripping, taluka centroid GPS clamping, and `WITHHELD_SAFETY_LOCK` on sensitive alerts |
| `tests/test_duplicates.py` | Verifies vector similarity grouping (`duplicate_groups`) while preserving separate individual `grievance_id` records |
| `tests/test_lifecycle.py` | Verifies mandatory confirmation gate, citizen dispute/reopen flow (`auto_resolution_allowed = False`), RBAC role boundaries, ElevenLabs/fallback TTS audio, full dossier, custom outreach, and Command Assistant |

### Live Integration Verification Scripts

```bash
# Verify the 4 mandatory demo scenarios end-to-end via API/pipeline
cd backend
uv run python scripts/verify_demo_scenarios.py

# Verify live stack health, auth, intake, outreach & analytics against production/local URL
uv run python scripts/verify_live_stack.py
```

### Frontend & Mobile Build Checks

```bash
# Officer Command Centre TypeScript + Vite production bundle
cd admin-web
npm run build

# Citizen Android App strict TypeScript check
cd ../citizen-app
npx tsc --noEmit
```

---

## 5. Production Deployment Runbooks

### A. AWS EC2 + Docker Compose + Caddy HTTPS (`nivaran.3.27.224.177.sslip.io`)

`docker-compose.yml` builds two containers:
- `nivaran-backend` (`backend/Dockerfile`): `uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port 8000` with healthcheck on `/api/health`
- `nivaran-admin-web` (`admin-web/Dockerfile`): multi-stage Node 22 build served via Nginx (`try_files $uri $uri/ /index.html` on `:80`, mapped to host `:5173`)

Caddy terminates TLS automatically for `nivaran.3.27.224.177.sslip.io`, routing `/api/*` and `/uploads/*` to `localhost:8000` and all dashboard routes to `localhost:5173`.

Standard zero-touch update command on EC2 (`~/Hackfusion-4.0`):
```bash
cd ~/Hackfusion-4.0 && git pull --ff-only origin main && VITE_API_BASE_URL="https://nivaran.3.27.224.177.sslip.io" docker compose up -d --build
```
*(When building `admin-web` cleanly on a new domain, pass `VITE_API_BASE_URL` or update the Caddyfile and `.env` pointing to the HTTPS API domain.)*

### B. Android `.apk` Build via Expo EAS (`citizen-app/eas.json`)

`citizen-app/eas.json` configures internal Android APK distribution (`expo-audio`, `expo-image-picker`, `expo-location` permissions declared cleanly in `citizen-app/app.json`) pointing `EXPO_PUBLIC_API_URL` directly to the live production backend:

```bash
cd citizen-app
npx eas login
npx eas build -p android --profile preview
```

Track cloud builds and download artifacts anytime:
```bash
npx eas build:list --platform android --limit 5
```

---

## 6. Automated CI/CD, Team Deployment Cycle & Current Status

### A. What Is Completed & Live Right Now
- **Production Web & API (`https://nivaran.3.27.224.177.sslip.io`):** Running on AWS EC2 (`ubuntu@3.27.224.177`, repo directory `/home/ubuntu/Hackfusion-4.0`) with `APP_ENV=production`, Supabase PostgreSQL + `pgvector` (`30` categories, `800` embedded historical rows), Gemini, ElevenLabs, and Langfuse enabled.
- **Merged Features Live on Production:**
  - **PR #1 (`NickXBT/officer-dashboard-redesign`):** Complete UI/UX redesign across both `admin-web` and `citizen-app`.
  - **PR #2 (`fix/wp-01a-officer-auth`):** Server-enforced Officer Passcode login (`POST /api/auth/officer-login`), fail-closed `validate_security_config()`, rate limiting (`TRUSTED_PROXY_IPS=172.18.0.1`), and officer session isolation (`51` pytest checks).
- **Latest Citizen Android `.apk`:** EAS Build `37316410-9ee2-48e7-adac-7897730cc423` (built from `main` after PR #1 redesign) is published on Expo EAS and linked in [`README.md`](../README.md).
- **Automated Web CI/CD Active:** [`.github/workflows/ci-cd.yml`](../.github/workflows/ci-cd.yml) is wired with GitHub repository secrets (`EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`) and a read-only GitHub Deploy Key (`ec2-nivaran-readonly`) on EC2 so the private repo pulls over SSH cleanly.
- **Automated Android CI/CD Ready:** [`.github/workflows/android-eas.yml`](../.github/workflows/android-eas.yml) runs `npx tsc --noEmit` on `citizen-app/**` changes and queues EAS preview `.apk` builds once `EXPO_TOKEN` is set in GitHub Secrets.

### B. How Teammates Deploy Directly (Without EC2 SSH Keys or `.env` Files)
Teammates do **not** need the EC2 `.pem`/SSH key or server `.env` file on their laptops.

1. **Sync with latest `main` before starting work:**
   ```bash
   git fetch origin
   git checkout -b feat/my-task origin/main
   ```
2. **Verify locally before pushing (optional, same checks run in CI):**
   - Backend: `cd backend && uv run --frozen pytest -q`
   - Officer Web: `cd admin-web && npm run build`
   - Citizen App: `cd citizen-app && npx tsc --noEmit`
3. **Push branch & open a Pull Request into `Atharvchaskar008/Nivaran:main`:**
   - GitHub Actions runs all three checks (`Backend tests`, `Officer dashboard build`, `Citizen app typecheck`) without touching production.
   - *(Note: Pushing directly to a personal fork's `main` will NOT deploy to EC2 because `EC2_*` secrets and EC2's `origin` live on `Atharvchaskar008/Nivaran`.)*
4. **Merge PR into `main` → Automatic Production Deploy:**
   - Merging runs all 3 checks again and executes **Deploy to EC2**: `git pull --ff-only origin main` + `docker compose up -d --build` + `/api/health` and `/` verification.
   - Commits that only edit `*.md`, `docs/**`, or `LICENSE` skip EC2 rebuilds via `paths-ignore`. Use **GitHub → Actions → CI & Deploy → Run workflow** if you need a manual redeploy.
   - Keep `~/Hackfusion-4.0` clean on EC2 — never edit tracked files directly on the server, because `git pull --ff-only` intentionally fails loudly rather than overwriting server edits.
5. **Deploying Android `.apk` Updates (`citizen-app/`):**
   - **Automated (once `EXPO_TOKEN` secret is added):** Any merge to `main` touching `citizen-app/**` (or manual **Actions → Android APK Build (Expo EAS) → Run workflow**) queues `eas build --platform android --profile preview --non-interactive --no-wait`.
   - **Manual CLI (for teammates invited on `expo.dev`):** Run `cd citizen-app && eas login && eas build -p android --profile preview`, then update the `.apk` link in [`README.md`](../README.md).

### C. Required Secrets & Infrastructure Inventory (Values Never Committed)
- **GitHub Repository Secrets (`Settings -> Secrets and variables -> Actions`):**
  - `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY` (already configured)
  - `EXPO_TOKEN` (optional — add from `expo.dev -> Account -> Access Tokens` to enable zero-touch Android APK builds in CI)
- **GitHub Deploy Keys (`Settings -> Deploy keys`):**
  - `ec2-nivaran-readonly` (read-only SSH key allowing EC2 `~/Hackfusion-4.0` to `git fetch` from the private repository)
- **EC2 Server (`/home/ubuntu/Hackfusion-4.0/.env` & `/etc/caddy/Caddyfile`):**
  - `.env` holds `APP_ENV=production`, `JWT_SECRET` (`>=32` chars), `DEMO_OFFICER_PASSCODE` (`>=16` chars — ask repo owner when testing Officer login), `TRUSTED_PROXY_IPS=172.18.0.1`, `ALLOWED_ORIGINS`, Supabase, Gemini, ElevenLabs, Langfuse, and outreach keys.
  - Caddy reverse-proxies `/api/*` and `/uploads/*` -> `127.0.0.1:8000` and `/*` -> `127.0.0.1:5173`.

### D. Pending / Open Items Before Merging Next Feature PRs
1. **Open PR #3 (`feat/wp-01b-citizen-identity` — Verified Citizen OTP Auth):**
   - **Do not merge directly onto `APP_ENV=production` without pre-flighting EC2 & Supabase:** PR #3 adds a `citizen_accounts` table in [`database/schema.sql`](../database/schema.sql) and enforces `CITIZEN_IDENTITY_PEPPER` (`>=32` random chars distinct from `JWT_SECRET`) plus `CITIZEN_OTP_PROVIDER=twilio` (mock OTP is blocked outside `APP_ENV=development`) with `TWILIO_VERIFY_SERVICE_SID` (and optional `TWILIO_API_KEY_SID` / `TWILIO_API_KEY_SECRET`).
   - Before merging PR #3: apply the `citizen_accounts` migration to Supabase Postgres, add `CITIZEN_IDENTITY_PEPPER` + Twilio Verify v2 env vars to EC2 `.env`, merge PR #3, and rebuild the Android `.apk` (`citizen-app` auth UI changes in PR #3).
2. **AWS Elastic IP for EC2 (`i-0a261fca98b8184e9`):**
   - `3.27.224.177` is currently an auto-assigned Public IP. Allocate & associate an Elastic IP in AWS Console (`ap-southeast-2`) so stopping/starting the instance cannot change the IP or break `sslip.io` TLS.
3. **Expo CI Secret (`EXPO_TOKEN`):**
   - Add `EXPO_TOKEN` to GitHub Secrets (or invite teammates on `expo.dev`) so Nikhil and Omkar can trigger Android `.apk` builds directly.
