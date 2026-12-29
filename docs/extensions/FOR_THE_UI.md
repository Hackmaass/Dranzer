# For the UI teammate: join, show, deploy

The backend of all seven extensions is on `extensions` (pull request 6). Every route with a real answer: [API.md](API.md).

## 1. Join your UI with this branch
Pull request 8 (`rebrand/takrarsathi`) and this branch touch two files in the same lines. This join was tried on 30 December in a copy: all tests
pass, the dashboard builds, the citizen app has no type error, 7 of 7 demo checks pass.

1. Merge pull request 8 into `main`, or make your UI branch from it.
2. In a new branch, not on `main`: `git merge origin/extensions`. Git stops at two files.
3. `backend/app/services/observability.py`: keep our line `name=self.name,`. Further up, change the default name
   `"nivaran_grievance_pipeline"` to `"takrarsathi_grievance_pipeline"`.
4. `backend/app/services/webhook_service.py`: keep our four lines (`payload = ...` to `mail["Message-ID"] = ...`) and write `@takrarsathi>` in place of `@nivaran>`.
5. Check: `cd backend`, `uv run --with pytest-xdist pytest -q -n 4`, then `uv run python scripts/extension_demo.py`. It must end with `7 of 7`.

If you change officer photos or statuses: do not go around `PATCH /api/grievances/{case}/status`. It keeps a case open that must not be closed yet.

## 2. What needs no work
The citizen chat asks the new questions of extension 1, also with buttons, in three languages. Reminders, escalations, held photos and attack checks run
in the server. The chat has the Marathi and Hindi names of the new types and departments.

One small thing: "My complaints" in the citizen app has its own list of names (`CATEGORY` and `DEPARTMENT` in `citizen-app/src/i18n/translations.ts`).
The types `C031` to `C060` and departments `D021` to `D028` are not in it and appear in English. Copy their names from `data/local_names.json`.

## 3. What the dashboard still has to show
In this order. The [console](../../extension-console/app.js) has working code for each call.

| # | Where | What | Route |
|---|---|---|---|
| 1 | New page "Rules", for supervisors | active version, a button for V2, V3 and V4, upload of four files, log, and the faults with file, row and reason | `policy`, `/log`, `/activate`, `/upload` |
| 2 | Case page | what an update changed: department, deadline, missing details | `policy/cases/{case}` |
| 3 | Case page | timeline with level, owner and all deadlines | `escalation/{case}/timeline` |
| 4 | Case page | linked tasks: ready, waiting, stopped, with the buttons | `tasks/{case}` |
| 5 | Case page | photo review: matched, suspicious, uncertain, and the decision | `evidence/{case}` |
| 6 | Map page | recurring places with case numbers, dates, what speaks against it, "Plan an inspection" | `hotspots` |
| 7 | Case page or a log page | blocked orders inside a text | `security/log` |
| 8 | List | silent citizens, unfinished urgent reports as a number | `silence` |
| 9 | Citizen app | send again after a lost connection: [OFFLINE_FOR_UI.md](OFFLINE_FOR_UI.md) | `chat` |

The live server does not serve the console and the demo clock. Until page 1 exists, the rules on the live server can be changed only through the API.

## 4. Deploy
- A push to `main` runs the tests, makes a copy of the database, applies migrations `020` and `021`, and restarts the server
  ([DEPLOY.md](../harness/DEPLOY.md)). Both only add a table, a column and indexes. No new key is needed.
- The original rules stay active until a supervisor activates V2. Activate in order: V2, V3, V4. A later deploy keeps the active version.
- Afterwards look at: `/api/health`, a new complaint, activate V2, the same case with its new department and deadline.
- The deployment is not compulsory (first line of the organisers' brief). On a computer `uv run start.py` shows everything.

## 5. What only people can do
The organisers also want: the public trace link in the submission (needs the Langfuse keys), a video of 2 to 5 minutes with one auto-resolved case, one
sensitive case with a person, and one duplicate or escalation ([DEMO_SCRIPT.md](../harness/DEMO_SCRIPT.md)). Real emails need the Gmail keys and
`NOTIFICATION_MODE=live`. The hackathon ends on 31 December at 9:00.
