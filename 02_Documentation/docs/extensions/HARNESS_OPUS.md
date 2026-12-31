# Harness: Opus (lead)

**Starter prompt:** Read `docs/extensions/CONTRACT.md` and `docs/extensions/HARNESS_OPUS.md`. Run prompts O0 to O5 in order,
without waiting for me. After each prompt: run the tests, commit, push `extensions`, tick your progress file and update
`PROGRESS.md`. If `progress/opus.md` has ticks already, continue at the first open one. Between prompts, look for pull
requests from `ext/astra` and `ext/helium`, review them against the contract, and merge those that pass. Never touch `main`.

Folder: `C:\Users\athar\Projects\Nivaran-extensions`, branch `extensions`. Times count from the start; stop a prompt that
runs 20 minutes over, note what is open, and go on.

## O0. Foundation (to 0:25). The others wait for this
Build `store`, `clock`, `hooks` and `policy_link` exactly as in the contract, with migration `020_extension_records.sql` (leave 009 to 019
free for the UI teammate), row level security, memory rollback (`_memory_copy`), automatic loading of routers, and the
console mount. Fire the hooks from filing, status changes, disputes and the sweep. The sweep and new deadlines use the
clock. **Test:** `put_once` from two threads gives one record; rollback removes records; the clock is refused in production.
Push at once and write "foundation ready" in `PROGRESS.md`.

## O1. Extension 7 (to 1:05)
Levels: duty officer (`department_officer`), supervisor (`grievance_officer`), senior officer (`district_head`).
A dispute or a missed deadline moves one level up, tells the new owner and starts the timer from `policy_link` (24 hours for the supervisor, 12 for the senior officer).
Keys: `case|dispute|<count>` and `case|missed|<deadline>`. One sweep moves a case one level at most. At the top, a missed
deadline sets "needs a person" once. From `PERSON_AFTER` disputes on each one also does that; the case is always reopened. `GET /api/extensions/escalation/{case}/timeline`: filing, decisions, every deadline, owner,
reason and proof under one ID. **Demo check:** dispute, move the clock past the supervisor's time, both steps are visible.

## O2. Extension 3 (to 1:55)
Tasks under one case: owner department, deadline, status (`waiting`, `ready`, `working`, `done`, `stopped`), `waits_for`.
- Refuse circles and unknown tasks. Finishing a task makes the next ones ready. Two ready tasks may run together.
- Templates for burst pipe, road and streetlight; an officer confirms or changes the proposed tasks. AI may only propose.
- A department sees its own task and what it waits for, never the hidden parts of a protected case.
- Transfer history is kept. A task that returns to a department it already had, with no new work, note or photo, stops: no
  more transfers, `raise_level`, and the senior officer is named as responsible.
- "Resolved" is refused while a required task is open, also by webhook and field worker.
**Demo check:** road blocked until the pipe is done, light runs in parallel, A to B to A stops.

## O3. Extension 2 (to 2:35)
Keep the present hold for texts that give orders. The water case still gets its ID, its department and a running deadline.
Add a security log: what was asked, what was blocked, which rule, without personal details; officers see it, traces show only the
rule name. Texts of old cases, photos (words in the picture), work notes, and webhooks are data too: mark them,
and check every AI answer against the allowed values. **Test:** at least 25 attacks in three languages, in every one of these
inputs; no role, status, rule or department changes; ordinary complaints with words like "close" and "admin" are not marked.

## O4. Join (to 3:30)
Merge both teammates. A reported repair with a photo goes through `evidence.review`; a doubtful photo keeps the case open for a person.
Then all tests in memory and on a throwaway
PostgreSQL, and the six demo checks in one script, `scripts/extension_demo.py`, that prints passed or failed.

## O5. Finish (to 4:00)
Tests, `PROGRESS.md` with one proof per demo check and what is open (extension 1: the teammate on `main`), `docs/extensions/API.md` for the UI teammate, and a pull
request from `extensions` to `main` that is **not merged**. Ask me before merging.
