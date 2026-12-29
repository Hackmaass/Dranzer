# Takrarsathi — Existing Implementation & Future Benchmark Roadmap

This document captures what **Takrarsathi** runs in production today, the architectural plan to make it an IAS-grade district grievance benchmark, and how to read/extend it safely.

## 1. What Is Built & Live Right Now

| Surface / Capability | Live Endpoint / Status | Verified Implementation |
| :--- | :--- | :--- |
| **Officer Command Centre (`admin-web/`)** | [`https://nivaran-command-centre.vercel.app`](https://nivaran-command-centre.vercel.app) *(EC2 mirror at `nivaran.3.105.246.159.sslip.io`)* | React 19 + Vite + Tailwind + Leaflet + Lenis. Redesigned UI (PR #1), Officer Passcode Sign-In gate (`POST /api/auth/officer-login`, PR #2), live SSE stream (`/api/admin/events`), SVG infographics, grounded Command Assistant, Calling/WhatsApp Hub, 16-Taluka GIS map, Duplicate clusters, SLA Watchdog, Hash Audit log. |
| **Citizen App (`citizen-app/`)** | Expo EAS `.apk` [`670fb4bd-8eaf-444e-aa75-7069b3d199f1`](https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds/670fb4bd-8eaf-444e-aa75-7069b3d199f1) | Expo SDK 58 (Android + Web). `en`/`mr`/`hi` UI, `expo-audio` recorder, GPS/photo picker, editable draft transcript + 1-tap category override chips (`ChatIntakeScreen`), `15s` live status sync, localized `mr`/`hi` TTS + Web Speech fallback, Confirm/Dispute loop. |
| **Backend & 5-Node AI (`backend/`)** | [`https://nivaran.3.105.246.159.sslip.io`](https://nivaran.3.105.246.159.sslip.io) (`APP_ENV=production`) | FastAPI + LangGraph (`intake` → `rag_duplicate` → `policy_gate` → `sla_watchdog` → `action_explain`), Supabase `pgvector` (`30` categories, `800` historical 768d embeddings), `300s` background SLA sweeper, Modal GPU circuit breaker (`modal_client.py`), numbered SQL migrations (`run_migrations.py`), Docker memory/log guardrails, `60/60` pytest suite + `evals/eval_suite.py` passing (`100%` golden / `0.6809` SLA baseline ROC-AUC). |
| **Automated CI/CD & Security** | `Atharvchaskar008/Takrarsathi` (`main`) | Direct push to `main` → Vercel deploys `admin-web` (`~13–42s` calling `sslip.io`), `ci-cd.yml` runs Gitleaks secret scan + `60` pytests/evals + preflight + selective EC2 Docker rebuild + auto disk prune (`~1m 22s` total), `android-eas.yml` queues Expo `.apk` (`EXPO_TOKEN`). No Git Org or PR gate required. |

### What We Stuck With (Deployment Architecture Decision)
- **Kept Backend on AWS EC2 (`t3.small`, `3.105.246.159.sslip.io`) + Frontend on Vercel (`nivaran-command-centre.vercel.app`) + DB/Vectors/Storage on Supabase + Heavy GPU on Modal** rather than shifting the backend to **Render**.
- **Measured 36-Hour Hackathon Rationale:** Current CI/CD ships backend fixes live to EC2 in **`~1m 05s` (`32–65s` Docker rebuild)** and Vercel UI updates in **`13–19s`** with **0 cold starts** and **no build-minute quota**. Shifting to Render would slow deploys to **`3–8+ min`**, enforce a `500` build-min/mo cap + `512 MB RAM` / `0.1 CPU` / `15-min` sleep on Free, and break existing `.apk` installs unless DNS/rebuilds ran first.

### Completed Recently & Active Backlog
1. **Voice STT/TTS & Eval Baseline (Completed):**
   - `media_service.py` now normalizes `;codecs=opus` parameters across both `gemini_service.py` and `embedding_service.py`, `gemini_service.py` eliminates silent `C001` pothole fallbacks and mid-word substring collisions, `tts_service.py` localizes `mr`/`hi` summaries + Web Speech fallback in `TtsPlayButton.tsx`, and `ChatIntakeScreen.tsx` lets citizens edit transcripts & override categories before submitting.
   - `backend/evals/eval_suite.py` establishes reproducible benchmarks (`100.0%` on 32 golden `en`/`mr`/`hi`/adversarial cases with `0` safety/PII leaks; `79.2%` heuristic baseline on 120 historical rows; **`0.6809` ROC-AUC / `0.2476` Brier Score** SLA baseline across `496` resolved rows).
2. **Open PR #3 (`feat/wp-01b-citizen-identity`) & PR #4 (`feat/wp-01c-media-security`):** Both currently need rebase onto `main`, numbered SQL migrations (`database/migrations/002_*.sql`), and live Twilio/bucket verification before merging.

---

## 2. Target Hybrid Neuro-Symbolic Architecture (Gemini + Custom ML + Rules)

Neither **Gemini-only** (uncalibrated confidence, silent audio failures, no learning from district outcomes) nor **Custom-ML-only** (poor zero-shot Marathi/Hindi reasoning on 800 rows) achieves benchmark quality. Takrarsathi combines **both** behind deterministic policy authority:

| Stage | Engine Choice | Exact Role & Benchmark Advantage |
| :--- | :--- | :--- |
| **1. Audio/STT Gate** | Indic-first STT (**Faster-Whisper `large-v3` on Modal** or **Sarvam**) + Gemini dialect normalizer | Strip `;codecs=...`, validate audio >1s/non-silent, prime with Nanded's 16 talukas + 51 localities + local Marathi/Hinglish civic glossary. **Never** fall back silently to `C001`; show editable verbatim transcript + 1-tap category override chips on Citizen Draft card. |
| **2. Vision & Video (`Modal` GPU)** | **YOLOv8** hazard detector + **OpenCV** blur/face/plate redaction + **`ffmpeg`** keyframes + **Gemini Vision** summary | Extracts 3–5 sharpest keyframes + spoken audio from `<=20s` clips (`-map_metadata -1`), draws visual hazard bounding boxes + severity in `CaseDetailPage`, auto-blurs faces/plates when `identity_hiding=True`, and computes `pHash` for duplicate/before-after anti-spoof checks. |
| **3. Category Ensemble** | **Gemini Classifier** + **Trained `scikit-learn` Calibrated Classifier** (on 768d embeddings + TF-IDF) | Replaces `_KEYWORD_CATEGORY_HINTS`. Agreement yields calibrated confidence; **disagreement or `<0.85` forces `human_review_required=True`**. |
| **4. Noise / "Masti" Quarantine** | Custom Noise Classifier + `pHash` repeat detector (`validity_score`) | **Obeys Rule #3 (never auto-rejects).** Scores `<0.30` route to a **Quarantined Noise Triage tab** (keeps `grievance_id`, dispatches zero work orders) for 1-click bulk officer dismissal. |
| **5. SLA Breach Predictor** | Trained **`scikit-learn` / `LightGBM`** on `496` resolved rows + live queue backlog | Replaces fixed weights in `sla_service.py` with calibrated breach probability + top SHAP/feature reasons logged to Langfuse. |
| **6. Statutory Authority** | **100% Deterministic Python (`policy_gate_node`)** | Unchanged: reads `grievance_category_master` dynamically (`C010`, `C017`, `C018`, `C026`, `C030` human-locked), enforces `WITHHELD_SAFETY_LOCK` and RLS PII isolation. |
| **7. Multilingual TTS & Calls** | Localized `mr`/`hi` text → **ElevenLabs / Sarvam** (cached MP3) + **`expo-speech`** fallback | Citizen status summaries translated into Marathi/Hindi before synthesis; Twilio autonomous calls play ElevenLabs audio (`<Play>`) with existing DTMF `1` (Confirm) / `2` (Reopen). |

---

## 3. Self-Evolving Feedback Loop (Safe Champion vs. Challenger MLOps)

Every production interaction already creates labeled feedback (stored PII-scrubbed in `feedback_events`):
- `PATCH /api/grievances/{id}/assign` → Officer category/department corrections.
- `PATCH /api/admin/duplicates/{group_id}` → Confirmed vs. dismissed cluster similarity thresholds.
- Noise Triage bulk dismissal vs. rescue → Refines prank vs. genuine dialect separation.
- `POST /api/grievances/{id}/dispute` (or DTMF `1`/`2`) + `resolved_at - created_at` → Recalibrates SLA delay & dissatisfaction models.

**Safety Gate Before Promotion:** Scheduled retraining (`Modal` / `n8n` cron) trains a **Challenger** against a frozen holdout set + all sensitive-category safety tests. Promotion happens **only** if F1 / ROC-AUC / Brier Score improves **with `0%` safety regressions**, surfacing model version & metrics in an **AI Governance** panel for the District Collector.

---

## 4. `n8n` Automations & Scaling Path (10,000+ Citizens)

- **`n8n` Integration:** Add optional `N8N_WEBHOOK_URL` in `webhook_service.py` and `sla_watchdog_node` (PII-scrubbed payloads with `ANON-xxxx` when `identity_hiding=True`) to drive real department alerts, supervisor escalations, 24h post-resolution follow-up calls, and weekly ML retraining triggers. Optionally add `/api/telegram/webhook` as an additional citizen bot intake channel.
- **Scaling Beyond Single EC2 (`10,000+` concurrent users):** Vercel (`admin-web`), Supabase (`pgvector` + Storage), and Modal (`GPU` scale-to-zero) already scale horizontally. For the backend, upgrade EC2 vertically first (`t3.small` → `t3.medium`), then move `AdminEventBus` (SSE) and rate limiters to **Redis** + single dedicated SLA worker on **AWS ECS Fargate** (never AWS App Runner, which is closed to new customers and cuts off SSE at `120s`).

---

## 5. Next Execution Order
1. **Ship Tier-1 Calibrated ML + Quarantined Noise Triage** (`scikit-learn` SLA & Category ensemble beating the `0.6809` SLA ROC-AUC & `79.2%` historical heuristic baselines on `backend/evals/eval_suite.py`, plus `validity_score < 0.30` Noise tab in `admin-web`).
2. **Resolve PR #3 & PR #4** (`feat/wp-01b-citizen-identity` + `feat/wp-01c-media-security` rebased with `database/migrations/`).
3. **Add Tier-2 Modal GPU (`YOLOv8` + Faster-Whisper + `ffmpeg` Video + privacy face/plate blur via `ModalInferenceClient`) + `n8n` webhooks.**
4. **Final Verification & Pitch:** Run `verify_live_stack.py` + `verify_demo_scenarios.py` on live EC2, audit PII-free Langfuse traces, and finalize the 6-slide PPT + 2–5 min demo video.
