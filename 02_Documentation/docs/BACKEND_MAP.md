# Backend map

All paths are inside `01_Source_Code/Backend/app/`.

## What runs when a complaint is submitted

**First, a draft.** `POST /api/grievances/intake-draft` → `routers/grievances.py: create_intake_draft`

1. `services/sarvam_service.py: transcribe` turns speech into text. If it cannot, Gemini listens.
2. `services/gemini_service.py: analyze_intake` reads text, voice and photo, and suggests a category.
3. `services/routing_service.py: screen_safety` looks for danger in all three languages.
4. `services/follow_up.py: follow_up_question` may ask one short question.
5. `services/routing_service.py: sign_draft` signs the result, so the app cannot change it unnoticed.

Nothing is saved yet. The citizen reads the draft and confirms.

**Then, the complaint.** `POST /api/grievances` → `submit_confirmed_grievance`

1. `services/idempotency.py` and the `submission_keys` table return the first case if this is a repeat.
2. `_create_grievance` checks the confirmation, the category and the place.
3. `routing_service.py: signed_confidence` checks the signature. If the text was edited, Gemini reads it again.
4. `routing_service.py: authorize_route` makes the final choice of category. Safety words win over the citizen's choice.
5. `security.py: scrub_pii` removes names, numbers and emails. Contact details go only to `citizen_vault`.
6. `agents/graph.py: run_grievance_pipeline` runs five steps in this order:

| Step | File in `agents/nodes/` | What it does |
|---|---|---|
| 1 Intake | `intake.py` | Reads the category and department, and hides the exact place when needed |
| 2 RAG | `rag_duplicate.py` | Five similar past cases as evidence; links recent reports of the same problem. Private cases skip this |
| 3 Policy | `policy_gate.py` | `evaluate_policy_gate`: does a person have to look first? |
| 4 Decision | `sla_watchdog.py` | Deadline, delay risk, final priority |
| 5 Action | `action_explain.py` | Saves the case, sends the work order, writes the audit entry, tells the citizen |

7. `services/event_bus.py` updates open dashboards.

**After that**

- Every few minutes the loop in `main.py` runs `sla_service.py: sweep_open_grievances` (late cases, supervisor alerts) and
  `webhook_service.py: resume_pending_work_orders` (deliveries that a restart cut off).
- An officer changes a case through `update_grievance_status`; `case_lifecycle.py: check_officer_change` sets the limits.
- The citizen answers through `confirm_or_dispute_resolution`, or by phone through `handle_twilio_voice_gather`.
  Both use `case_lifecycle.py: confirm_fixed` and `reopen_for_citizen`.

## Files

### Start and settings

| File | Main functions |
|---|---|
| `main.py` | `create_app`: routes, login, health; `lifespan`: start, stop and the repeating check |
| `config.py` | `Settings`: everything read from `.env`, checked at start |
| `schemas.py` | The shape of each request and answer |
| `agents/state.py` | The notes that the five steps pass to each other |
| `security.py` | Who is calling: `get_current_user`, `require_officer`, `require_field_worker`, `require_grievance_reader`; also `scrub_pii`, `limit_ai_use` |
| `db.py` | `DatabaseRepository`: every read and write, for PostgreSQL and for memory. `transaction()` saves all or nothing; `after_commit()` sends things only after saving. Never call an outside service inside `transaction()` |

### Routes (`routers/`)

| File | Covers |
|---|---|
| `grievances.py` | Draft, submit, my cases, case details and photos, officer changes, confirm or dispute, messages, phone answer |
| `officers.py` | Officers sign in; the head of the district makes logins |
| `field.py` | Give work to a field worker; the field worker's own page |
| `admin.py` | Queue, analytics, full case, similar reports, deadlines, supervisor alerts, retries, map, audit, demo stories |
| `media.py` | Photo upload, speech output |
| `reference.py` | Categories, departments, past complaints |
| `webhooks.py` | A department reports that its work is finished; the message must be signed |

### Decisions (`services/`)

| File | Main functions |
|---|---|
| `roles.py` | The five roles: what each may do (`ROLES`) and which cases each may see (`Scope`) |
| `officer_accounts.py` | Names, passwords and sessions of officers |
| `routing_service.py` | `screen_safety`, `suggest_route`, `sign_draft`, `authorize_route`; `wording_supports`: do the citizen's own words fit? |
| `priority_service.py` | `explain_priority`: severity, urgency, people affected, vulnerable people |
| `information_service.py` | `official_answer`: the only thing that is answered without an officer |
| `follow_up.py` | `follow_up_question` |
| `incident_service.py` | `compare_places`, `same_incident`: is this the same problem? |
| `sla_service.py` | `evaluate_sla_risk`, `sweep_open_grievances` |
| `case_lifecycle.py` | `check_officer_change`, `confirm_fixed`, `reopen_for_citizen` |
| `access.py` | `officer_case`, `require_supervisor`, `require_mover`: who may open or move what |
| `holds.py` | `visible_department`: a bribery complaint is seen only by the supervisor until released |

### AI and speech (`services/`)

| File | Main functions |
|---|---|
| `ai_client.py` | `guarded`: a time limit, and a pause for a service that keeps failing; `time_budget`: one limit for a whole submission |
| `gemini_service.py` | `GeminiService`: reads complaints, writes explanations for officers |
| `embedding_service.py` | `EmbeddingService`: numbers for comparing texts |
| `sarvam_service.py` | `transcribe`, `speak` |
| `tts_service.py` | `TTSService`: speaks a case update; Sarvam first, then ElevenLabs |
| `command_assistant.py` | `answer_command_query`: answers officers' questions from the data |
| `modal_client.py` | Optional GPU service; not used by default |

### Sending and recording (`services/`)

| File | Main functions |
|---|---|
| `notification_service.py` | `dispatch_citizen_notification`, `retry_refused_message`; also the call script |
| `webhook_service.py` | `dispatch_department_work_order`, `deliver_work_order`, `retry_failed_work_order` |
| `otp_service.py` | Phone login codes |
| `audit_service.py` | `record_audit_event`, `verify_audit_chain`: each entry locks the one before it |
| `observability.py` | `TraceSession`: Langfuse traces, listed fields only |
| `request_metrics.py` | One log line per request, response times |
| `event_bus.py` | Live updates for the dashboard |
| `idempotency.py` | `IdempotencyStore`: the same request twice counts once |

### Places and photos (`services/`)

| File | Main functions |
|---|---|
| `district.py` | `load_district`: reads `01_Source_Code/Other_Files/data/district.json`, the one place for names, talukas and coordinates |
| `geo_service.py` | `find_taluka`, `resolve_location_with_privacy` |
| `media_service.py` | Checks photos and removes hidden location data |
| `legacy_media_migration.py` | Moves old photos to private storage; run by hand |

## Outside `app/`

| Path | What |
|---|---|
| `01_Source_Code/Backend/scripts/` | Migrations, seeding, key check, demo stories |
| `01_Source_Code/Backend/evals/` | Measurements of routing, safety and privacy |
| `01_Source_Code/Backend/tests/` | Tests; `conftest.py` turns every real service off |
| `01_Source_Code/Database/schema.sql`, `01_Source_Code/Database/migrations/` | The full schema, and the numbered steps to reach it |
