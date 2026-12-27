# Step 5: officer logins, simple cases, own dashboards

**Goal.** Each officer signs in with their own name and password. Each sees their own work, explained simply.

**May change.** `backend/app/security.py`, `main.py`, `services/access.py`, `routers/admin.py`, `routers/grievances.py`,
new `routers/officers.py`, new `services/case_brief.py`, `db.py`, `schemas.py`, `database/`, `admin-web/`, tests.

**Roles**

| Role | Sees | Does |
|---|---|---|
| District head (Collector) | Everything | Everything, and makes the logins |
| Grievance officer | Everything | Sorts, moves, releases held cases, checks similar reports |
| Tahsildar | All departments in one taluka | Follows up, gives work in the taluka |
| Department officer | One department | Gives work to field staff, closes work |
| Field worker | Only the cases given to them | Starts, adds photo and note, marks the work as done |

- The server applies the limits, not the screen. This covers lists, one case, photos, map, live updates and numbers.
- Passwords are stored as slow one-way hashes. A login can be stopped at once. No shared passcode, no demo token.
- Citizens keep their signed tokens, because the installed Android app needs them.

**Each case shows.** What, where, since when, who is affected, danger, what is missing, first step. Also mood, AI
confidence, the reason, similar reports, and the agents' work as a short conversation. "Open in Google Maps", never for
sensitive or anonymous cases.

**For the organizers** (added by the owner on 27 December)
- The list shows for every case: AI summary, mood, confidence, reason, similar cases and late alerts. Text written by an AI
  carries the words "AI suggestion, not verified".
- Every AI action is logged as `AI_SYSTEM` with model, confidence, time and reason: listening, danger check, sorting, the
  chosen question, similar cases, duplicate group, policy decision, late alert, work order, message, explanation.
- A question that the official list answers can be saved from the chat as an `Auto-Resolved` case, after a clear yes.
- One sensitive case with a human, and one duplicate or late case, also work from the new chat.
- The card in the chat also shows the type and the urgency, and says what was not told.

**"Open in Gmail" on each case** (asked for by the owner on 27 December). It opens Gmail in a new tab with the address,
subject and text filled in. The officer chooses: work order, reminder for a late case, or a question about a missing detail.
- The address comes from `WORK_ORDER_EMAIL_TO`. The officer can change it.
- Never the citizen's name or phone number. A sensitive complaint gives only the case number and "open the dashboard".
- The case shows "opened in Gmail", never "sent", because the dashboard cannot see whether the officer pressed Send.
- The automatic work order email of step 6 stays. The officers' own Gmail accounts are not connected.

**"Send on WhatsApp" next to it** (asked for by the owner on 27 December, instead of Meta's Cloud API). It opens WhatsApp with
the citizen's number and a ready message. The officer presses Send.
- The message is in the language that the citizen chose: complaint number, status, department, one simple sentence and the
  link to the app. Only fixed sentences, never the officer's note or the citizen's name. Unknown language: Marathi.
- Only for a number that was confirmed by SMS code. Never for a sensitive complaint or a hidden identity, and not for a field
  worker.
- The case page shows the number masked. The server gives the link only when the button is pressed.
- The case shows "opened in WhatsApp", never "sent".

**Failing tests first.** For each role: what it may open, change and count, and what it may not. Wrong password, too many
tries, stopped login, old passcode and demo token refused. Brief without AI. No map link for private cases. The Gmail text never
holds a name or a number, and a sensitive case gives nothing but its number. The WhatsApp link exists only for a
confirmed number of an ordinary case, and its text holds no name, no note and no complaint words.

**Check.** The four checks, on PostgreSQL too if it is available, and screenshots of each role's first page.

Also: an answered question is saved only after a clear yes and never for a sensitive type; every AI step leaves its
`AI_SYSTEM` entry; no name, phone number or exact private place in a trace.

**Done when.** The tests pass and five screenshots show five different first pages.
