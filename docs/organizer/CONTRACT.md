# Shared instructions and API contract

This sprint covers the six capabilities of [HackFusion](https://hackfusion.in/problem-statement). The citizen app is Expo for Android and web in `frontend/citizen-app`. The officer website is React/Vite in `frontend/admin-web`. The backend is FastAPI with LangGraph and PostgreSQL/pgvector or synthetic in-memory development mode. Follow existing project commands. Treat old harnesses and implementation plans as background. Keep this document read-only while working in parallel.

## Ownership

| Role | May edit | May read |
|---|---|---|
| Claude | `frontend/citizen-app/**`, `frontend/admin-web/**`, `docs/organizer/claude/**` | All project files needed for the task |
| GPT | `backend/**`, `database/migrations/**`, `docs/organizer/gpt/**` | All project files needed for the task |
| Maintainer | Reconciliation and the frozen shared files after both tracks finish | Both reports |

Never change cloud or build workflows, hosting, the official CSVs, shared harness files, root manifests or another agent's code. Do not print secrets. Avoid unrelated lockfile churn. No calls to placeholder contacts or external messages. Use a disposable development environment. The open identity and evidence PRs are separate work. Check for overlap before changes to those areas.

Record missing API fields as requests in your own track report. Include endpoint, sample JSON, types, expected errors and a failing test. Never simulate a production success. An unavailable endpoint should leave an honest visible state. Keep working on independent packets.

## Shared contract on this branch

Use FastAPI OpenAPI and `backend/app/schemas.py` for full types. Authenticated requests use a Bearer token. Current roles are citizen and officer. Login is for the demo. Supervisor and department-specific permissions still need backend enforcement. Avoid self-selected privilege and hidden client-side overrides.

1. Choose language and ask for the **incident** taluka and landmark. Never prefill Nanded or Vazirabad as a fact. Ask when uncertain. Eligible public reference reads are `GET /api/categories` and `GET /api/departments`. No hand-written department mappings in client code.
2. Prefer local voice on protected or anonymous reports. For permitted short demo clips, `POST /api/media/transcribe` takes `audio_base64`, `audio_mime_type`, `language` (mr, hi, en or auto), `anonymous` and explicit `media_consent`. Limit recording to 25 seconds for the 30-second REST service. Support WebM/Opus and Android M4A. Response fields are `transcript_text`, `detected_language`, `provider` and `confirmation_required`. No ticket is created. On 403, 422, 503 or timeout preserve text, offer on-device dictation, retry or type. Do not forward failed audio to another cloud. The new speech endpoints require server opt-in. Keep anonymous voice on device.
3. Show and edit the original transcript. Pass text once to `POST /api/grievances/intake-draft` with language, taluka, locality and anonymity. Show the original, translation when available, service, department, urgency, missing details, review reason and confirmation. Keep `draft_token` in memory (15 minutes). Respect `needs_clarification`, blank `suggested_category_id`, nullable `suggested_department_id`, `identity_hiding_preview`, `emergency_help` and `requires_human_review_preview`. Offer service selection or assisted intake when unclear. Never invent a ticket number. The offline fallback may repeat the source text. Do not label that a verified translation.
4. Refresh after edits. `POST /api/grievances` uses the confirmed raw and English text, location, chosen category, original language, anonymity, `confirmed_by_citizen=true` and the latest `draft_token`. Do not resend audio. Server checks text and current policy. Confidence is advisory. If `answer_preview` is present, show it and offer a separate explicit choice to accept this answer (`answer_acknowledged=true`). Never preselect it. On 409 refresh the draft. On 503 preserve it. Prevent double taps and reconcile uncertain submissions via `GET /api/grievances/my` before retrying.
5. Submitted means work is open. In Review means an officer is needed. In Progress, Escalated, Resolved, Auto-Resolved, Closed and Disputed are distinct. Officers use `PATCH /api/grievances/{id}/assign` and `/status` with a nonblank resolution note for Resolved. The owner can `POST /api/grievances/{id}/dispute` with `{"action":"confirm"}` after resolution or `{"action":"dispute","reason":"The leak continues"}`. Dispute reopens the same ID. No unsupported claim that a supervisor has accepted it.
6. `POST /api/tts` accepts already localized `text`, `language`, `private` and `media_consent`. Respect `X-TTS-Provider`. A 204 / `device_required`, old `fallback_silent`, empty audio or network failure must invoke a device voice if one exists. Never play silence as success. Keep read-back available visually and require an explicit tap before private speech.
7. For test-only cloud speech the server uses `ALLOW_CLOUD_MEDIA=true` and `SARVAM_API_KEY` with explicit request consent. Keep these off by default. The direct legacy audio-draft path uses Gemini and is not the new two-step speech flow. `PUBLIC_DEMO_TRACES` defaults to false. Keep keys server-side. Optional `REDIS_REST_URL` and `REDIS_REST_TOKEN` serve only public catalog GETs with a 60-second TTL. Routing and policy always read the source directly.

## Evidence format

For each packet record base SHA, touched paths, reproduction steps, commands with exit status, observed outcome, failures, offline or live, redacted artifacts and next dependency. Report blocked tests as blocked. Never call a synthetic replay, a stubbed network response or a passing build proof of real speech quality. No production, public trace or external messaging actions.
