# Start here

For a teammate who continues Takrarsathi. Work on `main`: every other branch is merged into it.

## Run it in 10 minutes

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```bash
git clone https://github.com/Atharvchaskar008/Takrarsathi.git && cd Takrarsathi
cp .env.example .env
```

In `.env`, empty `DATABASE_URL` and the example API keys you do not have. Set your own `JWT_SECRET`,
`CITIZEN_IDENTITY_PEPPER` and `DEMO_OFFICER_PASSCODE`. To sign in with a phone number while testing, set
`CITIZEN_OTP_PROVIDER=mock` and `DEV_CITIZEN_MOCK_OTP=123456`. Then use three terminals:

```bash
cd 01_Source_Code/Backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
cd 01_Source_Code/Frontend/admin-web && npm ci && npm run dev
cd 01_Source_Code/Frontend/citizen-app && npm ci && EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo start --web
```

In PowerShell, set `$env:EXPO_PUBLIC_API_URL="http://localhost:8000"` first. **Without it, the citizen app sends its
complaints to the live server.**

Without a Gemini key everything still runs: fixed rules suggest a category and an officer decides. Without a database,
cases disappear on a restart. Ask Atharv for keys privately; they are never in Git.

## The data

| What | Where |
|---|---|
| 30 categories, 20 departments, 800 past complaints, district settings | `01_Source_Code/Other_Files/data/`, loaded automatically |
| Database tables | `01_Source_Code/Database/schema.sql`, `01_Source_Code/Database/migrations/` |
| Complaints for measuring the rules | `01_Source_Code/Backend/evals/` |
| 1,000 locked test complaints and outside datasets | Not in Git. Ask Atharv for `takrarsathi-extra-data.zip`; see [AGENT_3_HANDOFF.md](AGENT_3_HANDOFF.md) |

## Before each commit

```bash
cd 01_Source_Code/Backend && uv run pytest -q
cd 01_Source_Code/Frontend/admin-web && npm run build
cd 01_Source_Code/Frontend/citizen-app && npx tsc --noEmit
```

## Rules

- **Pushing or merging to `main` changes the live system.** Read [DEPLOY.md](harness/DEPLOY.md) and agree on it first.
- Never commit `.env`. Never run tests against the real database. Use made-up people.
- Write a failing test before you change behaviour. Never weaken a test or a safety rule.
- The Twilio phone-call code has its own owner. Ask before you change it.
- Keep the repository private: [BACKEND_STATUS.md](BACKEND_STATUS.md) lists open faults.

## What to do next

1. Run the three demo stories with a real Gemini key: `cd 01_Source_Code/Backend && uv run python scripts/verify_demo_scenarios.py --local`.
2. Try real Marathi voices with a Marathi speaker. Sarvam itself works with a real key (tested with computer-made clips).
3. Deploy, build a new Android app and practise the demo on a phone.
4. Small known points: on a phone the photo error appears below the visible part of the page; case history shows some
   technical words; the overview has English chart titles that are hard to read.
5. Then the open faults at the end of [BACKEND_STATUS.md](BACKEND_STATUS.md).

To find your way in the code, read [BACKEND_MAP.md](BACKEND_MAP.md). For the shared rules, read [CONTRACT.md](harness/CONTRACT.md).
