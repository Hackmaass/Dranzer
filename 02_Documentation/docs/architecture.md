# System Architecture & Data Structures — Takrarsathi

Compact technical specification of Takrarsathi's runtime topology, data structures, vector retrieval, security boundaries, and why each infrastructure choice was made. *(See [`problem.md`](problem.md) for HackFusion requirements and [`BACKEND_MAP.md`](BACKEND_MAP.md) for the code.)*

---

## 1. End-to-End Runtime Topology

```mermaid
flowchart TB
    subgraph Clients["Client Surfaces"]
        Mob["Citizen Android (.apk / Expo SDK 58)"]
        Web["Officer Command Centre (React 19 + Vite)\nVercel CDN: nivaran-command-centre.vercel.app"]
    end

    subgraph EC2["AWS EC2 (t3.small · 3.105.246.159 · 24/7 Awake)"]
        Caddy["Caddy HTTPS (:443, sslip.io TLS, DNS-ready API_BASE_URL)"]
        API["FastAPI (:8000, 1200m mem_limit, json-file log rotation)\nSSE EventBus · 300s SLA Sweeper · Rate Limiters · Modal Circuit Breaker"]
        LG["5-Node LangGraph Pipeline\nintake -> rag_duplicate -> policy_gate -> sla_watchdog -> action_explain"]
    end

    subgraph DataAndAI["Persistence, Observability & AI Services"]
        PG["Supabase PostgreSQL + pgvector + Storage\nRLS citizen_vault · schema_migrations · HNSW 768d · match_* RPCs"]
        Gen["Gemini 3.5 Flash-Lite & gemini-embedding-2 (768d)"]
        TTS["Sarvam speech, ElevenLabs & Twilio / WhatsApp"]
        LF["Langfuse (Async Non-Blocking Trace Flush)"]
        ML["Planned Tier-2: Modal GPU (YOLOv8 / Faster-Whisper / Video)\nWrapped in ModalCircuitBreaker (fallback -> Gemini/Pillow) + n8n Webhooks"]
    end

    Mob -->|HTTPS REST| Caddy
    Web -->|HTTPS REST + CORS| Caddy
    Caddy -->|/api/*, /uploads/*| API --> LG
    LG <--> PG
    LG --> Gen
    LG -.-> LF
    API --> TTS
    API -.-> ML
```

---

## 2. Core Data Structures & Storage Design

### A. In-Flight Pipeline State (`GrievanceAgentState`, `01_Source_Code/Backend/app/agents/state.py`)
A typed dictionary (`TypedDict`) passed sequentially across the 5 compiled LangGraph nodes (`graph.py`):
- **Privacy & Identity:** `grievance_id`, `vault_id`, `anonymized_alias` (`ANON-xxxx`), `anonymous` (`bool`), `location_precision` (`"EXACT_CIVIC"` vs `"TALUKA_CENTROID"`).
- **Intake (PII-scrubbed):** `original_language`, `raw_complaint_text`, `english_complaint_text`, `category_id`, `broad_location_taluka`, `broad_location_locality`, `geo_lat`/`geo_lng`, `image_url`, `ai_image_assessment`, `audio_base64`, `sentiment`, `confidence_score`, `category_row`, `department_row`.
- **RAG & Duplicates:** `embedding` (`list[float]` 768d), `retrieved_cases` (top-5 precedents), `duplicate_group_id`, `duplicate_cluster_size`, `duplicate_candidate_ids`.
- **Policy Gate (Deterministic):** `sensitive`, `identity_hiding`, `auto_resolution_allowed`, `human_review_required`, `ai_auto_closed`, `status`, `priority`, `priority_explained`, `assigned_officer`, `policy_gate_reason`, `resolution_actor`.
- **SLA & Action:** `sla_days`, `due_at`, `sla_risk_score`, `sla_alert_status`, `ai_explanation`, `work_order_id`, `langfuse_trace_id`, `langfuse_trace_url`.

### B. Relational + Vector Schema (`01_Source_Code/Database/schema.sql`)
- **`departments` (20 rows)** & **`categories` (30 rows):** Master routing & statutory policy flags (`sensitive`, `identity_hiding`, `auto_resolution_allowed`, `sla_days`).
- **`historical_grievances` (800 rows):** Includes `embedding VECTOR(768)` + HNSW index (`idx_hist_embedding_hnsw` using `vector_cosine_ops`) for sub-millisecond top-$k$ precedent lookup (`match_historical_grievances`).
- **`citizen_vault`:** Stores PII (`full_name`, `phone`, `email`, `precise_address`, `precise_lat/lng`) behind **PostgreSQL Row-Level Security (RLS)** (`ALTER TABLE citizen_vault ENABLE ROW LEVEL SECURITY`), linked to tickets only by `ANON-xxxx` alias.
- **`duplicate_groups` & `grievances`:** Live grievances index `embedding VECTOR(768)` via `idx_grievances_embedding_hnsw` and match same-taluka tickets within 14 days (`cosine >= 0.82`) and a comparison of problem and place (`incident_service.py`); private cases are never embedded or compared — linking to `duplicate_groups` (`SUGGESTED`/`CONFIRMED`/`DISMISSED`) without dropping any `grievance_id`.
- **`work_orders` & `notifications_outbox`:** Records `MOCK-WEBHOOK-Dxxx` payloads and delivery states (`SIMULATED_SENT`, `LIVE_SENT`, `WITHHELD_SAFETY_LOCK`, `SKIPPED_ANONYMOUS`).
- **`audit_logs`:** Append-only hash-chained ledger (`prev_hash` → canonical SHA-256 `entry_hash` via `audit_service.py`), recording `actor` (`AI_SYSTEM`, `HUMAN_OFFICER`, `CITIZEN`), `model_name`, `confidence_score`, and `policy_rule_applied`.

### C. Repository, Concurrency, Migrations & Resilience (`db.py`, `event_bus.py`, `modal_client.py`, `run_migrations.py`)
- **`DatabaseRepository`:** Uses `psycopg_pool.ConnectionPool(min_size=1, max_size=8)` + `register_vector` in production, and falls back to an in-memory CSV store guarded by `threading.RLock()` when `DATABASE_URL` is blank (powering deterministic offline `pytest` checks). Attachment uploads target Supabase Storage (`REQUIRE_REMOTE_STORAGE=true` blocks ephemeral `/uploads` fallback in deployed DB environments).
- **`AdminEventBus` (`event_bus.py`):** Thread-safe in-memory pub/sub pushing events via `loop.call_soon_threadsafe` into bounded `asyncio.Queue(maxsize=128)` per officer SSE stream (`/api/admin/events`, `20s` keepalives).
- **`OfficerLoginRateLimiter` (`security.py`):** Thread-safe sliding-window `deque[float]` limiter bounded to `2048` IPs (`TRUSTED_PROXY_IPS=172.18.0.1` for Caddy).
- **`ModalCircuitBreaker` (`modal_client.py`):** Three-state (`CLOSED -> OPEN -> HALF_OPEN`) timeout/circuit breaker wrapping future Modal GPU calls (`MODAL_TIMEOUT_SECONDS=4.0`), failing over transparently to Gemini/Pillow so slow cold starts never fail citizen intake.
- **SQL Migration Ledger (`run_migrations.py` & `01_Source_Code/Database/migrations/`):** Runs numbered idempotent SQL (`001_initial_schema.sql`, etc.) under a PostgreSQL advisory lock and `schema_migrations` checksum table prior to backend traffic cutover.
- **Non-Blocking Observability (`observability.py`):** `TraceSession` flushes Langfuse spans on a daemon thread (`_safe_flush`) so tracing adds zero HTTP tail latency.

---

## 3. Why Each Service & Technology Was Chosen

| Component | Chosen Technology | Why It Fits Takrarsathi (And Why Alternatives Lost) |
| :--- | :--- | :--- |
| **Officer Frontend** | **Vercel** (`01_Source_Code/Frontend/admin-web/`) | Global CDN (`100 GB/mo` free), instant `vite build` deploys on push, and removes frontend container builds from EC2. Cross-origin API calls are secured cleanly via `ALLOWED_ORIGINS` and `VITE_API_BASE_URL`. |
| **Core Backend** | **AWS EC2 `t3.small`** (`01_Source_Code/Backend/`) | **Always-on 24/7 (`2 vCPU`, `2 GiB RAM`, `0` cold starts, `~32–65s` Docker rebuilds).** Required for long-lived SSE (`AdminEventBus`), the `300s` `_sla_sweep_loop`, and process-local rate limiters — avoiding **Render Free** (`512 MB RAM`, `0.1 CPU`, `15 min` sleep -> `30–60s` cold start, `3–8+ min` Docker build, `500` build-min/mo cap), **Vercel Serverless** (`500 MB` cap, cuts off SSE), and **AWS App Runner** (closed to new customers, `120s` timeout). Container `mem_limit` (`1200m`), log rotation, and `docker image/builder prune` guard the 19 GB EC2 disk. |
| **Database & Vectors** | **Supabase PostgreSQL + `pgvector`** | Keeps ACID relational joins (`categories`/`departments`), RLS PII isolation (`citizen_vault`), file storage, and 768-dim HNSW vector search (`match_*` RPCs) in **one database**, avoiding synchronization drift between Postgres and a separate vector DB (Pinecone/Qdrant). |
| **Agent Orchestration** | **LangGraph + Langfuse** | Deterministic edge transitions (`START -> intake -> rag_duplicate -> policy_gate -> sla_watchdog -> action_explain -> END`) guarantee `policy_gate_node` can never be skipped by an LLM, while Langfuse emits public trace links for ordinary cases only. |
| **AI & Speech** | **Gemini 3.5 Flash-Lite + `gemini-embedding-2` + ElevenLabs** | Unified 768d multimodal embedding space across English, Marathi, Hindi, audio, and images, paired with multilingual ElevenLabs audio (`TTSService`). *(Heavier custom CV/video/Indic-STT models offload to **Modal GPU** `$30/mo` starter credits so EC2 stays lean.)* |
| **Mobile App** | **Expo SDK 58 + EAS** | Shared `#f2f6fc`/`#2563eb` design system (`theme.ts`), native `expo-audio`/`expo-location`/`expo-image-picker`, and cloud `.apk` builds via `android-eas.yml`. |

### Tables (`01_Source_Code/Database/schema.sql` and `01_Source_Code/Database/migrations/`)

| Table | Holds | Notes |
| :--- | :--- | :--- |
| `departments` | 20 Nanded administrative offices | Mock webhook IDs (`MOCK-WEBHOOK-Dxxx`), service scopes & jurisdiction mapping |
| `categories` | 30 statutory grievance categories | Dynamic policy flags: `sensitive`, `identity_hiding`, `auto_resolution_allowed`, `sla_days` |
| `historical_grievances` | 800 historical Nanded grievances | `VECTOR(768)` + HNSW index (`idx_hist_embedding_hnsw` using `vector_cosine_ops`) |
| `citizen_accounts` | Verified citizen identity index (`auth_user_id UUID PK`, HMAC-SHA256 `phone_lookup_hash UNIQUE`) | **Row-Level Security (`ENABLE ROW LEVEL SECURITY`)** isolates direct PostgREST access; binds returning verified citizens to persistent UUIDs without storing plaintext phone numbers in the identity index |
| `citizen_vault` | Sensitive Citizen PII (`full_name`, `phone`, `email`, exact lat/lng) | **Row-Level Security (`ENABLE ROW LEVEL SECURITY`)** blocks PostgREST reads; exposed only via `ANON-xxxx` alias unless authorized officer triage accesses `/api/admin/grievances/{id}/full` |
| `duplicate_groups` | Suggested / Confirmed / Dismissed incident clusters | Preserves every individual ticket FK while grouping repeat locality spikes |
| `grievances` | Live operational grievances | Tracks `location_precision` (`EXACT_CIVIC` vs `TALUKA_CENTROID`), `VECTOR(768)` HNSW index (`idx_grievances_embedding_hnsw`), policy flags, SLA watchdog & dispute counts |
| `work_orders` | Simulated department webhook dispatches | Audit-logged JSON payloads per routed department |
| `audit_logs` | Hash-chained immutable action ledger | Every row links `prev_hash` -> SHA-256 `entry_hash` (`audit_service.py`), verifiable continuously via `verify_chain()` |
| `notifications_outbox` | WhatsApp / Twilio SMS / Voice Call / Email / Push log | Tracks delivery state (`SIMULATED_SENT`, `LIVE_SENT`, `WITHHELD_SAFETY_LOCK`, `SKIPPED_ANONYMOUS`) |
| `submission_keys`, `supervisor_alerts` | Retry safety and late-case alerts (migration 004) | A repeated submit returns the first case; an alert stays until the supervisor marks it as seen |
| `match_historical_grievances` & `match_live_grievances` | PostgreSQL `pgvector` SQL RPCs | Kept in the schema; the backend now runs its own query, which leaves out private cases. Cosine similarity search (`1 - (embedding <=> query_embedding)`) constrained by taluka and time window |

### Dual-Mode Repository (`01_Source_Code/Backend/app/db.py`)
`DatabaseRepository` uses a `psycopg_pool.ConnectionPool(min_size=1, max_size=8)` backed by `pgvector` when `DATABASE_URL` is configured, and transparently falls back to an **in-memory CSV-seeded store protected by `threading.RLock()`** when `DATABASE_URL` is empty — enabling `100%` offline unit tests (`pytest`) and zero-setup local demonstrations.

---

## 4. Security, Privacy & Direct-Push CI/CD Invariants

1. **Deterministic Policy Gate (`policy_gate.py`):** Forces `human_review_required=True` and `ai_auto_closed=False` if `sensitive`, `identity_hiding`, `not auto_resolution_allowed`, `confidence < 0.85`, or duplicate cluster matched.
2. **Zero-Leakage Privacy:** `scrub_pii()` runs before Gemini and embeddings, and only listed fields reach Langfuse; `Pillow` re-encodes images to strip EXIF GPS when `hide_identity=True`; `geo_service.py` clamps coords to taluka centroids; `WITHHELD_SAFETY_LOCK` blocks external WhatsApp/SMS/calls on sensitive cases; `dispute` permanently sets `auto_resolution_allowed=False`.
3. **Direct-Push CI/CD & DevOps Guardrails (`Atharvchaskar008/Takrarsathi`):** Collaborators push directly to `main` (`git pull --rebase origin main && git push origin main` — no Git Org or PR gate). Vercel deploys `01_Source_Code/Frontend/admin-web/` (`~13–42s`); `ci-cd.yml` runs MIT Gitleaks secret scanning (`.gitleaks.toml`), all pytest/eval checks, migration/startup preflight, selective backend/web Docker rebuilds on EC2 (`~/Hackfusion-4.0`, `ec2-takrarsathi-readonly` key), and automatic Docker disk pruning; `android-eas.yml` runs `tsc --noEmit` + queues EAS `.apk` builds via `EXPO_TOKEN`. `API_BASE_URL` defaults to `https://nivaran.3.105.246.159.sslip.io` and can switch via one GitHub variable when custom DNS is pointed.
