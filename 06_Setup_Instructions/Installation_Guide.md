# Installation guide

No database, no key and no account is needed to run the whole project on one computer. Cases are kept in memory and disappear when it stops.

## 1. What you need

| Tool | Version | From |
|---|---|---|
| Git | any | <https://git-scm.com> |
| uv (brings Python 3.11 or newer by itself) | any recent | <https://docs.astral.sh/uv/getting-started/installation/> |
| Node.js | 22 or newer | <https://nodejs.org> |

The ports 8000, 5173 and 8081 must be free.

## 2. Start everything with one command

```bash
git clone https://github.com/Hackmaass/Dranzer.git
cd Dranzer
uv run 01_Source_Code/Other_Files/start.py
```

The first start installs the packages and takes a few minutes. `--check` starts everything, sees that all parts answer, and stops.
`--phone` also opens the citizen app on an Android phone in the same Wi-Fi, with [Expo Go](https://expo.dev/go).

| Part | Address | Sign in with |
|---|---|---|
| Officer dashboard | <http://localhost:5173> | `collector` / `takrarsathi-on-this-computer`, or press a role below the form |
| Citizen app | <http://localhost:8081> | No number, or any made-up number with the code `123456` |
| API | <http://localhost:8000/docs> | |
| Extension console | <http://localhost:8000/extension-console/> | As for the dashboard |

## 3. See the seven extensions

In the dashboard, open **Extensions** and press **Run all seven**. Or without a browser:

```bash
cd 01_Source_Code/Backend
uv run python scripts/extension_demo.py
```

It must end with `7 of 7 demo checks passed.`

## 4. Run the tests

Each block starts in the main folder of the repository.

```bash
cd 01_Source_Code/Backend
uv run --with pytest-xdist pytest -q -n 4          # about 2,200 tests, no network
```

```bash
cd 01_Source_Code/Frontend/admin-web
npm ci && npm run build
```

```bash
cd 01_Source_Code/Frontend/citizen-app
npm ci && npx tsc --noEmit && npm test
```

```bash
cd 01_Source_Code/Other_Files/whatsapp
npm ci --ignore-scripts && npm test
```

## 5. Start the parts one by one (optional)

First make `01_Source_Code/.env` as described in [Environment_Configuration.md](Environment_Configuration.md). Then, each in its own terminal:

```bash
cd 01_Source_Code/Backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
```

```bash
cd 01_Source_Code/Frontend/admin-web && npm ci && npm run dev
```

```bash
cd 01_Source_Code/Frontend/citizen-app && npm ci && EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo start --web
```

> **Important:** without `EXPO_PUBLIC_API_URL` the citizen app sends its complaints to the live server. In PowerShell run
> `$env:EXPO_PUBLIC_API_URL="http://localhost:8000"` first, then the rest of the line.

**Without uv:** `python -m venv .venv`, activate it, `pip install -r 06_Setup_Instructions/Requirements.txt`, then in `01_Source_Code/Backend`
run `uvicorn app.main:app --port 8000` or `pytest -q`.

**With Docker:** `docker compose -f 01_Source_Code/Other_Files/docker-compose.yml up -d --build` starts the backend and the dashboard. It needs `01_Source_Code/.env`.

## 6. Use a PostgreSQL database (optional)

Set `DATABASE_URL` to an empty PostgreSQL with the extension pgvector, then:

```bash
cd 01_Source_Code/Backend
uv run python scripts/run_migrations.py
uv run python scripts/seed_supabase.py --skip-embeddings   # leave the option out when GEMINI_API_KEY is set
```

## If something goes wrong

| Message | What to do |
|---|---|
| "Another program already uses port …" | Close that program, perhaps an older start |
| "uv is missing" or "node is missing" | Install it and open a new terminal |
| "Node … is too old" | Install version 22 or newer |
| The dashboard says the session has ended | Sign in again. A restart empties the memory |
