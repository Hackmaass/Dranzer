# Agent 5 work: handoff

Written on 26 December 2026, 6 PM. This lane tests and fixes the officer dashboard (`admin-web`) and the citizen app
(`citizen-app`) in a browser. The work is **not finished and not committed**.

## Start here

Paste this into a new Claude Code session, opened in the Takrarsathi folder:

```text
You are Agent 5 on Takrarsathi. Read docs/AGENT_5_HANDOFF.md and docs/harness/CONTRACT.md.
Run git status and git worktree list first, and keep all uncommitted work.
Work alone, no subagents. Then continue from "What to do next".
```

## The owner's request

> Edit only admin-web and citizen-app. Run them with a local backend on unused ports and no real database. Test every
> screen in a browser, phone and desktop sizes, in Marathi, Hindi and English: submit, follow-up, dispute, department
> login, supervisor alerts, retries, errors, offline. Fix what is broken. List backend problems in docs/APP_FINDINGS.md.

So do not fix the backend in this lane.

## Where things stand

- Branch `harness/build`. The fixes are uncommitted: 17 files in `admin-web/` and 7 in `citizen-app/`. These are the
  24 changed files that `AGENT_1_WORK.md` describes as not Agent 1's.
- `01_Source_Code/Backend/ml/` and `01_Source_Code/Backend/tests/probes/` are also uncommitted. They are not from this lane.
- `docs/APP_FINDINGS.md` is **not written yet**. Its contents are drafted at the end of this file.
- Both apps pass the type check with the fixes. `npm run build` has not been run on them.
- The dashboard has no language choice: its interface is English only. It was tested with Marathi and Hindi complaints.

## What was fixed

Citizen app:

- Known problems now have a message in all three languages: wrong code, bad number, too many tries, expired session,
  photo refused, complaint changed, no connection. Raw JSON and "Internal Server Error" are no longer shown.
- The chosen language is remembered after a refresh.
- The offline banner also appears when the connection drops during use. The old "No connection" sign-in error clears
  after reconnecting.
- The follow-up question is not asked again after going back. Corrected words are kept.
- Notes meant for officers are filtered out of "Adding this will help".

Dashboard:

- Finished cases no longer count as waiting, late or delayed.
- Failed loads show an error and "Try again" (complaints, map, decision log, messages, supervisor alerts). Before,
  they showed endless loading or looked empty. The complaints list and the map's district data also retry by themselves.
- Everything is read again after the live connection returns. An open case refreshes when the citizen reopens it.
- Retrying a work order or message reports the real result, not always "Sent again".
- When a desk moves a case to another department, it returns to its list with an explanation.
- Desks no longer see the demo button, which they may not use.
- The CSV has a mark so that Excel can read Marathi and Hindi, and cells cannot run as formulas.
- Layout changes for phones: Similar reports, Decision log, messages and past cases. Shorter chart labels.

## Test results after the fixes

| Script | Result |
|---|---|
| `c2.js` offline at start, retry, follow-up, question, danger | Ran in 3 languages and 2 sizes, no failures; one count to confirm (item 1 below) |
| `c2.js` voice and photo | Phone passed in 3 languages. **Desktop failed in all 3**, cause not known |
| `a2.js` case work, assign, delivery, supervisor, session, offline, reconnect, failed load | Passed on phone and desktop |
| `a3.js` demo cases, CSV, search, bulk update, Marathi and Hindi complaints | Passed on phone and desktop |
| `a3.js` similar reports | **Failed on both sizes**: the test's group never appeared, cause not known |
| `c1.js` full citizen journey | Passed 6 of 6 **before** the fixes; not run since |
| `a1.js` every dashboard page, supervisor and water desk | Ran without errors **before** the fixes; not run since |

The screenshots taken after the fixes have not been looked at, so the layout changes are not confirmed.

## What to do next

1. Explain the open results:
   - Voice, desktop: after the 13 MB photo there was no error message, the test took the photo as accepted, and the
     question screen never came. It may be a real fault or a test that waits too little.
   - Similar reports: either the test's place names do not group, or the page has a fault.
   - `retry` counted 2 cases after a lost reply. The likely reason is that the test reused phone numbers from an earlier
     run (the first run gave 1). `c2.js` now uses new numbers; the rerun was interrupted. Confirm that it gives 1.
2. Run `c1.js`, `a1.js`, `a2.js`, `a3.js` and `c2.js` again. Look at the screenshots, mainly the changed phone layouts
   and the chart labels.
3. Check these, which were noticed but not fixed:
   - The case history and decision log still show technical text, such as raw sweeper messages.
   - The case page still lists "Number of people is not known." as a priority reason.
   - The error page for complaints has no page heading.
   - On a phone, the photo error is at the bottom of the page. Check that a person sees it after pressing the button.
4. Write `docs/APP_FINDINGS.md` from the draft below.
5. Run `cd admin-web && npm run build` and `cd citizen-app && npx --no-install tsc --noEmit`.
6. Show the owner the result, then ask before committing the app changes.

## How to run the tests

The scripts are outside the repo, in `C:\Users\athar\Projects\takrarsathi-ui-tests`. They exist only on this laptop. All three
servers were stopped at handoff. Start each in its own background shell, from Git Bash:

```bash
bash /c/Users/athar/Projects/takrarsathi-ui-tests/start.sh
cd /c/Users/athar/Projects/Takrarsathi/admin-web && VITE_API_BASE_URL=http://localhost:18431 npx --no-install vite --port 18433 --strictPort
cd /c/Users/athar/Projects/Takrarsathi/citizen-app && CI=1 EXPO_NO_TELEMETRY=1 EXPO_OFFLINE=1 EXPO_PUBLIC_API_URL=http://localhost:18431 npx --no-install expo start --web --port 18434
```

- **Always set `EXPO_PUBLIC_API_URL`.** Without it the citizen app uses the live server.
- Restart the citizen app after editing it. The dashboard reloads by itself.
- The backend (18431, with a fake work-order receiver on 18432) does not read `.env`, keeps data in memory, and cannot
  reach other computers. WhatsApp sending is faked. Restart it for clean data.
- Local test logins: `supervisor-local-test`, `roads-desk-local-test`, `water-desk-local-test`,
  `police-desk-local-test`; citizen code `123456`.
- Run from the scripts folder: `node c1.js`, `node c2.js [scenario]`, `node a1.js`, `node a2.js [names]`,
  `node a3.js [names]`. Screenshots go to `shots/`. `sheet.js` and `crop.js` join several into one picture.
- Run `delivery` with nothing else that sends work orders: it switches the fake services to failing for everyone.

## Draft for docs/APP_FINDINGS.md

Seen while testing:

1. `missing_details` can hold a note for officers ("Low automatic confidence — verify suggested category…"). The app
   now filters it.
2. A Marathi complaint about a leaking pipe near a school was suggested as a school problem. The same complaint in
   Hindi and English went to pipeline leakage. This was with the fixed rules, without Gemini.
3. Official answers in Marathi and Hindi contain English department and service names.
4. Finished cases keep `sla_alert_status`, and `/api/admin/sla-alerts` returns closed cases. The dashboard now filters them.
5. Priority reasons such as "None mentioned." make no sense alone.
6. Audit text from the sweeper contains raw timestamps, and the reason for a deadline says "Demo SLA".
7. Error messages are in English only and have no fixed code that an app can translate. A 422 returns a list.
8. The officer's answer reaches the citizen untranslated.
9. `demo-scenarios` creates 4 cases; the dashboard button used to say 3.
10. SMS and phone calls are both stored under the channel `PUSH`, so the dashboard tells them apart by the message text.

Not confirmed, from reading or guessing only:

11. `POST /api/work-orders` may create two orders on a double press.
12. The event stream does not repeat events missed during a disconnect. The dashboard now reloads instead.

## Rules from the owner

- Never open or print `.env`. Never use the real database.
- Ask before pushing, merging to `main` or deploying. **Pushing `main` deploys to the live server.**
- Safety rules and policy stay on the server. Do not re-sort the officer queue. Say "simulated" when it is simulated.
- The interface should be green and feel like a premium government service.
