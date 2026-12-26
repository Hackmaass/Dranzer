<p>
  <img src="citizen-app/assets/nivaran-logo.png" alt="Nivaran logo" width="76" />
</p>

# Nivaran

Nivaran helps people in Nanded district report a public problem in Marathi, Hindi or English, by text, voice or photo.
It works out which department is responsible, warns officers before the deadline passes, and lets only the citizen
close the case. Built for HackFusion 4.0.

- **Citizen app** (`citizen-app/`): report, check what the system understood, follow the case, accept the repair or reopen it.
- **Officer dashboard** (`admin-web/`): cases by urgency, the reason for every decision, deadlines, similar reports, history.
- **Backend** (`backend/`): the rules, the AI steps and the database.

## What happens to a complaint

```mermaid
flowchart LR
    A[Citizen speaks,<br/>writes or sends a photo] --> B[System shows what<br/>it understood]
    B --> C[Citizen confirms]
    C --> D[1 Intake] --> E[2 RAG] --> F[3 Policy] --> G[4 Decision] --> H[5 Action]
    H --> I[Officer works on it]
    I --> J{Citizen checks}
    J -->|Fixed| K[Closed]
    J -->|Not fixed| I
```

| Step | What it does |
|---|---|
| 1 Intake | Removes names and numbers, finds the category, department and place |
| 2 RAG | Finds similar past cases as evidence, and recent reports of the same problem |
| 3 Policy | Fixed rules decide whether a person must look first. No AI model can change this |
| 4 Decision | Sets the deadline, the delay risk and the priority with its reasons |
| 5 Action | Sends the work order, writes a short explanation, tells the citizen, records everything |

[docs/BACKEND_MAP.md](docs/BACKEND_MAP.md) follows one complaint through the code, file by file.

## Rules that never change

1. Sensitive cases (women's safety, children, police, corruption) always go to a person, and identity is hidden.
2. Departments, deadlines and privacy flags come from the official Category Master, not from code or AI.
3. Only the citizen closes a case. A reported fix can always be disputed, which reopens the same case.
4. Similar reports are linked, never merged or deleted.
5. The system answers by itself only one kind of question: which department does this work, and how long may it take.
6. Private words never appear in traces, logs, embeddings or messages.
7. Anything simulated says so.

## Real or simulated

| Part | State |
|---|---|
| Understanding text, photos and voice | Gemini, with a key. Without one, keyword rules suggest and an officer decides |
| Marathi, Hindi and English speech | Sarvam, with a key. Otherwise Gemini listens and the phone's own voice speaks |
| Department work orders | Simulated, unless `WORK_ORDER_WEBHOOK_URL` is set. Then signed and retried |
| WhatsApp, SMS and calls | Simulated, unless `NOTIFICATION_MODE=live` and the provider keys are set |
| Email | Always simulated |
| Data | The organisers' made-up data: 30 categories, 20 departments, 800 past complaints |
| Database | PostgreSQL with pgvector when `DATABASE_URL` is set. Otherwise memory only, lost on restart |

What is done, partly done and missing, with the test that proves it: [docs/BACKEND_STATUS.md](docs/BACKEND_STATUS.md).

## Run it

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```bash
cp .env.example .env          # then fill in your keys; never commit this file
```

Set your own `JWT_SECRET`, `CITIZEN_IDENTITY_PEPPER` and `DEMO_OFFICER_PASSCODE`. For a first try, empty the example
`DATABASE_URL` so that nothing touches a real database. Everything else is optional.

```bash
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000    # API pages: http://localhost:8000/docs
cd admin-web && npm install && npm run dev                                   # http://localhost:5173
cd citizen-app && npm install && npx expo start                              # phone, or press w for the web
```

Or start the backend and dashboard together with `docker compose up -d --build`.

`DEMO_OFFICER_PASSCODE` signs in the district supervisor, who sees every department. `DEPARTMENT_OFFICER_PASSCODES`
gives each department its own passcode, and that desk sees only its own cases.

## Check it

```bash
cd backend && uv run pytest -q                                      # no network or keys needed
# the same tests on a real, empty PostgreSQL with pgvector on this computer; never use the real database
cd backend && TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:5432/postgres TEST_POSTGRES_DISPOSABLE=1 uv run pytest -q
cd backend && uv run python evals/eval_suite.py --strict            # safety, routing and privacy measurements
cd backend && uv run python scripts/verify_demo_scenarios.py --local # the three demo stories; needs a Gemini key
cd backend && uv run python scripts/check_keys.py                   # which keys work, without showing them
cd admin-web && npm run build
cd citizen-app && npx tsc --noEmit
```

The measurements use a small set of made-up complaints. They show that the rules hold, not how well the system would
do with real citizens.

## Deploy

**Pushing `main` changes the live system.** GitHub Actions runs the checks, updates the database and restarts the backend
on AWS EC2. Vercel publishes the dashboard. A change in `citizen-app/` also starts a new Android build.
Read [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) first.

- Dashboard: <https://nivaran-command-centre.vercel.app>
- API: <https://nivaran.3.105.246.159.sslip.io/docs>
- [Android builds](https://expo.dev/accounts/atharvchaskar/projects/nivaran-citizen/builds)

## Documents

| File | For |
|---|---|
| [START_HERE.md](docs/START_HERE.md) | New teammates: run it, the data, the rules, what is next |
| [BACKEND_MAP.md](docs/BACKEND_MAP.md) | Finding your way in the backend |
| [BACKEND_STATUS.md](docs/BACKEND_STATUS.md) | What works, with proof |
| [CONTRACT.md](docs/harness/CONTRACT.md) | Rules shared by the app, the dashboard and the backend |
| [architecture.md](docs/architecture.md), [engineering.md](docs/engineering.md) | Database, servers and operations |
| [HACKFUSION_REQUIREMENTS.md](docs/HACKFUSION_REQUIREMENTS.md), [problem.md](docs/problem.md), [datasets.md](docs/datasets.md) | What the organisers ask for |
| [GPT_HANDOFF.md](docs/GPT_HANDOFF.md) | The plan this work follows |
| [archive/](docs/archive/) | Old plans |

## License

[MIT](LICENSE). Made for HackFusion 4.0 by Team Dranzer: Atharv Chaskar, Prathamesh Patil and Nikhil Awadhwal.
