# Agent 1 work: handoff

Written on 26 December 2026, 6 PM. Agent 1 built the backend and will join the other lanes together.
The finale starts on 29 December at 9 PM and ends on 31 December at 9 AM.

## Start here

Paste this into a new Claude Code session, opened in the Takrarsathi folder:

```text
You are Agent 1 on Takrarsathi. Read docs/AGENT_1_WORK.md, docs/BACKEND_STATUS.md, docs/BACKEND_MAP.md
and docs/harness/CONTRACT.md. Run git status, git branch -a and git worktree list first, and keep all
uncommitted work: it may belong to another session. Work alone, no subagents.
Then continue from "What to do next".
```

## Update, 26 December, 7 PM

The owner gave the backend fixes to another session, and they are done: items 1 and 4 of "What to do next" below, with
local commits from `9ae7baf` on. Do not fix them again. Open faults are listed in [BACKEND_STATUS.md](BACKEND_STATUS.md).
The demo stories were corrected and run with a stand-in for Gemini; item 6, with the real Gemini, is still open.

## Where things stand

- Branch `harness/build`. Agent 1's last code commit is `508cf51`. It is 28 commits ahead of `origin/main`.
- **Nothing is pushed.** The branch exists only on this laptop. On another laptop it must be pushed or copied first.
- Steps 1 to 12 of the owner's list are done, one commit each. Step 13 is paused. The final demo run is not done.

| Step | Result | Commit |
|---|---|---|
| 1 | Known gaps closed; private words out of traces | `7264e5d` |
| 6 | Officers see only their own department | `51d4c9b` |
| 2 | One follow-up question, then an officer | `f3bb831` |
| 3 | Only simple directory questions are answered automatically | `f1d8913` |
| 4 | Sarvam speech with fallbacks | `941a528` |
| 5 | Priority with reasons | `ddbbf8f` |
| 7 | Same problem grouped across languages; private cases kept out | `66bf41c` |
| 8 | Nothing sent twice; failures visible; supervisor alerts; 600 cases | `9f9a076` |
| 9 | Five clear trace steps, listed fields only | `1f11d86` |
| 10 | README, backend map, old plans archived | `e48cc0c` |
| 11 | District settings in `01_Source_Code/Other_Files/data/district.json` | `4b80287` |
| 12 | All tests on a throwaway PostgreSQL | `508cf51` |

Last full check, at `508cf51`: 275 tests passed in memory and 274 on PostgreSQL. The measurements, preflight, migration
check, dashboard build and app type check also passed.

## Other sessions

| Agent | Handoff | Works in | State |
|---|---|---|---|
| 2 | `docs/agent2.md` on `lane/ml`, folder `../Takrarsathi-ml` | nothing yet | No task and no code. Agent 3 has the ML work, so this one is not needed |
| 3 | [AGENT_3_HANDOFF.md](AGENT_3_HANDOFF.md) | `01_Source_Code/Backend/ml/` | Test set locked, router measured, model not started. Not committed |
| 4 | [AGENT_4_HANDOFF.md](AGENT_4_HANDOFF.md) | new files in `01_Source_Code/Backend/tests/` | 36 faults reproduced; permanent tests and report not written |
| 5 | [AGENT_5_HANDOFF.md](AGENT_5_HANDOFF.md) | `admin-web/`, `citizen-app/` | 24 changed files, not committed; final test run open |

Agents 3, 4 and 5 all work in the main folder, on `harness/build`. The uncommitted files there are theirs. Commit by
file name, never `git add .`, and never reset or stash.

## What to do next

1. Fix Agent 4's nine High faults in `01_Source_Code/Backend/app`, each with a failing test first. Agents 3, 4 and 5 do not edit
   `01_Source_Code/Backend/app`, so this can run beside them.
   Then fix number 21 (the sixth person on one Wi-Fi cannot sign in), which matters at the venue, and the other Medium ones.
2. When the owner says the others are done, review their work and run all checks. Leave out anything that weakens a
   test or a safety rule, or changes the friend's calling code, and tell the owner.
3. Fix the backend problems in `REVIEW_FINDINGS.md` and `APP_FINDINGS.md`, once they are written.
4. Correct `BACKEND_STATUS.md`: some rows marked Done are contradicted by Agent 4's faults (at least 14, 17, 26 and 27).
5. Do step 13 (below), only after the fixes: the findings name lines in the present files.
6. Run the three demo stories: `cd 01_Source_Code/Backend && .venv/Scripts/python scripts/verify_demo_scenarios.py --local`.
   They use the real Gemini key.
7. Give the owner a short table: done, failed, untested, and what is needed from them.

### Step 13: move code only

Order: login routes out of `main.py`, then split `routers/grievances.py`, then `db.py`. Change no behaviour. Keep old
imports working. If tests fail and the fix is not quick, undo that split. Then update `BACKEND_MAP.md`.

- Login limits are created inside `create_app`, so every test app has its own. Put them on `app.state`, as the photo
  limits already are; do not make them global.
- Tests replace `app.main.get_settings` and `app.db.httpx.post`, `get` and `delete`. Those names must keep working.
- Keep `/api/grievances/my` before `/api/grievances/{grievance_id}`, or "my" is read as a case number.
- `handle_twilio_voice_gather` and `verify_twilio_request` belong to the friend. Move them unchanged or leave them.
- Never call a method that opens a database connection while already holding one. That caused the freeze fixed in step 12.

## Rules from the owner

- A failing test before each behaviour change. All checks before each commit. One local commit per step.
- Never weaken a test or a safety rule. Made-up data only.
- Never open or print `.env`. Use `01_Source_Code/Backend/scripts/check_keys.py` to see which keys work.
- Ask before pushing, merging to `main`, deploying, or sending real messages or calls. **Pushing `main` deploys.**
- Never use the real database for tests.
- The friend owns the phone agent and the Twilio call code. Change it only to use the shared rules in `case_lifecycle.py`.
- Do not merge `origin/feat/takrarsathi-organizer-first`; it is for reading only.
- Do not build Redis, self-training, a government MCP server or a state-wide rollout.
- Ask before starting incidents that involve several departments.
- Update the app and dashboard when an API changes, and `BACKEND_STATUS.md` at every step.

## Checks

Run these before every commit. They do not depend on each other, so run them at the same time. From Git Bash:

```bash
cd 01_Source_Code/Backend && .venv/Scripts/python -m pytest -q -n 3
cd 01_Source_Code/Backend && .venv/Scripts/python evals/eval_suite.py --strict --json-out ../gates.tmp.json   # then delete the file
cd 01_Source_Code/Backend && .venv/Scripts/python scripts/preflight_check.py
cd 01_Source_Code/Backend && .venv/Scripts/python scripts/run_migrations.py --check
cd admin-web && npm run build
cd citizen-app && npx --no-install tsc --noEmit
```

Without `--json-out`, the measurements overwrite the tracked file `01_Source_Code/Backend/evals/baseline_report.json`.

### Throwaway PostgreSQL

The one used so far was in a temporary folder and stops with its session. To make a new one without Docker:

1. Make a separate Python environment outside the project and run `pip install pixeltable-pgserver` (0.7.2 was used).
   It contains PostgreSQL with pgvector, in `Lib/site-packages/pixeltable_pgserver/pginstall/`.
2. It has no `pgcrypto`. Our SQL switches it on but uses nothing from it, so an empty stand-in is enough. In
   `share/postgresql/extension/` create `pgcrypto--1.0.sql` with one comment line, and `pgcrypto.control` with:

   ```text
   default_version = '1.0'
   relocatable = true
   ```

3. Create and start it: `initdb -D <folder> -U postgres -A trust -E UTF8 --no-locale`, then
   `postgres -D <folder> -p 55432 -h 127.0.0.1 -c max_connections=200`.
4. Run the tests against it. Each run makes its own database and removes it:

   ```bash
   cd 01_Source_Code/Backend && TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:55432/postgres TEST_POSTGRES_DISPOSABLE=1 \
     .venv/Scripts/python -m pytest -q -n 4
   ```

## What the HackFusion portal says (read on 26 December)

- The supplied data "will NOT be used during the actual hackathon evaluation". Judges use "fresh, unseen evaluation
  scenarios". Scoring well on the 800 rows is not enough.
- Training on outside data is **neither allowed nor banned** in the public pages. The FAQ only says "You may use
  open-source tools, but make sure you understand your solution and approach." The owner should ask the organisers.
- A public trace link (Langfuse or LangSmith) is mandatory.
- The demo video is 2 to 5 minutes: one auto-resolved routine case, one sensitive case kept for a person, and one
  duplicate or escalation.
- Timings in `HACKFUSION_REQUIREMENTS.md` are old. Use the ones at the top of this file.

## Not tested, or not finished

- Real voices, a real Sarvam key, a real Android phone, Langfuse, Supabase, and the live server.
- The new dashboard and app screens have been built but not looked at in a browser.
- The other open items are marked Partial or Missing in `BACKEND_STATUS.md`. The main one is that a dispute is not yet
  reviewed by a different officer.
- When deploying, update the backend before the new app and dashboard: both need the new `GET /api/district`.

## Needed from the owner

- Langfuse keys, for the mandatory public trace.
- A Sarvam key, and passcodes for the department desks (`DEPARTMENT_OFFICER_PASSCODES`).
- A Supabase test project, separate from the real one.
- An Android phone test, and a native speaker to read the Marathi and Hindi.
- The organisers' answer about outside data, and the demo video.
- Permission to push `harness/build`, so that the work is not only on one laptop. The GitHub repository could not be
  opened without a login on 26 December, so it appears to be private. Keep it private while `AGENT_4_HANDOFF.md`
  lists open security faults; judges will need access later.
