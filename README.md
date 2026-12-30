<p align="center">
  <img src="frontend/citizen-app/assets/takrarsathi-logo.png" alt="Takrarsathi logo" width="88" />
</p>

> **Hand-over guide:** start with [HANDOFF.md](HANDOFF.md). All work is on `main`. The Android APK behind the QR code below is an earlier build and still has the old name, Nivaran.

<h1 align="center">Takrarsathi</h1>

<p align="center">
  Report a public problem in Marathi, Hindi or English, by voice, text or photo.<br />
  AI reads it. Fixed rules and people decide. Only the citizen closes the case.
</p>

<p align="center">
  <a href="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/ci-cd.yml"><img alt="CI and deploy status" src="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/ci-cd.yml/badge.svg?branch=main" /></a>
  <a href="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/android-eas.yml"><img alt="Android build status" src="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/android-eas.yml/badge.svg?branch=main" /></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-14110D" /></a>
</p>

<p align="center">
  <a href="https://nivaran-nanded.vercel.app"><b>Citizen web app</b></a> ·
  <a href="https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds/21b632b9-069a-4c83-adc5-5bec751408cf"><b>Android APK</b></a> ·
  <a href="https://nivaran-command-centre.vercel.app"><b>Officer dashboard</b></a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#safety-and-privacy">Safety</a> ·
  <a href="#integrations-and-mock-apis">Integrations</a> ·
  <a href="#run-it-on-your-computer">Run it</a> ·
  <a href="#android-app-development-build--install">Android</a> ·
  <a href="#api">API</a> ·
  <a href="#tests-and-measurements">Tests</a> ·
  <a href="#deploy-and-operate">Deploy</a> ·
  <a href="#documents">Documents</a>
</p>

Takrarsathi is a complaint system for Nanded district in Maharashtra. People often do not know which office is responsible
for a problem, and complaints pass their deadline before anyone notices. Takrarsathi finds the responsible department, shows
the citizen what it understood before anything is filed, warns officers early, and records the reason for every decision.

It was built for HackFusion 4.0 (*Agentic AI for Intelligent Grievance Redressal*). It is a working prototype that uses
the organisers' made-up data: 30 kinds of problems, 20 departments and 16 talukas. It is not an official government
service. Officers sign in to the live dashboard with their own name and password, which the team can give you.

| For | What they get |
|---|---|
| **Citizens**, Android and web app | On the web, a front page that shows the road of one complaint. Speak, type or send a photo, with or without giving a phone number. Check the draft, follow the case, then accept the repair or reopen it |
| **Department officers**, web dashboard | Their own department's complaints by urgency, the time left, the reason for every decision, similar reports and past cases |
| **District supervisor**, web dashboard | Every department, alerts for late cases, a district map, and a decision log that shows if an entry was changed |

<table>
  <tr>
    <th>1. Say it</th>
    <th>2. Check it before it is sent</th>
    <th>3. Confirm the repair, or reopen</th>
  </tr>
  <tr>
    <td><img src="docs/images/app-tell.png" alt="Citizen app in Marathi: common problems to tap, a button to speak and a box to type" width="260" /></td>
    <td><img src="docs/images/app-check.png" alt="Citizen app: the complaint, its type, the place and how urgent it is, before sending" width="260" /></td>
    <td><img src="docs/images/app-confirm.png" alt="Citizen app: the department says the work is done; buttons for yes and no" width="260" /></td>
  </tr>
</table>

| Officers see the most urgent cases first | A sensitive case waits for a person, with the reasons |
|---|---|
| ![Officer dashboard: list of complaints with time left and priority](docs/images/officer-queue.png) | ![Officer dashboard: a protected case with the reasons for its priority and the officer's decision](docs/images/officer-case.png) |

## Architecture

### The system

```mermaid
flowchart LR
    citizen(["Citizen"]) --> app["Citizen app<br/>Android and web"]
    officer(["Officer"]) --> dash["Officer dashboard<br/>on Vercel"]

    subgraph server["Backend: AWS EC2, Docker Compose"]
        direction TB
        caddy["Caddy<br/>HTTPS"] --> api["FastAPI<br/>login, access, limits"]
        api --> pipeline["Five-step pipeline<br/>LangGraph"]
        pipeline --> rules["Fixed rules<br/>routing, policy, case life"]
        watch["Every 5 minutes<br/>late cases, unsent orders"] --> rules
    end

    subgraph data["Supabase"]
        direction TB
        pg[("PostgreSQL<br/>with pgvector")]
        photos[("Private photo<br/>storage")]
    end

    subgraph outside["Outside services, each optional"]
        direction TB
        gemini["Gemini<br/>reads, compares"] ~~~ langfuse["Langfuse<br/>decision traces"]
        langfuse ~~~ whatsapp["WhatsApp<br/>messages"]
        speech["Sarvam, ElevenLabs<br/>speech"] ~~~ dept["Departments<br/>signed webhooks"]
        dept ~~~ twilio["Twilio<br/>login codes, SMS, calls"]
    end

    app -->|HTTPS| server
    dash -->|HTTPS| server
    server --> data
    server --> outside
```

| Part | Built with | Job |
|---|---|---|
| Citizen app, [`frontend/citizen-app/`](frontend/citizen-app) | Expo 58, React Native, TypeScript | Three languages, voice, photo, location, following a case |
| Officer dashboard, [`frontend/admin-web/`](frontend/admin-web) | React 19, Vite, Tailwind CSS, Leaflet | Complaints, decisions, delays, map and decision log, updated live |
| Backend, [`backend/`](backend) | Python 3.12, FastAPI, LangGraph | Login, rules, the five-step pipeline, all APIs |
| Database, [`database/`](database) | PostgreSQL with pgvector | Cases, contact details, decision log and text vectors in one place |
| Reading, sorting and comparing | Sarvam Prism (danger & sorting), Sarvam-105B (chat replies), Gemini 3.5 Flash-Lite & Embedding 2 | Sorts complaints, reads photos, writes officer explanations, finds similar reports |
| Speech | Sarvam Saaras & Bulbul. Backup: Gemini, ElevenLabs and the phone's own voice | Listens and speaks in Marathi, Hindi and English |
| Traces | Langfuse | Shows what the system decided and why, without the citizen's words |

### From report to closed case

```mermaid
sequenceDiagram
    actor C as Citizen
    participant A as Citizen app
    participant B as Backend
    participant AI as Sarvam and Gemini
    participant D as Department
    actor O as Officer

    C->>A: Speaks, types or adds a photo
    A->>B: Ask for a draft
    B->>AI: Speech to text, then meaning
    AI-->>B: Category, place, summary
    B-->>A: Signed draft, nothing filed yet
    A->>C: Is this right?
    C->>A: Yes, send it
    A->>B: File the complaint
    B->>B: Five steps, saved together
    B-->>A: Case number and deadline
    alt Routine case
        B->>D: Work order
        D-->>B: Work is done
    else A person must look first
        B->>O: Waits in the officer's list
        O->>B: Starts the work, later marks it done
    end
    B-->>C: Is it really fixed?
    alt Yes
        C->>B: Confirm: the case is closed
    else No
        C->>B: Dispute: the same case reopens
    end
```

### The five steps

LangGraph runs the steps in a fixed order. No model can skip one.

| Step | What it does | Who decides |
|---|---|---|
| 1 Intake | Loads the category, department and deadline. Hides the exact place when needed | Category Master |
| 2 RAG | Finds up to five similar past cases as evidence, and recent reports of the same problem. Private cases skip this step | Vectors and place rules suggest, an officer confirms |
| 3 Policy | Decides whether a person must look first | Fixed rules |
| 4 Decision | Sets the deadline, the delay risk and the priority with its reasons | Category Master and past delays |
| 5 Action | Saves the case, sends the work order, writes the decision log, tells the citizen | Fixed rules. Gemini only writes the explanation |

The policy step asks four questions, in this order:

```mermaid
flowchart TD
    start(["Citizen confirmed the draft"]) --> q1{"Sensitive, private,<br/>danger or bribery?"}
    q1 -->|yes| review["In Review<br/>an officer decides"]
    q1 -->|no| q2{"Only a question about<br/>which department?"}
    q2 -->|yes| answer["Auto-Resolved<br/>answer from the directory"]
    q2 -->|no| q3{"Confidence<br/>at least 0.85?"}
    q3 -->|no| review
    q3 -->|yes| q4{"Same problem<br/>already reported?"}
    q4 -->|yes| review
    q4 -->|no| work["In Progress<br/>work order goes out"]
```

High AI confidence alone is never enough. The confidence is held at 0.60 or lower, so an officer looks, when:

- the server has no Gemini reading of the final text;
- the citizen's own words do not fit the category;
- the fixed rules clearly point to another category;
- the text tries to give orders to the AI.

### The life of a case

```mermaid
stateDiagram-v2
    state "In Review" as Review
    state "In Progress" as Progress
    state "Auto-Resolved" as Auto
    [*] --> Review: a person must look
    [*] --> Progress: routine work
    [*] --> Auto: simple question
    Review --> Progress: officer starts the work
    Progress --> Resolved: work reported as done
    Resolved --> Closed: citizen confirms
    Auto --> Closed: citizen accepts
    Resolved --> Disputed: citizen disagrees
    Auto --> Disputed: citizen disagrees
    Closed --> Disputed: citizen reopens
    Disputed --> Progress: officer restarts the work
```

An officer can also mark a case as Escalated. Nobody except the citizen can close one.

### The data

```mermaid
erDiagram
    departments ||--o{ categories : "is responsible for"
    categories ||--o{ grievances : "sets the rules for"
    departments ||--o{ grievances : "works on"
    categories ||--o{ historical_grievances : "groups"
    citizen_vault |o--o{ grievances : "contact details, by alias"
    duplicate_groups |o--o{ grievances : "links similar reports"
    grievances ||--o{ work_orders : "sends"
    grievances ||--o{ audit_logs : "records"
    grievances ||--o{ notifications_outbox : "informs"
    grievances ||--o{ media_attachments : "shows"
    grievances ||--o{ supervisor_alerts : "warns"
```

The **Category Master** (`categories`) is the only source for departments, deadlines and privacy rules. Changing a rule
means changing data, not code. Three smaller tables are not shown: `citizen_accounts` (phone login, stores only a keyed
hash of the number), `submission_keys` (stops double filing) and `schema_migrations`. Details: [docs/architecture.md](docs/architecture.md).

### Why it is built this way

| Decision | Reason | Cost |
|---|---|---|
| AI suggests, fixed rules decide | A wrong or tricked model cannot close or hide a case, or skip a safety check | More cases wait for an officer |
| Records and vectors share one PostgreSQL | No second database to keep in step; a case is saved completely or not at all | Search and records share the same resources |
| One backend process | Live events and limits stay simple and exact | Growing beyond one process first needs a shared store such as Redis |
| Runs without a database or any key | A new developer starts in minutes; tests need no network | Two ways to store data, so the tests run on both |

## Safety and privacy

**Rules that never change**

1. Sensitive cases, such as women's safety, children, threats and live wires, always go to a person, and the citizen's
   identity is hidden. A complaint about bribery waits for the district supervisor.
2. Departments, deadlines and privacy rules come from the Category Master, never from code or AI.
3. Nothing is filed until the citizen confirms, and no complaint is ever rejected automatically.
4. Only the citizen closes a case. A dispute reopens the same case.
5. Similar reports are linked, never merged or deleted. Everyone keeps their own case number.
6. The system answers only one kind of question by itself: which department does this work, and how long may it take.
7. AI results are shown as suggestions, and anything simulated says so.

**How the system protects people**

| Area | Protection | Code in `backend/app/` |
|---|---|---|
| Sign-in | Citizens use a phone code or no number at all. Each officer has an own name and password; the session lasts 8 hours and can be ended at once | `services/officer_accounts.py`, `security.py`, `services/otp_service.py` |
| Access | Five roles. Lists, search, photos, live events and the assistant show an officer only the own cases | `services/roles.py`, `services/access.py`, `services/holds.py` |
| Contact details | Stored in a separate table. Officers' lists show an alias | `db.py` |
| Personal details in the text | Phone numbers, emails, ID numbers and stated names are removed from the text before Gemini reads it, and before it is compared or traced | `security.py` |
| Place | Private and anonymous reports keep only the centre of the taluka, not the exact point | `services/geo_service.py` |
| Photos | Saved again without hidden location data, in private storage | `services/media_service.py` |
| Messages | None for private cases, because someone else may see the phone | `services/notification_service.py` |
| Decision log | Every entry contains the SHA-256 hash of the one before it, so a changed entry shows | `services/audit_service.py` |
| Tricks against the AI | Citizens' text is marked as data. The officers' assistant never reads it | `services/gemini_service.py`, `services/command_assistant.py` |
| Traces | Only listed fields leave the server. Private cases get no public link | `services/observability.py` |
| Start-up | A live server refuses weak secrets, test login codes and a missing database | `config.py` |

GitHub also scans the whole history for secrets before every deploy.

### When something fails

| Problem | What happens |
|---|---|
| Gemini is slow or down | Fixed rules suggest a category and an officer decides. All AI calls for one complaint share 25 seconds |
| Sarvam is down or has no credit | Gemini listens. ElevenLabs reads Hindi and English; the phone's own voice reads the rest |
| A service fails three times in a row | It is skipped for 30 seconds, so nobody waits for it |
| The same complaint is sent twice on a weak network | The first case number comes back. There is no second case |
| The database is away | The app is told to try again (HTTP 503). Nothing is half saved |
| A department system does not answer | Three tries, then officers see the failure and can send it again. A restart does not lose an order |

## Integrations and mock APIs

| Part | Real when | Otherwise |
|---|---|---|
| Reading text, photos and voice | `GEMINI_API_KEY` is set | Fixed rules suggest, an officer decides |
| Marathi, Hindi and English speech | `SARVAM_API_KEY` is set | Gemini listens, the phone's own voice speaks |
| Phone login | Twilio Verify keys are set | People continue without a number |
| Department work orders | `WORK_ORDER_WEBHOOK_URL` and its secret are set | Recorded as `SIMULATED_SENT` |
| WhatsApp | Button opens a pre-filled message for the officer to send | Always assisted manually |
| Update calls (Twilio + Sarvam) | `NOTIFICATION_MODE=live`, Twilio call keys, and recipient in `TEST_CONTACTS` | Recorded as `SIMULATED_SENT` |
| Work-order email (Gmail) | `NOTIFICATION_MODE=live`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, and `WORK_ORDER_EMAIL_TO` | Recorded as `SIMULATED_SENT` |
| Area name from GPS | `GOOGLE_MAPS_API_KEY` is set | Taluka/landmark only ("Open in Google Maps" still works) |
| Decision traces | Langfuse keys are set | Local trace numbers only |

`GET /api/health` shows which services are on. The departments, contacts and 800 past complaints are the organisers'
made-up data, so every department has a mock address such as `MOCK-WEBHOOK-D002`.

<details>
<summary><b>Department webhook: message, signature and answer</b></summary>

**Takrarsathi sends** a work order as `POST` to `WORK_ORDER_WEBHOOK_URL`:

```http
Content-Type: application/json
Idempotency-Key: <the work_order_id below>
X-Nivaran-Timestamp: 1798296615
X-Nivaran-Signature: <HMAC-SHA256 of "timestamp.body", as hex>
```

```json
{
  "work_order_id": "4fefd24e-c5b4-4102-bcc0-4045989f9210",
  "grievance_id": "GRV-2026-0004",
  "department_id": "D002",
  "department_name": "Water Supply Department",
  "mock_webhook_id": "MOCK-WEBHOOK-D002",
  "category_id": "C003",
  "priority": "HIGH",
  "broad_location_taluka": "Nanded",
  "broad_location_locality": "CIDCO",
  "policy_gate_reason": "AUTO_WORKFLOW_APPROVED (C003): Non-sensitive category, …",
  "sla_alert_status": "NONE",
  "notes": "Routed by Takrarsathi.",
  "is_real_contact": false
}
```

A repeated delivery has the same `Idempotency-Key`. Any 2xx answer means received.

**The department answers** when the work is done, signed with the same secret:

```python
import hashlib, hmac, time
import httpx

body = b'{"summary": "Pipe joint replaced and tested."}'
timestamp = str(int(time.time()))
signature = hmac.new(SECRET.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()

httpx.post(
    f"{API}/api/webhooks/work-orders/{work_order_id}/complete",
    content=body,
    headers={
        "Content-Type": "application/json",
        "X-Nivaran-Timestamp": timestamp,
        "X-Nivaran-Signature": signature,
    },
)
# {"grievance_id": "GRV-2026-0004", "status": "Resolved", "repeated": false}
```

The message can also hold `"photo"`: a JPEG, PNG or WebP of the repair in base64. A photo that was used before, for example
the one from before the repair, does not count as proof: the case stays open and an officer is told.

A wrong signature, or one older than five minutes, gets a 403. The citizen still has to confirm before the case closes.
For a sensitive or reopened case, an officer checks the report first.

</details>

## Run it on your computer

You need Git, [uv](https://docs.astral.sh/uv/) and Node 22 or newer. **No database and no keys are needed.**

**Fastest way (one command — Windows or Mac):**

```bash
git clone https://github.com/Atharvchaskar008/Takrarsathi.git
cd Takrarsathi
uv run start.py
```

Add `--phone` to test the citizen app directly on an Android phone on the same Wi-Fi with [Expo Go](https://expo.dev/go):

```bash
uv run start.py --phone
```

| What | Address | Sign in with |
|---|---|---|
| Officer dashboard | <http://localhost:5173> | Name `collector`, password `takrarsathi-on-this-computer` (other roles are created on the page **Logins**) |
| Citizen app (browser) | <http://localhost:8081> | No number, or any made-up number with code `123456` |
| API docs | <http://localhost:8000/docs> | |

Cases are kept in memory and disappear when you stop `start.py`.

<details>
<summary><b>Start the three parts separately</b></summary>

Create a `.env` file in the main folder (never commit it):

```ini
APP_ENV=development
JWT_SECRET=any-long-random-text
CITIZEN_IDENTITY_PEPPER=another-long-random-text
DEMO_OFFICER_PASSCODE=choose-a-first-password
CITIZEN_OTP_PROVIDER=mock
DEV_CITIZEN_MOCK_OTP=123456

# Optional: real AI and speech
GEMINI_API_KEY=
SARVAM_API_KEY=
```

```bash
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend/admin-web && npm ci && npm run dev
```

```bash
cd frontend/citizen-app && npm ci && EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo start --web
```

> [!WARNING]
> Without `EXPO_PUBLIC_API_URL`, the citizen app sends its complaints to the **live server**. In PowerShell, first run
> `$env:EXPO_PUBLIC_API_URL="http://localhost:8000"`, then the rest of the line without that part.

`docker compose up -d --build` starts the backend and the dashboard together.

</details>

## Android app (development, build & install)

The citizen app is built with **Expo SDK 58**, **React Native**, and **TypeScript** (`frontend/citizen-app/`).

| Setting | Value |
|---|---|
| Android package | `com.nivaran.citizen` (`versionCode: 2`, app version `2.0.0`) |
| Permissions | `RECORD_AUDIO`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `CAMERA` |
| Expo plugins | `expo-audio`, `expo-secure-store`, `expo-asset` |
| EAS project | `atharvchaskar/nivaran-citizen` (`preview` profile builds an internal **APK**) |
| Live API URL baked into APK | `https://nivaran.3.105.246.159.sslip.io` |

**1. Test on an Android phone during development (no build needed):**
- Install [Expo Go](https://expo.dev/go) on your Android phone (same Wi-Fi as your laptop).
- From the repo root run: `uv run start.py --phone`
- Scan the QR code shown in the terminal. Use any fake phone number and code `123456`.

**2. Install the built APK on an Android phone (no Expo account needed):**

<table>
  <tr>
    <td><img src="docs/images/android-qr.png" alt="QR code to install the Takrarsathi Android APK" width="140" /></td>
    <td>
      Scan the QR code or open the latest build on your phone:<br />
      <a href="https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds/21b632b9-069a-4c83-adc5-5bec751408cf"><b>expo.dev/…/builds/21b632b9-069a-4c83-adc5-5bec751408cf</b></a><br /><br />
      You can also find newer builds under GitHub → <b>Actions</b> → <b>Android APK Build (Expo EAS)</b> or the <a href="https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds">Expo builds page</a>. If Android warns about an unknown app, tap <b>Settings</b> → allow this source → go back → <b>Install</b>.
    </td>
  </tr>
</table>

**3. Build a new APK:**
- Automatically runs whenever changes under `frontend/citizen-app/**` are merged into `main`.
- Manually: GitHub → **Actions** → **Android APK Build (Expo EAS)** → **Run workflow** (uses the `EXPO_TOKEN` repository secret).
- Or locally (requires an Expo account with access to `atharvchaskar/nivaran-citizen`):

```bash
cd frontend/citizen-app
npm ci
npx expo-doctor
npx tsc --noEmit && npm test
eas login
eas build --platform android --profile preview
```

**4. Check the Android JS bundle locally without Expo cloud:**

```bash
cd frontend/citizen-app
npx expo export --platform android --output-dir .tmp-android-export
```

**Live web fallback:** <https://nivaran-nanded.vercel.app> runs the exact same chat-first citizen app in any mobile browser.

<details>
<summary><b>Use your own PostgreSQL</b></summary>

Use a separate Supabase project or a local PostgreSQL with pgvector, never the live database. Set `DATABASE_URL`, then:

```bash
cd backend
uv run python scripts/run_migrations.py
uv run python scripts/seed_supabase.py      # add --skip-embeddings without a Gemini key
```

</details>

## API

The full list, with every field, is at `http://localhost:8000/docs` when the backend runs on your computer. The live
server answers under `https://nivaran.3.105.246.159.sslip.io/api/` and does not publish those pages. Requests carry the
sign-in token as `Authorization: Bearer <token>`.

| Purpose | Main endpoints | Who |
|---|---|---|
| Sign in | `POST /api/auth/citizen/anonymous`, `…/otp/start`, `…/otp/verify`, `POST /api/auth/officer/login` | Everyone |
| Citizen chat | `POST /api/chat` (primary text/voice/photo/location chat + confirmations) | Citizen |
| Report (compatibility) | `POST /api/media/upload`, `POST /api/grievances/intake-draft`, `POST /api/grievances` | Citizen |
| Follow | `GET /api/grievances/my`, `GET /api/grievances/{id}`, `POST /api/grievances/{id}/dispute` (confirm or reopen; max 5 disputes), `POST /api/tts` | Citizen |
| Update calls | `GET /api/calls/sounds/{name}.mp3`, `POST /api/calls/{id}/answer`, `POST /api/calls/{id}/ended` | Twilio (signed) |
| Work on a case | `GET /api/admin/queue`, `PATCH /api/grievances/{id}/status`, `…/assign`, `…/category`, `…/field-worker`, `POST …/notify` | Officer |
| Work in the field | `GET /api/field/cases`, `POST /api/field/cases/{id}/start`, `…/done` | Field worker |
| Make logins | `GET` and `POST /api/admin/officers`, `PATCH …/{id}`, `POST …/{id}/password` | Head of the district |
| Watch the district | `GET /api/admin/events` (live), `…/sla-alerts`, `…/duplicates`, `…/hotspots`, `…/analytics`, `POST …/assistant` | Officer |
| Proof on a copy | `GET /api/admin/proof`, `…/seal`, `POST …/tamper`, `…/rules` | Supervisor |
| Drill, only on a computer for tests | `GET` and `POST /api/admin/drill` | Supervisor |
| Records | `GET /api/audit-logs`, `GET /api/admin/work-orders`, `GET /api/admin/notifications` | Officer |
| Reference | `GET /api/categories`, `/api/departments`, `/api/district`, `/api/health` | Everyone |
| Departments | `POST /api/webhooks/work-orders/{id}/complete` | Signed message |

## Settings

[`.env.example`](.env.example) lists the settings you may need. Limits and timeouts, with their defaults, are in
[`backend/app/config.py`](backend/app/config.py). Remove the lines you have no real value for: an example key left in
the file is treated as a real one. A live server needs these before it starts:

| Setting | Rule |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | PostgreSQL with pgvector |
| `JWT_SECRET` | At least 32 random characters |
| `CITIZEN_IDENTITY_PEPPER` | At least 32 random characters, different from `JWT_SECRET`. **Never change it later**: citizens would lose access to their complaints |
| `CITIZEN_OTP_PROVIDER` | `twilio` |
| `DEMO_OFFICER_PASSCODE` | First password of the login `collector`, at least 16 characters |

`uv run python scripts/check_keys.py`, in `backend/`, shows which AI keys work without printing them.

## Tests and measurements

```bash
cd backend && uv run pytest -q                              # no network or keys needed
cd backend && uv run python evals/eval_suite.py --strict    # updates evals/baseline_report.json
cd frontend/admin-web && npm run build
cd frontend/citizen-app && npx tsc --noEmit
```

The same backend tests also run on a real, empty PostgreSQL on your own computer. Never point them at the live database:

```bash
cd backend && TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:5432/postgres TEST_POSTGRES_DISPOSABLE=1 uv run pytest -q
```

Results on 27 December 2026 (`CI & Deploy` run `52124325242` and final harness evaluation). The backend tests ran again on 30 December, on one computer:

| Check | Result |
|---|---|
| Backend tests (`uv run --frozen pytest -q`) | **1,813 passed, 7 skipped** |
| Citizen app checks (`tsc --noEmit`, `npm test`, `expo export --platform android`) | Passed |
| Officer dashboard build (`npm run build`) | Passed |
| Final 30-complaint test (15 typed, 10 photo, 5 spoken, 3 languages) | 26 sorted as expected, 4 safely held for an officer |
| Organizers' requirements ([REQUIREMENTS.md](docs/harness/REQUIREMENTS.md)) | 21 `works`, 4 `partly`, 0 `missing` |
| Sensitive cases missed or closed automatically; personal details leaked | 0 |
| Delay risk on 496 past cases | ROC-AUC 0.63 on cases it has not seen (0.68 on its own history): a rough guide. The alerts at half and three quarters of the time are fixed rules |

> [!NOTE]
> These sets are small and made up, and the rules were improved with them. They show that the rules still hold, not how
> well the system would do with real citizens.

## Deploy and operate

> [!IMPORTANT]
> Pushing to `main` changes the live system. Read [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) first.

```mermaid
flowchart LR
    push(["Push to main"]) --> checks["Four checks<br/>secrets, tests,<br/>dashboard, app"]
    checks -->|all pass| build["Build, then<br/>check settings"]
    build --> copy["Copy the<br/>database"]
    copy --> migrate["Update the<br/>tables"]
    migrate --> restart["Restart and<br/>check health"]
    push --> vercel["Vercel publishes<br/>the dashboard"]
    push -->|app changed| eas["Expo builds the<br/>Android app"]
```

If a check or a setting is wrong, the old version keeps running. Changes to documents alone do not restart the server.

| Need | Where |
|---|---|
| Is it healthy, and which services are on? | <https://nivaran.3.105.246.159.sslip.io/api/health> |
| Slowest requests | `GET /api/admin/performance`, as an officer |
| Change a key or the first officer password | GitHub secrets: [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) |
| Go back to the previous version | [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) |
| Android builds | [Expo project page](https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds) |

## Project layout

```text
frontend/        One website: citizens at /, officers at /officer/
  admin-web/     Officer dashboard: sign-in for officers, the supervisor and field workers
  citizen-app/   Citizen app for Android and web
backend/
  app/
    routers/     API endpoints
    agents/      The five-step pipeline
    services/    Rules, AI, speech, messages, decision log
    db.py        Every read and write, for PostgreSQL and memory
  tests/         Backend tests
  evals/         Safety and routing measurements
  scripts/       Migrations, sample data, key check, demo stories
database/        Full schema and numbered migrations
data/            Category Master, departments, past complaints, district settings
docs/            Guides and status
.github/         Checks and deployment
```

## Contributing

1. Work on a branch. Never push straight to `main`: that changes the live system.
2. Write a failing test before you change behaviour. Never weaken a test or a safety rule to make it pass.
3. Use made-up people in tests and examples. Never commit `.env`, and never test on the live database.
4. Run the commands in [Tests and measurements](#tests-and-measurements), then open a pull request. GitHub runs the same
   checks before anything can go live.

## Known limits

- Live calls and work-order emails stay in `NOTIFICATION_MODE=mock` until the owner enables `live`. Only SMS login codes are live.
- Speech was tested with computer-made voices, not yet with real people; the Android APK still needs hands-on phone testing.
- Personal details are removed from text only. A voice recording or photo reaches the AI services with everything that
  can be heard or seen in it, and the name of a third person in free text is not always redacted.
- Repeated citizen disputes are capped at 5 per case (`MAX_DISPUTES = 5`), but a dispute is not yet assigned to a different officer.
- The backend runs as one process on one server.

The full list, with the test behind each finished item, is in [docs/BACKEND_STATUS.md](docs/BACKEND_STATUS.md).

## Documents

| Read this | To |
|---|---|
| [HANDOFF.md](HANDOFF.md) | **Start here** for current status, live links, keys, and handover tasks |
| [DEMO_SCRIPT.md](docs/harness/DEMO_SCRIPT.md) | Follow the 4-minute demo script (routine, sensitive, duplicate) |
| [REQUIREMENTS.md](docs/harness/REQUIREMENTS.md) | Check every organizer requirement with proof |
| [FINISH_HARNESS.md](docs/harness/FINISH_HARNESS.md) | See the final hardening fixes and verification checklist |
| [START_HERE.md](docs/START_HERE.md) | First steps, data, and team rules |
| [BACKEND_MAP.md](docs/BACKEND_MAP.md) | Follow one complaint through the code, file by file |
| [CONTRACT.md](docs/harness/CONTRACT.md) | Know the rules shared by the apps and the backend |
| [BACKEND_STATUS.md](docs/BACKEND_STATUS.md) | See what is done, partly done and missing |
| [architecture.md](docs/architecture.md) | Look up tables, storage and technology choices |
| [DEPLOY.md](docs/harness/DEPLOY.md) | Deploy, or go back to the previous version |
| [HACKFUSION_REQUIREMENTS.md](docs/HACKFUSION_REQUIREMENTS.md), [problem.md](docs/problem.md), [datasets.md](docs/datasets.md) | Check what the organisers ask for and what the data contains |

## License

[MIT](LICENSE). Made for HackFusion 4.0 by Team Dranzer: Atharv Chaskar, Prathamesh Patil and Nikhil Awadhwal.

Live web app: [www.takraarsathi.in](https://www.takraarsathi.in) (officer dashboard at [`/officer/`](https://www.takraarsathi.in/officer/)).
