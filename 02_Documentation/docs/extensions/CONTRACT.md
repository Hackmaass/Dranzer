# Shared contract for extensions 2 to 7

Read this first, whichever lane you are. Source: [EXTENSIONS.pdf](EXTENSIONS.pdf), the organisers' brief. If this file and the brief disagree, the brief wins: say so in your progress file.

**Extension 1 (live policies) was added on 30 December**, on this branch, by Opus: `extensions/policy/`, `policy_rules.py` and
`policy_link.py`. The brief asks for no MCP server.

## Lanes, branches and files

| Lane | Branch | Extensions | May edit |
|---|---|---|---|
| Opus (lead, merges) | `extensions` | Foundation, 7 escalation, 3 dependencies, 2 security, joining | `01_Source_Code/Backend/app/extensions/{store,clock,hooks,policy_link}.py`, `.../escalation/`, `.../tasks/`, `.../security/`, and **all existing backend and database files** |
| Astra | `ext/astra` | 4 photo proof, 6 hotspots | `01_Source_Code/Backend/app/extensions/{evidence,hotspots}/`, `01_Source_Code/Backend/tests/extensions/test_{evidence,hotspots,attack}*.py` |
| Helium | `ext/helium` | 5 silence and offline, demo console, demo script | `01_Source_Code/Backend/app/extensions/silence/`, `01_Source_Code/Other_Files/extension-console/`, `01_Source_Code/Backend/tests/extensions/test_silence*.py`, `docs/extensions/DEMO.md` |

- **Nobody edits `01_Source_Code/Frontend/admin-web/` or `01_Source_Code/Frontend/citizen-app/`.** Another teammate owns the UI on `continuationmain` and also edits
  `case_officer.py`, `policy_gate.py`, `photo_proof.py`, `field.py`, `webhooks.py`. Opus touches those only for a one-line hook.
- Need a change in a file that is not yours? Write it under "Asks" in your progress file and in the pull request. Do not make it.
- Edit only your own file in `docs/extensions/progress/`. Only Opus edits `PROGRESS.md`.
- Astra and Helium: small pull requests into `extensions`, one per finished prompt. Before each: `git fetch && git merge origin/extensions`.
- **Never push or merge into `main` or `continuationmain`: `main` changes the live system.** Never force-push.

## Rules for all code

1. AI may explain, compare and propose. Only fixed rules and signed-in officers change a case, a rule or a role.
2. Every trigger has one unique key and works once, also after a retry, a restart or two requests at the same time.
3. Case ID, original date, history and old deadlines are never changed or deleted.
4. Sensitive or identity-hiding cases: no name, phone, exact place, complaint text or photo in lists, logs, traces or the console.
5. Everything works without any key. Tests never use the internet. `NOTIFICATION_MODE` stays `mock`. Never open or print `.env`.
6. Write a failing test first. Never weaken a test or a safety rule. Use made-up people. No AI credit lines in commits.
7. Short, simple English in every text a person sees. Citizen texts in Marathi, Hindi and English.

## Foundation (Opus builds it first; code against it from minute 0)

```python
# app/extensions/store.py: one table `extension_records`, in memory and in PostgreSQL. No other lane needs a migration.
# Every call joins the open repo.transaction(). A record: {kind, key, grievance_id, data, created_at, updated_at}
put_once(repo, kind, key, data, *, grievance_id=None) -> bool      # False: the key exists, nothing changed
put(repo, kind, key, data, *, grievance_id=None) -> None           # create or replace
get(repo, kind, key) -> dict | None
find(repo, kind, *, grievance_id=None) -> list[dict]               # oldest first
change(repo, kind, key, edit: Callable[[dict], dict]) -> dict      # locked read, edit data, save

# app/extensions/clock.py: the only clock for deadlines, reminders and hotspots. Never datetime.now() there.
now(repo) -> datetime                                              # UTC; real time plus the demo shift
# POST /api/extensions/clock {"advance_hours": 48} or {"reset": true}: district head, refused when APP_ENV=production

# app/extensions/hooks.py
@on("case_filed")       # (repo, cfg, case)
@on("status_changed")   # (repo, cfg, case, before)     also "Resolved" and "Closed"
@on("disputed")         # (repo, cfg, case)
@on("sweep")            # (repo, cfg, now)               every check, and at once after the demo clock moves
# Runs after the case is saved. One failing hook is logged and never stops the others or the case.
```

- `app/extensions/<name>/router.py` with a variable `router` is loaded by itself, prefix `/api/extensions/<name>`.
  `app/extensions/<name>/__init__.py` registers its hooks.
- Officers: `require_officer`, `officer_case` and `require_may` from the existing code decide who sees and does what.
- The browser console in `01_Source_Code/Other_Files/extension-console/` is served at `/extension-console`, only when `APP_ENV=development`.

Shared functions other lanes may call:

```python
policy_link.rules_for(repo, case) -> dict             # department_id, sla_days, evidence_mode (None), escalation_hours ((24, 12))
escalation.raise_level(repo, cfg, case, *, trigger_key, reason) -> bool   # one level up, once per trigger_key
evidence.review(repo, case, before, after) -> dict     # verdict: plausible | needs_review | more_evidence; matched, suspicious, uncertain (lists of sentences)
silence.waiting_for(repo, grievance_id) -> dict | None
```

`policy_link.py` gives the rules of the active version, or these defaults with the original rules. All other code asks only `policy_link`.

## Check before every pull request (about a minute)

    cd 01_Source_Code/Backend && uv run --with pytest-xdist pytest -q -n 8

## Order when time runs short

Drop in this order: visual polish, extra explanations by AI. Never drop one of the six demo checks.
