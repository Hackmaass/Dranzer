# For the UI teammate: show, deploy

The backend of all seven extensions is in `main`. Every route with a real answer: [API.md](API.md).

## 1. Before you start
The new UI, the new name and the extensions are already joined in `main`.

Check after each change: `cd 01_Source_Code/Backend`, `uv run --with pytest-xdist pytest -q -n 4`, then `uv run python scripts/extension_demo.py`. It must end with `7 of 7`.

If you change officer photos or statuses: do not go around `PATCH /api/grievances/{case}/status`. It keeps a case open that must not be closed yet.

## 2. What needs no work
The citizen chat asks the new questions of extension 1, also with buttons, in three languages. Reminders, escalations, held photos and attack checks run
in the server. The chat has the Marathi and Hindi names of the new types and departments.

## 3. Where each extension is on the screen
| Extension | Dashboard | Citizen app |
|---|---|---|
| 1 Rules | Page "Rules" (supervisors): V1 to V4, upload, faults, log. Case page: "Changed rules and details" | The chat asks for the missing details |
| 2 Attacks | Case page and "Decision log": "Orders to the AI that were blocked" | |
| 3 Linked tasks | Case page: "Work of several offices". "Delays": the open tasks of the own office, also of cases of another office | |
| 4 Photo proof | Case page: "Is the repair photo real?" | |
| 5 Silence and offline | Case page: "Waiting for the citizen". "Delays": who has not answered | Unsent messages stay on the device (`src/chat/outbox*.ts`). Reminders in the chat and in "My complaints" |
| 6 Recurring places | "District map", below the map (supervisors) | |
| 7 Escalation | Case page: "Who has it, and until when". "Delays": "Passed up to a higher officer" | |

All calls are in `01_Source_Code/Frontend/admin-web/src/lib/extensions.ts`. Both apps are tested in a real browser, with their own server and made-up data:
`node tests/journey.mjs` in `01_Source_Code/Frontend/admin-web` and in `01_Source_Code/Frontend/citizen-app`.

- A reminder about a report that was begun in the chat and not sent comes from the chat itself (`_watch_report` in `chat_service.py`). The routes
  `silence/drafts` are for other clients.
- On a computer the key of the unsent messages is gone with the browser tab, like the login. On a phone both stay.
- Unsent messages go out when the app is open. Neither app sends in the background.
- A free question to the citizen (`POST silence/{case}/ask`) has no button. The dashboard asks through "Contact the citizen", and the chat takes the answer.

The live server does not serve the console and the demo clock.

## 4. Deploy
- A push to `main` runs the tests, makes a copy of the database, applies migrations `020` and `021`, and restarts the server
  ([DEPLOY.md](../harness/DEPLOY.md)). Both only add a table, a column and indexes. No new key is needed.
- The original rules stay active until a supervisor activates V2. Activate in order: V2, V3, V4. A later deploy keeps the active version.
- Afterwards look at: `/api/health`, a new complaint, activate V2, the same case with its new department and deadline.
- The deployment is not compulsory (first line of the organisers' brief). On a computer `uv run 01_Source_Code/Other_Files/start.py` shows everything.

## 5. What only people can do
The organisers also want: the public trace link in the submission (needs the Langfuse keys), a video of 2 to 5 minutes with one auto-resolved case, one
sensitive case with a person, and one duplicate or escalation ([DEMO_SCRIPT.md](../harness/DEMO_SCRIPT.md)). Real emails need the Gmail keys and
`NOTIFICATION_MODE=live`. The hackathon ends on 31 December at 9:00.
