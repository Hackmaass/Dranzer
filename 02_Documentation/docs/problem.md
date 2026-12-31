# HackFusion 4.0 — Problem Statement & Compliance Spec

> **Source Basis:** [`hackfusion.in/problem-statement`](https://hackfusion.in/problem-statement) (*Agentic AI for Intelligent Grievance Redressal*), [`01_Source_Code/Other_Files/data/dataset_Guide.pdf`](../../01_Source_Code/Other_Files/data/dataset_Guide.pdf), [`01_Source_Code/Other_Files/data/README_dataset_notes.txt`](../../01_Source_Code/Other_Files/data/README_dataset_notes.txt), and the 3 supplied CSVs.

## 1. Core Problem
Traditional civic/district grievance portals are static "submit-and-wait" forms that fail on both sides:
- **Citizens:** Struggle with English forms, unknown department names, colloquial **Marathi/Hindi/English** voice or text complaints, zero status transparency, premature ticket closures without fix verification, and fear of PII/location leaks on sensitive complaints.
- **Administration:** Overwhelmed by manual classification/routing, duplicate complaint floods from the same locality, late SLA breach visibility, and safety hazards if unguarded AI auto-closes or drops critical complaints.

## 2. Official Synthetic Dataset (`01_Source_Code/Other_Files/data/`, Nanded District — 16 Talukas, 51 Localities)
All IDs must remain unchanged when loaded into separate DB tables:

| File | Rows | Key Schema & Operational Facts |
| :--- | :---: | :--- |
| `grievance_category_master.csv` | `30` (`C001–C030`) | **Policy source of truth.** `sla_days` (`1–15`), `default_priority`, `responsible_department_id`, `sensitive`, `identity_hiding`, `auto_resolution_allowed`. **5 human-only sensitive categories** (`sensitive=True`, `identity_hiding=True`, `auto_resolution_allowed=False`): `C010` (Live Wire, `D005`, 1d), `C017` (Women Safety, `D017`, 1d), `C018` (Child Safety, `D018`, 1d), `C026` (Public Threat, `D016`, 1d), `C030` (Confidential Medical, `D004`, 3d). |
| `department_directory.csv` | `20` (`D001–D020`) | Routing targets & placeholder channels (`contact_email_demo`, `mock_webhook_id` = `MOCK-WEBHOOK-D001..D020`, `is_real_contact=False`). Note: `D009` is distinct from `D017`/`D018`; always route via `responsible_department_id`. `D020` handles escalations/misroutes (`C028`, `C029`). |
| `mock_grievance_history.csv` | `800` (`GRV-00001..00800`) | **100% English text**, UTF-8 BOM (`utf-8-sig`), `2024-01-06` to `2026-10-30`. `304` open (`resolution_date` empty), `496` resolved/closed (`324` = **65% breached SLA**, `172` on time). `127` sensitive rows (`0` AI-auto-closed). `93` `AI_SYSTEM_DEMO` auto-closures (`30` `Not satisfied`, `28` `Partially satisfied` → proves why citizen dispute/reopen is essential). `100` recurring complaint texts repeat across dates. |

**Join Keys:** `history.category_id -> categories.category_id` · `history.department_id -> departments.department_id` · `categories.responsible_department_id -> departments.department_id`.

## 3. Required Capabilities, Rules & Deliverables

### 6 Core Capabilities & 8-Step Workflow
1. **Ingest & Schema Integrity:** Load all 3 CSVs cleanly with unchanged IDs.
2. **Multilingual Conversational Intake (`mr`/`hi`/`en` text + voice):** Extract category, normalized English description (required so Marathi/Hindi matches English history), taluka/locality, urgency, missing details + **Citizen Confirmation Gate** before ticket creation.
3. **Dynamic Policy Enforcement:** Read `sensitive` and `identity_hiding` dynamically from `grievance_category_master` (never hardcode category IDs).
4. **Vector RAG Case Memory:** Retrieve top-$k$ historical cases as supporting context only (never override policy).
5. **Non-Destructive Duplicate Grouping:** Combine semantic similarity + location + time window; suggest incident clusters for officer review while keeping every individual `grievance_id`.
6. **Autonomous Tooling & Proactive SLA Watchdog:** Route via `department_directory`, fire mock work-orders (`MOCK-WEBHOOK-Dxxx`), flag pre-breach/chronic SLAs early, log every AI action (`actor=AI_SYSTEM`, model, confidence, policy rule, summary), and support **Citizen Dispute → Auto-Reopen**.

### 7 Non-Negotiable Safety Rules
1. Never auto-close a sensitive or identity-hiding grievance.
2. Never hardcode category lists; read flags dynamically from `grievance_category_master`.
3. **Never automatically reject a grievance or determine legal liability.**
4. Keep human review for sensitive, uncertain, or low-confidence cases.
5. Never silently merge/delete duplicate complaints.
6. Score priority holistically (severity, urgency, affected population).
7. Label AI summaries, risk scores, RAG cases, and image checks as **recommendations, not verified facts**; strip PII/precise addresses from public views and traces.

### Expected Deliverables & Judging Rubric
- **Deliverables:** Clean GitHub repo + `README.md`, Citizen chat UI (voice/text/tracking/dispute), Officer dashboard (AI summary, sentiment, confidence, policy-gate reason, duplicate groups, SLA alerts, `AI_SYSTEM` audit logs), Mock backend API, **Public Observability Trace Link** (Langfuse/LangSmith, PII-free), and **2–5 min Demo Video** showing: (1) Routine auto-workflow, (2) Sensitive human-locked flow, (3) Duplicate/SLA alert preserving IDs.
- **Rubric:** Real-world problem understanding (`20%`), Technical quality & agentic implementation (`20%`), Innovation & appropriate AI use (`15%`), Feasibility & integration (`15%`), Security/privacy/responsible AI (`10%`), Accessibility & voice/language (`10%`), Observability & demo quality (`10%`).

## 4. Takrarsathi Compliance Audit (Current vs. Active Fixes)
| Requirement | Current State in Takrarsathi | Active Gap / Upgrade Target |
| :--- | :--- | :--- |
| Deterministic Policy Gate & PII Vault | **Implemented** (`policy_gate.py`, RLS `citizen_vault`, `scrub_pii`, EXIF strip, `WITHHELD_SAFETY_LOCK`). | Add face/plate pixel blurring on `identity_hiding=True` media. |
| RAG, Duplicates, SLA & Hash Audit | **Implemented** (`pgvector` 768d HNSW, `duplicate_groups`, `sla_service.py`, SHA-256 `audit_logs`, Langfuse). | Upgrade heuristic SLA weights to calibrated `scikit-learn` ML + self-evolving feedback loop. |
| Multilingual Voice (STT/TTS) Intake | **Implemented but buggy:** Web `audio/webm;codecs=opus` MIME & silent fallback to `C001` cause wrong filings; English TTS text sent on `mr`/`hi`. | Fix MIME stripping, remove silent `C001` fallback, two-pass Indic STT + editable draft transcript, localized TTS + `expo-speech` fallback. |
| Spam / "Masti" Noise Handling | Not yet separated from normal queue. | Add **Quarantined Noise / Low-Validity Triage** (`validity_score < 0.30`, zero work orders, 1-click human bulk dismissal — obeys Rule #3). |
| Image/Video Evidence & Automations | Photo EXIF + Gemini Vision advisory implemented; mock work-orders in DB. | Add video keyframe/audio pipeline (`Modal` GPU), YOLO hazard boxes, `pHash` repair proof check, and `n8n` webhook dispatch. |
