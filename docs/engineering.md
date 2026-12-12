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

- **Core Runtime & RBAC:** `APP_ENV` (`development` | `staging` | `production`), `BACKEND_PORT` (`8000`), `JWT_SECRET` (`>=32` random chars outside dev), `DEMO_OFFICER_PASSCODE` (`>=16` random chars when officer demo auth is enabled), `OFFICER_TOKEN_EXPIRE_HOURS` (`8`), `ANONYMOUS_TOKEN_EXPIRE_HOURS` (`8`), `CITIZEN_IDENTITY_PEPPER` (`>=32` random chars distinct from `JWT_SECRET` for HMAC-SHA256 `phone_lookup_hash`), `TRUSTED_PROXY_IPS`, `ALLOWED_ORIGINS`
- **Citizen Phone OTP (`Twilio Verify`):** `CITIZEN_OTP_PROVIDER` (`twilio` required in deployed envs; `mock` + `DEV_CITIZEN_MOCK_OTP` dev-only), `CITIZEN_OTP_MAX_ATTEMPTS` (`5`), `CITIZEN_OTP_WINDOW_SECONDS` (`300`), `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID`. *(IP and phone-hash OTP rate limiters run in-process via `OfficerLoginRateLimiter` — keep single uvicorn worker `--workers 1` for single-node accuracy.)*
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

1. Apply [`database/schema.sql`](../database/schema.sql) in the **Supabase SQL Editor** (enables `vector` and `pgcrypto`, creates tables including RLS-enabled `citizen_accounts` and `citizen_vault`, HNSW vector indexes, and `match_*` similarity RPCs).
   For existing deployed databases upgrading to WP-01B, apply the additive migration:
   ```sql
   CREATE TABLE IF NOT EXISTS citizen_accounts (
       auth_user_id UUID PRIMARY KEY,
       phone_lookup_hash TEXT NOT NULL UNIQUE,
       created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
       updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
   );
   ALTER TABLE citizen_accounts ENABLE ROW LEVEL SECURITY;
   ```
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
| `tests/test_auth.py` | Verifies officer passcode login, rate limiting, fail-closed `APP_ENV` / `JWT_SECRET` / `CITIZEN_IDENTITY_PEPPER` config checks, and JWT validation |
| `tests/test_citizen_auth.py` | Verifies citizen E.164 normalization, Twilio Verify REST contract, OTP rate limiting, persistent `citizen_accounts` UUIDs, legacy continuity after OTP, anonymous isolation, and cross-citizen/officer ownership boundaries |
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

Standard zero-touch update command on EC2:
```bash
cd ~/Hackfusion && git pull origin main && sudo docker compose up -d --build
```
*(When building `admin-web` cleanly on a new domain, update `VITE_API_BASE_URL` in `docker-compose.yml` or pass build-arg pointing to the HTTPS API domain.)*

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
