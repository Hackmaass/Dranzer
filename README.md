<p>
  <img src="citizen-app/assets/nivaran-logo.png" alt="Nivaran Citizen Logo" width="76" />
</p>

# Nivaran — Agentic AI Civic Grievance Redressal Platform

**Nivaran** is a production-deployed, multi-surface civic grievance intelligence and command system built for **Nanded District** (HackFusion 4.0). It connects citizens directly to municipal/district authorities across **Android (`Expo React Native`)**, an **Officer Command Centre (`React + TypeScript + Vite`)**, and a **5-Node LangGraph + FastAPI + Supabase (`pgvector`) AI Orchestration Backend**.

> **Live Officer Command Centre (Vercel):** [`https://nivaran-command-centre.vercel.app`](https://nivaran-command-centre.vercel.app)  
> **Backend API & OpenAPI Docs (AWS EC2):** [`https://nivaran.3.105.246.159.sslip.io/docs`](https://nivaran.3.105.246.159.sslip.io/docs) *(EC2 dashboard mirror also live at [`https://nivaran.3.105.246.159.sslip.io`](https://nivaran.3.105.246.159.sslip.io))*  
> **Android App Build (Expo EAS):** [`670fb4bd-8eaf-444e-aa75-7069b3d199f1`](https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds/670fb4bd-8eaf-444e-aa75-7069b3d199f1) · [Download Direct `.apk`](https://expo.dev/artifacts/eas/hG73kbL0P4z9jUfEiuY91J9e35veo7CyS18edVjWbYI.apk)

### Architecture & Tech Choices at a Glance
| Layer | Service / Stack | Why Chosen |
| :--- | :--- | :--- |
| **Officer Web (`admin-web/`)** | **React 19 + Vite + Tailwind + Leaflet** on **Vercel** | Global CDN, automatic deploys on push to `main`, offloads static builds from EC2. |
| **Backend & Agents (`backend/`)** | **FastAPI + LangGraph** on **AWS EC2 (`3.105.246.159`)** | Always-on 24/7 (`t3.small`, `0` cold starts, `~32–65s` rebuilds) for live SSE, `300s` SLA sweeper, Modal GPU circuit breaker & rate limiters — avoids Render Free sleep (`512 MB`, `3–8+ min` Docker build, `500` build-min cap) & Vercel Serverless timeouts. |
| **Database & Vector Search** | **Supabase PostgreSQL + `pgvector` (768d HNSW) + RLS** | Single ACID database combining relational policy joins, RLS `citizen_vault` isolation, and cosine vector similarity (`match_*` RPCs) without managing a separate vector DB. |
| **AI, Speech & Tracing** | **Gemini 2.5 Flash, `gemini-embedding-2`, ElevenLabs, Langfuse** | Unified 768d multimodal embeddings (`en`/`mr`/`hi`/audio/image), multilingual TTS, and public PII-free Langfuse traces. *(Heavy CV/video/ML offloads to **Modal** GPU.)* |
| **Citizen Mobile (`citizen-app/`)** | **Expo SDK 58 (React Native) + EAS** | Native voice/GPS/photo intake synced every `15s` with the live Command Centre, automated via GitHub Actions (`EXPO_TOKEN`). |

---

## Core Architectural Principles

1. **Deterministic Policy Gate Overrides AI Decisions:** LLMs extract, translate, summarize, and recommend — they **never** override statutory rules. `policy_gate_node` reads `grievance_category_master` (`sensitive`, `identity_hiding`, `auto_resolution_allowed`) and deterministically forces `human_review_required = True`, `ai_auto_closed = False`, PII masking (`ANON-xxxx`), and taluka-level coordinates on all sensitive or low-confidence (`< 0.85`) tickets.
2. **PII Isolation & Zero-Leakage Telemetry:** Citizen names, phone numbers, emails, and exact street coordinates reside exclusively in an RLS-protected `citizen_vault` table. Complaints are scrubbed via `scrub_pii()` before reaching Gemini embeddings, RAG search, Langfuse traces, or public logs; uploaded images have EXIF GPS tags stripped with `Pillow` when identity protection is enabled.
3. **Non-Destructive Duplicate Clustering:** Semantically similar grievances filed within the same taluka over a `14`-day window (`cosine >= 0.82`) are linked via `duplicate_groups` for officer batch triage while preserving every citizen's individual `grievance_id` and SLA timer.
4. **Data-Grounded SLA Risk Prediction:** Every ticket's SLA deadline (`due_at`), breach risk (`sla_risk_score`), and alert status (`AT_RISK` / `ESCALATED` / `BREACHED`) are computed using historical resolution delays across all `800` baseline Nanded grievances.
5. **Privacy-Locked Citizen Outreach & Voice Agent:** Multi-channel dispatch (WhatsApp Cloud API, Twilio SMS, Email, and Autonomous Twilio Calling Agent with ElevenLabs audio & DTMF `voice-gather`) automatically triggers a **`WITHHELD_SAFETY_LOCK`** whenever `identity_hiding = True` so domestic/women-safety/harassment alerts never appear on shared lock screens.
6. **Tamper-Evident Audit Ledger & Full Traceability:** Every AI and human officer transition appends a SHA-256 hash-chained row (`prev_hash -> entry_hash`) to `audit_logs` alongside a direct public Langfuse trace link (`langfuse_trace_url`).

---

## System Architecture

```mermaid
flowchart TB
    subgraph Surfaces["Client Surfaces (Unified Blue & White Command System)"]
        Mob["Citizen Android App (.apk / Expo SDK 58)\nMarathi · Hindi · English · Voice · GPS · Live Sync"]
        Web["Officer Command Centre (React 19 + Vite + Lenis)\nSVG Analytics · AI Assistant · Calling Agent · 16-Taluka GIS"]
    end

    subgraph Edge["Production Edge & Gateway"]
        Caddy["Caddy HTTPS Reverse Proxy (sslip.io TLS)"]
        Nginx["Admin Web Nginx Container (:5173)"]
    end

    subgraph API["FastAPI Orchestration Layer (:8000)"]
        Routers["REST Routers\n/api/grievances · /api/admin · /api/media · /api/categories"]
        Auth["RBAC JWT Auth & PII Scrubber\n(citizen / officer / admin)"]
        Analytics["Command Analytics Engine & Assistant\n(Grounded in Live + 800-Row CSV Baseline)"]
    end

    subgraph Agents["5-Node LangGraph Grievance Pipeline"]
        N1["1. intake_and_vision_node\nGemini 2.5 Flash (Audio · Vision · mr/hi/en -> en)"]
        N2["2. rag_and_duplicate_node\ngemini-embedding-2 (768d) + HNSW Similarity"]
        N3["3. policy_gate_node\n100% Deterministic Statutory Rules"]
        N4["4. sla_watchdog_node\nHistorical Delay & Breach Risk Scoring"]
        N5["5. action_and_explain_node\nWork Orders · Safe Outreach · Hash Audit · Plain-English Brief"]
        N1 --> N2 --> N3 --> N4 --> N5
    end

    subgraph Data["Persistence & External Services"]
        PG["Supabase PostgreSQL + pgvector\ncitizen_vault (RLS) · grievances · historical_grievances\nduplicate_groups · work_orders · audit_logs · notifications_outbox"]
        TTS["ElevenLabs TTS\nMultilingual Audio"]
        Outreach["Twilio Calling / SMS\n& WhatsApp Cloud API"]
        LF["Langfuse Observability\nAsync Non-Blocking Trace Flush"]
    end

    Mob -->|HTTPS REST| Caddy
    Web -->|HTTPS REST| Caddy
    Caddy -->|/api/*, /uploads/*| Routers
    Caddy -->|/*| Nginx
    Routers --> Auth --> Agents
    Routers --> Analytics
    Agents <--> PG
    Analytics <--> PG
    Routers --> TTS
    N5 --> Outreach
    Agents -.->|Async Daemon Thread| LF
```

---

## Repository Structure

```text
Hackfusion/
├── admin-web/                     # Officer & Collector Command Centre (React 19, Vite, Tailwind v4, Lenis, Leaflet)
│   ├── src/components/
│   │   ├── AnalyticsInfographics.tsx  # Interactive SVG dept bars, 16-taluka concentration bars & resolution donut
│   │   └── Layout.tsx                 # Dual-Lenis smooth-scroll workspace, custom sky-blue scrollbars & nav hierarchy
│   ├── src/pages/                     # Overview, Active Cases, Duplicate Clusters, SLA Watchdog, Command Assistant,
│   │                                  # WhatsApp & Calling Agent, Teams, 16-Taluka GIS Map, History, Audit, Guide, Case Detail
│   ├── src/lib/                       # Typed API client, auth context, plain-English translators & CSV exporter
│   └── Dockerfile                     # Multi-stage Node 22 build + Nginx static container
│
├── citizen-app/                   # Citizen Mobile App (Expo SDK 58 / React Native Android APK & Web)
│   ├── assets/                    # Custom Nivaran Citizen blue shield logo & adaptive Android icons
│   ├── src/screens/               # Multilingual Intake (Chat + Voice + Photo/GPS), Live-Synced Tickets, Case Detail & Dispute
│   ├── src/components/            # LanguageSelector, VoiceRecorder (expo-audio), EvidencePicker, TtsPlayButton
│   ├── src/api/client.ts          # Production-linked API client defaulting to Live Command Centre HTTPS endpoint
│   ├── src/theme.ts               # Shared Blue & White Command Centre design tokens (#f2f6fc / #2563eb / #ffffff)
│   └── eas.json                   # Expo Application Services internal Android APK build config
│
├── backend/                       # FastAPI + LangGraph AI Orchestration Service (Python 3.12 + uv)
│   ├── app/agents/                    # LangGraph StateGraph & 5 modular nodes (intake, rag_duplicate, policy_gate, sla_watchdog, action_explain)
│   ├── app/routers/                   # Modular REST endpoints (admin, grievances, media, reference)
│   ├── app/services/                  # DB repository (PG + CSV fallback), Gemini, Embeddings, ElevenLabs TTS,
│   │                                  # WhatsApp/Twilio Outreach & Voice Gather, Command Assistant, Audit Hasher, Langfuse
│   ├── scripts/                       # seed_supabase.py, verify_demo_scenarios.py, verify_live_stack.py
│   ├── tests/                         # 51 pytest verification tests (auth/RBAC, policy gate, privacy/EXIF, duplicates, lifecycle)
│   └── Dockerfile                     # Python 3.12 + uv frozen production container
│
├── .github/workflows/                 # ci-cd.yml (checks + EC2 deploy) & android-eas.yml (Expo EAS)
├── database/schema.sql                # PostgreSQL 16 + pgvector schema, HNSW vector indexes, RLS & RPC similarity functions
├── data/                              # Official Nanded civic datasets (30 categories, 20 depts, 800 historical records)
├── docker-compose.yml                 # Orchestrated local/EC2 stack (backend :8000 + admin-web :5173)
└── docs/
    ├── problem.md                     # Compact HackFusion 4.0 PS, dataset rules, rubric & compliance audit
    ├── architecture.md                # System topology, core data structures, pgvector schema & stack rationale
    ├── my_solution.md                 # Existing system status + Hybrid ML, Video/STT, Self-Evolving & n8n roadmap
    ├── engineering.md                 # Developer workflows, testing, seed scripts & CI/CD runbooks
    ├── datasets.md                    # Exploratory audit of official CSV baselines & auto-close governance findings
    ├── IMPLEMENTATION_PLAN.md         # Phased delivery roadmap & completed capability tracker
    └── HACKFUSION_REQUIREMENTS.md     # Full problem statement & evaluation rubric specification
```

---

## Key Platform Capabilities

### 1. Citizen Mobile App (Android `.apk` & Web)
- **Installable Android Build:** [`https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds/670fb4bd-8eaf-444e-aa75-7069b3d199f1`](https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds/670fb4bd-8eaf-444e-aa75-7069b3d199f1) ([Direct APK](https://expo.dev/artifacts/eas/hG73kbL0P4z9jUfEiuY91J9e35veo7CyS18edVjWbYI.apk))
- **Multilingual AI Intake:** Natural-language input in **English, मराठी, or हिन्दी**, paired with on-device voice note recording (`expo-audio` → Gemini 2.5 Flash transcription/translation).
- **Mandatory Draft Confirmation Gate:** Citizens inspect AI-extracted category, normalized English text, location (`taluka` + `locality`), urgency, image advisory, and missing details before clicking **Confirm & Submit**.
- **Privacy & Anonymous Reporting:** Toggling *Hide my identity* strips image EXIF GPS tags and coarsens spatial coordinates to the taluka centroid.
- **Live Command Centre Sync & Dispute Loop:** Polls live status every `15s`, plays **ElevenLabs TTS** audio summaries of ticket status/resolution, displays public Langfuse trace proofs, and allows citizens to **Confirm Resolved** or **Dispute & Reopen** (`auto_resolution_allowed = False` after dispute).

### 2. Officer Command Centre (`admin-web`)
- **Visual Executive Overview:** Plain-English backlog metrics, interactive **SVG Infographics** (Department Workload & High-Focus bars, 16-Taluka concentration hover bars with jitter-free fixed legend, Outcome Donut splitting AI Auto-Closed vs. Officer Settled vs. Open), and transparent **Auto-Closed by Agent Brief**.
- **Command Assistant:** ChatGPT-style grounded assistant (`POST /api/admin/assistant`) answering natural-language operational questions across live queue, historical trends, SLA risks, and clickable ticket IDs (`GRV-xxxx`).
- **WhatsApp, Twilio SMS & Autonomous Calling Agent Hub:** Multi-channel citizen outreach simulator/live dispatcher, live **ElevenLabs Voice Call Preview**, interactive Twilio `<Gather>` DTMF response webhook (`POST /api/grievances/{id}/voice-gather`), and mandatory **`WITHHELD_SAFETY_LOCK`** enforcement on sensitive categories.
- **Full Case Dossier (`GRV-xxxx`):** Complete inspection of AI plain-English rationale, sentiment/confidence meter, retrieved top-5 `pgvector` precedents, policy gate block/allow explanation, before/after verification photos, team reassignment, work-order dispatch, and hash-chained audit timeline.
- **Smooth Ergonomics:** Dual independent **Lenis** smooth-scroll instances for navigation sidebar and workspace canvas with custom translucent sky-blue scrollbars.

---

## REST API Surface

| Domain | Method & Endpoint | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| **System & Auth** | `GET /api/health` | Public | Health check, DB mode & active integration flags |
| | `POST /api/auth/citizen/otp/start` | Public | Start SMS OTP verification via Twilio Verify (`E.164`, rate-limited) |
| | `POST /api/auth/citizen/otp/verify` | OTP | Verify SMS OTP, resolve/create `citizen_accounts` UUID, issue registered citizen JWT |
| | `POST /api/auth/citizen/anonymous` | Public | Mint ephemeral server `uuid4` anonymous citizen session (`is_anonymous=true`) |
| | `POST /api/auth/demo-token` | Public | Backward-compatible alias that ignores client IDs/phones and mints anonymous citizen session (`403` on non-citizen roles) |
| | `POST /api/auth/officer-login` | Passcode | Verify `DEMO_OFFICER_PASSCODE` and issue server-controlled officer JWT |
| **Reference** | `GET /api/categories` | Public | All 30 statutory categories & policy flags |
| | `GET /api/departments` | Officer | All 20 Nanded departments & mock webhooks |
| | `GET /api/grievances/history` | Officer | Query 800 baseline historical grievances |
| **Media & Speech** | `POST /api/media/upload` | Authenticated | Upload photo, extract/strip EXIF GPS if private |
| | `POST /api/tts` | Authenticated | Generate ElevenLabs multilingual MP3 audio |
| **Citizen Intake & Loop** | `POST /api/grievances/intake-draft` | Authenticated | Multimodal Gemini intake draft (text + voice + image) |
| | `POST /api/grievances` | Authenticated | Execute 5-node LangGraph pipeline & persist ticket |
| | `GET /api/grievances/my` | Authenticated | Fetch citizen's own tickets |
| | `GET /api/grievances/{id}` | Authenticated | Fetch single ticket respecting PII access control |
| | `POST /api/grievances/{id}/dispute` | Authenticated | Citizen confirms resolution or disputes & reopens |
| **Officer Triage & Outreach** | `PATCH /api/grievances/{id}/assign` | Officer | Reassign officer/department + append hash audit |
| | `PATCH /api/grievances/{id}/status` | Officer | Update ticket status, resolution text & after-photo |
| | `POST /api/grievances/{id}/notify` | Officer | Dispatch WhatsApp / SMS / Voice / Email outreach |
| | `POST /api/grievances/{id}/voice-gather` | Webhook | Twilio DTMF callback (`1` Confirm / `2` Reopen) |
| **Command Analytics** | `GET /api/admin/queue` | Officer | Filterable active ticket queue |
| | `GET /api/admin/analytics` | Officer | Aggregated dept, 16-taluka, category & auto-closed analytics |
| | `GET /api/admin/grievances/{id}/full` | Officer | Full case dossier (vault, RAG, work orders, notifications, logs) |
| | `POST /api/admin/assistant` | Officer | Grounded AI operational Q&A across live + CSV baseline |
| | `GET /api/admin/outreach-status` | Officer | Channel configuration state & recent outreach outbox |
| | `GET /api/admin/grievances/{id}/voice-preview` | Officer | Generate safe autonomous voice script & privacy lock status |
| | `GET /api/admin/duplicates` / `PATCH .../duplicates/{group_id}` | Officer | Review & confirm/dismiss non-destructive incident clusters |
| | `GET /api/admin/sla-alerts` | Officer | Active SLA risks + historical department/category breach benchmarks |
| | `GET /api/admin/hotspots` | Officer | 16-taluka GIS coordinates (sensitive masked to centroids) |
| | `POST /api/work-orders` / `GET /api/admin/work-orders` | Officer | Dispatch & inspect simulated webhooks (`MOCK-WEBHOOK-Dxxx`) |
| | `GET /api/audit-logs` | Officer | Hash-chained immutable ledger with chain validity check |
| | `POST /api/admin/demo-scenarios` | Officer | Concurrent `3+1` runner creating Routine, Sensitive & Duplicate cases |

---

## Quick Start & Verification

### 1. Local Docker Compose
```bash
cp .env.example .env
# Populate GEMINI_API_KEY, JWT_SECRET, and optional Supabase/ElevenLabs/Langfuse keys
docker compose up -d --build
```
- **Officer Command Centre:** `http://localhost:5173`
- **Backend FastAPI Docs:** `http://localhost:8000/docs`

### 2. Local Development (Backend + Web + Mobile)
```bash
# Backend + Unit Suite (51 deterministic offline-capable tests)
cd backend
uv sync
uv run pytest -v
uv run uvicorn app.main:app --reload --port 8000

# Officer Web Command Centre
cd ../admin-web
npm install
npm run build   # or npm run dev

# Citizen Android / Expo App
cd ../citizen-app
npm install
npx tsc --noEmit
npx expo start
```

See [`docs/problem.md`](docs/problem.md) for HackFusion 4.0 rules/datasets, [`docs/architecture.md`](docs/architecture.md) for data structures & tech rationale, [`docs/my_solution.md`](docs/my_solution.md) for current state + Hybrid ML/Video/STT roadmap, and [`docs/engineering.md`](docs/engineering.md) for ops & CI/CD runbooks.

---

## Team Deployment & Direct-Push CI/CD Cycle

This repository stays on personal GitHub (`Atharvchaskar008/Nivaran` — no GitHub Organization) so all collaborators (`Atharvchaskar008`, `NickXBT`, `prathamesh-lang`, `Hackmaass`) deploy **directly by pushing to `main`**, without needing EC2 `.pem` keys or `.env` files locally:

1. **Pull latest `main` and push directly:**
   ```bash
   git pull --rebase origin main
   git push origin main
   ```
   *(Run local checks first if touching code: `cd backend && uv run --frozen pytest -q`, `cd admin-web && npm run build`, `cd citizen-app && npx tsc --noEmit`.)*
2. **Automatic Deployment & Safety Gates:**
   - **Vercel** (`admin-web/`) builds and deploys [`https://nivaran-command-centre.vercel.app`](https://nivaran-command-centre.vercel.app) automatically (~20s) — broken builds keep the prior site intact.
   - **GitHub Actions ([`ci-cd.yml`](.github/workflows/ci-cd.yml))** runs Gitleaks secret scanning, `60` backend tests/evals + SQL migration/startup preflight, `admin-web` build, and `citizen-app` typecheck before applying pending migrations and selectively rebuilding containers on EC2 (`~/Hackfusion-4.0`, [`https://nivaran.3.105.246.159.sslip.io`](https://nivaran.3.105.246.159.sslip.io)) + pruning Docker layers. *(Commits touching only `*.md`, `docs/**`, or `LICENSE` skip EC2 rebuilds.)*
   - **GitHub Actions ([`android-eas.yml`](.github/workflows/android-eas.yml))** typechecks `citizen-app/` and queues a new Expo EAS `.apk` build automatically via `EXPO_TOKEN` whenever `citizen-app/**` changes.
3. **Officer Command Centre Login:**
   - Both [`https://nivaran-command-centre.vercel.app`](https://nivaran-command-centre.vercel.app) and [`https://nivaran.3.105.246.159.sslip.io`](https://nivaran.3.105.246.159.sslip.io) use the server-configured `DEMO_OFFICER_PASSCODE` (ask the repo owner privately; never commit `.env` or passcodes to Git).

See [`docs/engineering.md`](docs/engineering.md) (Section 6) for EC2/Vercel infrastructure details and pre-merge notes on open branch `feat/wp-01b-citizen-identity` (PR #3).

---

## License

This project is released under the [MIT License](LICENSE).

Made for **HackFusion 4.0** by **Team Dranzer** — Atharv Chaskar, Prathamesh Patil, and Nikhil Awadhwal.
