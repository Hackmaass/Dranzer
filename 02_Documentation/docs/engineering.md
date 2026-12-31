# Engineering, Operations & Deployment Runbook

This guide covers environment configuration, database seeding, automated verification, local workflows, AWS EC2 + Caddy TLS hosting, and Expo EAS Android `.apk` compilation for **Takrarsathi**.

---

## 1. Prerequisites

| Tool | Minimum Version | Used For |
| :--- | :--- | :--- |
| **Python + `uv`** | Python `3.12+`, `uv` latest | FastAPI backend, LangGraph agents, pytest suite |
| **Node.js & npm** | Node `20+` (`22` in Docker) | Officer Command Centre (`01_Source_Code/Frontend/admin-web`) & Expo tooling (`01_Source_Code/Frontend/citizen-app`) |
| **Docker & Compose** | Docker `24+` | Production parity multi-container deployment |
| **Expo EAS CLI** | `>= 12.0.0` (`eas-cli`) | Cloud Android `.apk` builds (`01_Source_Code/Frontend/citizen-app/eas.json`) |

---

## 2. Environment Configuration & Secret Hygiene

Copy `.env.example` to `.env` at the repository root:

```bash
cp .env.example .env
```

Key configuration blocks (`01_Source_Code/Backend/app/config.py`):

- **Core Runtime & RBAC:** `APP_ENV` (`development` | `staging` | `production`), `BACKEND_PORT` (`8000`), `JWT_SECRET` (`>=32` random chars outside dev), `DEMO_OFFICER_PASSCODE` (`>=16` random chars when officer demo auth is enabled), `OFFICER_TOKEN_EXPIRE_HOURS` (`8`), `ANONYMOUS_TOKEN_EXPIRE_HOURS` (`8`), `CITIZEN_IDENTITY_PEPPER` (`>=32` random chars distinct from `JWT_SECRET` for HMAC-SHA256 `phone_lookup_hash`), `TRUSTED_PROXY_IPS`, `ALLOWED_ORIGINS`
- **Citizen Phone OTP (`Twilio Verify`):** `CITIZEN_OTP_PROVIDER` (`twilio` required in deployed envs; `mock` + `DEV_CITIZEN_MOCK_OTP` dev-only), `CITIZEN_OTP_MAX_ATTEMPTS` (`5`), `CITIZEN_OTP_WINDOW_SECONDS` (`300`), `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID`. *(IP and phone-hash OTP rate limiters run in-process via `OfficerLoginRateLimiter` — keep single uvicorn worker `--workers 1` for single-node accuracy.)*
- **Database & Storage (`Supabase PostgreSQL + pgvector`):** `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, `REQUIRE_REMOTE_STORAGE` (when `true`, refuses ephemeral local `/uploads` fallback if Supabase Storage keys are absent)
  *(Leave `DATABASE_URL` blank for instant local/test execution against the CSV-seeded in-memory `RLock` repository.)*
- **Modal GPU Circuit Breaker (Optional Tier-2 ML):** `MODAL_ML_ENDPOINT`, `MODAL_API_TOKEN`, `MODAL_TIMEOUT_SECONDS` (`4.0`), `MODAL_CB_FAILURE_THRESHOLD` (`3`), `MODAL_CB_RECOVERY_SECONDS` (`60`)
- **AI & Multimodal Speech:** `GEMINI_API_KEY` (`gemini-3.5-flash-lite` + `gemini-embedding-2` at `768` dimensions), `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`
- **Observability:** `LANGFUSE_PUBLIC_KEY` (begins with `pk-lf-`), `LANGFUSE_SECRET_KEY` (begins with `sk-lf-`). `LANGFUSE_BASE_URL` is only needed for another region than https://cloud.langfuse.com
- **Outreach Channels:** `NOTIFICATION_MODE` (`mock` default or `live`), `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`
- **Policy Thresholds:** `AUTO_RESOLVE_CONFIDENCE_THRESHOLD=0.85`, `DUPLICATE_SIMILARITY_THRESHOLD=0.82`, `DUPLICATE_TIME_WINDOW_DAYS=14`

**Secret Hygiene Invariant:** Verify `.env` is ignored before any commit:
```bash
git check-ignore -v .env
```

---

## 3. Supabase Schema, Idempotent Migrations & Historical Seeding

1. Baseline schema lives in [`01_Source_Code/Database/schema.sql`](../../01_Source_Code/Database/schema.sql) and incremental numbered SQL migrations live in [`01_Source_Code/Database/migrations/`](../../01_Source_Code/Database/migrations/) (`001_initial_schema.sql`, etc.).
2. `01_Source_Code/Backend/scripts/run_migrations.py` tracks applied migrations in `schema_migrations` under a PostgreSQL advisory lock (`--check` validates sequential numbering offline in CI; live deploy executes pending SQL transactions before container cutover).
3. Seed the 20 departments, 30 statutory categories, and 800 baseline Nanded grievances with `gemini-embedding-2` 768-dim vectors:

```bash
cd 01_Source_Code/Backend
uv run python scripts/run_migrations.py --check
uv run python scripts/preflight_check.py
uv run python scripts/seed_supabase.py
```

---

## 4. Verification & Testing Pyramid

### Automated Backend Test Suite (`01_Source_Code/Backend/tests/`)

```bash
cd 01_Source_Code/Backend
uv run pytest -v
```

| Test Module | Coverage Scope |
| :--- | :--- |
| `01_Source_Code/Other_Files/tests/test_policy_gate.py` | Verifies deterministic override across all sensitive categories (`C010`, `C017`, `C018`, `C026`, `C030`), confidence `< 0.85` holds, routine auto-workflow gating, and live DB policy updates |
| `01_Source_Code/Other_Files/tests/test_privacy.py` | Verifies regex PII scrubbing, Langfuse payload redaction, Pillow EXIF GPS stripping, taluka centroid GPS clamping, and `WITHHELD_SAFETY_LOCK` on sensitive alerts |
| `01_Source_Code/Other_Files/tests/test_duplicates.py` | Verifies vector similarity grouping (`duplicate_groups`) while preserving separate individual `grievance_id` records |
| `01_Source_Code/Other_Files/tests/test_auth.py` | Verifies officer passcode login, rate limiting, fail-closed `APP_ENV` / `JWT_SECRET` / `CITIZEN_IDENTITY_PEPPER` config checks, and JWT validation |
| `01_Source_Code/Other_Files/tests/test_citizen_auth.py` | Verifies citizen E.164 normalization, Twilio Verify REST contract, OTP rate limiting, persistent `citizen_accounts` UUIDs, legacy continuity after OTP, anonymous isolation, and cross-citizen/officer ownership boundaries |
| `01_Source_Code/Other_Files/tests/test_lifecycle.py` | Verifies mandatory confirmation gate, citizen dispute/reopen flow (`auto_resolution_allowed = False`), RBAC role boundaries, ElevenLabs/fallback TTS audio, full dossier, custom outreach, and Command Assistant |
| `01_Source_Code/Other_Files/tests/test_auth.py` | Verifies fail-closed JWT/passcode startup validation, officer login rate limiting, token tampering rejection, and RBAC boundary isolation |
| `01_Source_Code/Other_Files/tests/test_devops_guardrails.py` | Verifies SQL migration ordering/skip logic, `REQUIRE_REMOTE_STORAGE` ephemeral disk protection, and `ModalCircuitBreaker` state transitions & fallback |
| `01_Source_Code/Other_Files/tests/test_evals_suite.py` | Runs quantitative safety/eval gates (`01_Source_Code/Backend/evals/eval_suite.py`), audio `;codecs=` MIME normalization, anti-`C001` fallback checks, and `mr`/`hi` TTS localization |

### Quantitative AI / ML Eval Benchmark (`01_Source_Code/Backend/evals/eval_suite.py`)
```bash
cd 01_Source_Code/Backend
uv run --no-sync python evals/eval_suite.py --strict
```
Validates `32` multilingual/adversarial cases (`golden_cases.json`), `120` stratified historical samples, `496` resolved SLA rows (`ROC-AUC`, `PR-AUC`, `Brier Score`), duplicate cosine precision/recall (`0.72–0.86`), and `0%` sensitive/PII leaks (`baseline_report.json`).

### Live Integration Verification Scripts

```bash
# Verify the 4 mandatory demo scenarios end-to-end via API/pipeline
cd 01_Source_Code/Backend
uv run python scripts/verify_demo_scenarios.py

# Verify live stack health, auth, intake, outreach & analytics against production/local URL
uv run python scripts/verify_live_stack.py
```

### Frontend & Mobile Build Checks

```bash
# Officer Command Centre TypeScript + Vite production bundle
cd 01_Source_Code/Frontend/admin-web
npm run build

# Citizen Android App strict TypeScript check
cd ../citizen-app
npx tsc --noEmit
```

---

## 5. Production Deployment Runbooks

### A. AWS EC2 + Docker Compose + Caddy HTTPS (`nivaran.3.105.246.159.sslip.io`)

`docker-compose.yml` builds two containers:
- `nivaran-backend` (`01_Source_Code/Backend/Dockerfile`): `uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port 8000` with healthcheck on `/api/health`
- `takrarsathi-admin-web` (`01_Source_Code/Frontend/admin-web/Dockerfile`): multi-stage Node 22 build served via Nginx (`try_files $uri $uri/ /index.html` on `:80`, mapped to host `:5173`)

Caddy terminates TLS automatically for `nivaran.3.105.246.159.sslip.io`, routing `/api/*` and `/uploads/*` to `localhost:8000` and all dashboard routes to `localhost:5173`.

Standard zero-touch update command on EC2 (`~/Hackfusion-4.0`):
```bash
cd ~/Hackfusion-4.0 && git pull --ff-only origin main && VITE_API_BASE_URL="https://nivaran.3.105.246.159.sslip.io" docker compose up -d --build
```
*(When building `01_Source_Code/Frontend/admin-web` cleanly on a new domain, pass `VITE_API_BASE_URL` or update the Caddyfile and `.env` pointing to the HTTPS API domain.)*

### B. Android `.apk` Build via Expo EAS (`01_Source_Code/Frontend/citizen-app/eas.json`)

`01_Source_Code/Frontend/citizen-app/eas.json` configures internal Android APK distribution (`expo-audio`, `expo-image-picker`, `expo-location` permissions declared cleanly in `01_Source_Code/Frontend/citizen-app/app.json`) pointing `EXPO_PUBLIC_API_URL` directly to the live production backend:

```bash
cd 01_Source_Code/Frontend/citizen-app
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
- **Production Officer Frontend (`https://nivaran-command-centre.vercel.app`):** Hosted on Vercel (`01_Source_Code/Frontend/admin-web/` root directory, `VITE_API_BASE_URL=https://nivaran.3.105.246.159.sslip.io`) with automatic GitHub PR previews and production deploys on merge to `main`.
- **Production API & Fallback Web (`https://nivaran.3.105.246.159.sslip.io`):** Running 24/7 on AWS EC2 (`ubuntu@3.105.246.159`, locked via Elastic IP on `i-0a261fca98b8184e9`, repo directory `/home/ubuntu/Hackfusion-4.0`) with `APP_ENV=production`, `ALLOWED_ORIGINS` allowing Vercel, Supabase PostgreSQL + `pgvector` (`30` categories, `800` embedded historical rows), Gemini, ElevenLabs, and Langfuse enabled.
- **Merged Features Live on Production:**
  - **PR #1 (`NickXBT/officer-dashboard-redesign`):** Complete UI/UX redesign across both `01_Source_Code/Frontend/admin-web` and `01_Source_Code/Frontend/citizen-app`.
  - **PR #2 (`fix/wp-01a-officer-auth`):** Server-enforced Officer Passcode login (`POST /api/auth/officer-login`), fail-closed `validate_security_config()`, rate limiting (`TRUSTED_PROXY_IPS=172.18.0.1`), and officer session isolation (`51` pytest checks).
- **Production Guardrails in `docker-compose.yml` & `ci-cd.yml`:**
  - Containers enforce `restart: unless-stopped`, memory/CPU bounds (`1200m` / `1.5` CPU on `backend`, `192m` / `0.5` CPU on `admin-web`), and bounded `json-file` log rotation (`20m` x `3`), with `.dockerignore` shrinking build context.
  - `ci-cd.yml` runs MIT Gitleaks secret scanning (`.gitleaks.toml`), `60` pytests/evals, migration/startup preflight, selective container rebuilds (skipping unused rebuilds), automated `docker image/builder prune`, and supports seamless custom-DNS cutover via repository variable `API_BASE_URL` (defaulting to `https://nivaran.3.105.246.159.sslip.io`).
- **Automated Web CI/CD Active:** [`.github/workflows/ci-cd.yml`](../../01_Source_Code/Other_Files/.github/workflows/ci-cd.yml) is wired with GitHub repository secrets (`EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`) and a read-only GitHub Deploy Key (`ec2-takrarsathi-readonly`) on EC2 so the private repo pulls over SSH cleanly.
- **Automated Android CI/CD Active:** [`.github/workflows/android-eas.yml`](../../01_Source_Code/Other_Files/.github/workflows/android-eas.yml) runs `npx tsc --noEmit` on `01_Source_Code/Frontend/citizen-app/**` changes and automatically queues EAS preview `.apk` builds using `EXPO_TOKEN`.

### B. How Teammates Deploy Directly (No PR Gate, No EC2 Keys Needed)
All collaborators on `Atharvchaskar008/Takrarsathi` (`Atharvchaskar008`, `NickXBT`, `prathamesh-lang`, `Hackmaass`) can push directly to `main` — no GitHub Organization, SSH key, or server `.env` file needed locally.

1. **Sync latest `main` before coding and right before pushing:**
   ```bash
   git pull --rebase origin main
   ```
2. **Verify locally before pushing (same checks enforced by CI & Vercel):**
   - Backend: `cd 01_Source_Code/Backend && uv run --frozen pytest -q`
   - Officer Web: `cd 01_Source_Code/Frontend/admin-web && npm run build`
   - Citizen App: `cd 01_Source_Code/Frontend/citizen-app && npx tsc --noEmit`
3. **Push directly to `Atharvchaskar008/Takrarsathi:main`:**
   ```bash
   git push origin main
   ```
   - **Vercel** builds `01_Source_Code/Frontend/admin-web/` and deploys [`https://nivaran-command-centre.vercel.app`](https://nivaran-command-centre.vercel.app) (~20s; keeps prior site live if build fails).
   - **GitHub Actions (`CI & Deploy`)** runs all 3 verification checks first and deploys `backend` to EC2 (`~/Hackfusion-4.0`, `git pull --ff-only origin main` + `docker compose up -d --build`) only if all 3 pass.
   - *(Commits touching only `*.md`, `docs/**`, or `LICENSE` skip EC2 rebuilds via `paths-ignore`. Use **GitHub → Actions → CI & Deploy → Run workflow** for manual deploys. Never push to a personal fork's `main` expecting production deploy, and never edit tracked files directly on EC2.)*
4. **Deploying Android `.apk` Updates (`01_Source_Code/Frontend/citizen-app/`):**
   - **Automated:** Pushing changes inside `01_Source_Code/Frontend/citizen-app/**` to `main` (or manual **Actions → Android APK Build (Expo EAS) → Run workflow**) triggers `npx tsc --noEmit` and queues `eas build --platform android --profile preview --non-interactive --no-wait` via `EXPO_TOKEN`.
   - **Manual CLI (for teammates invited on `expo.dev`):** Run `cd 01_Source_Code/Frontend/citizen-app && eas login && eas build -p android --profile preview`, then update the `.apk` link in [`README.md`](../README.md).

### C. Required Secrets & Infrastructure Inventory (Values Never Committed)
- **GitHub Repository Secrets (`Settings -> Secrets and variables -> Actions`):**
  - `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`, `EXPO_TOKEN` (all configured)
- **GitHub Deploy Keys (`Settings -> Deploy keys`):**
  - `ec2-takrarsathi-readonly` (read-only SSH key allowing EC2 `~/Hackfusion-4.0` to `git fetch` from the private repository)
- **EC2 Server (`/home/ubuntu/Hackfusion-4.0/.env` & `/etc/caddy/Caddyfile`):**
  - `.env` holds `APP_ENV=production`, `JWT_SECRET` (`>=32` chars), `DEMO_OFFICER_PASSCODE` (`>=16` chars — ask repo owner when testing Officer login), `TRUSTED_PROXY_IPS=172.18.0.1`, `ALLOWED_ORIGINS`, Supabase, Gemini, ElevenLabs, Langfuse, and outreach keys.
  - Caddy reverse-proxies `/api/*` and `/uploads/*` -> `127.0.0.1:8000` and `/*` -> `127.0.0.1:5173`.

### D. Pending / Open Items Before Merging Next Feature PRs
1. **Open PR #3 (`feat/wp-01b-citizen-identity` — Verified Citizen OTP Auth):**
   - **Do not merge directly onto `APP_ENV=production` without pre-flighting EC2 & Supabase:** PR #3 adds a `citizen_accounts` table in [`01_Source_Code/Database/schema.sql`](../../01_Source_Code/Database/schema.sql) and enforces `CITIZEN_IDENTITY_PEPPER` (`>=32` random chars distinct from `JWT_SECRET`) plus `CITIZEN_OTP_PROVIDER=twilio` (mock OTP is blocked outside `APP_ENV=development`) with `TWILIO_VERIFY_SERVICE_SID` (and optional `TWILIO_API_KEY_SID` / `TWILIO_API_KEY_SECRET`).
   - Before merging PR #3: apply the `citizen_accounts` migration to Supabase Postgres, add `CITIZEN_IDENTITY_PEPPER` + Twilio Verify v2 env vars to EC2 `.env`, merge PR #3, and let CI/CD redeploy EC2 + rebuild the Android `.apk`.
