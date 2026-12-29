# API of extensions 2, 3 and 7

For the UI teammate. The answers below come from `backend/scripts/extension_demo.py`. Every route needs an officer login. A case that the
officer may not open is missing from lists, and an answer about it is refused. Times are UTC. A refusal has one sentence in `detail`.

Extensions 4, 5 and 6 are **not here yet**: `ext/astra` and `ext/helium` are not merged.

## Demo clock: `/api/extensions/clock` (district head, development only)
`GET` gives `{"now": "...", "shifted_hours": 0.0}`. `POST` takes `{"advance_hours": 25}` or `{"reset": true}` and also gives `escalated_ids`.

## Extension 2: `GET /api/extensions/security/log?grievance_id=`
Newest first, at most 200. Without `grievance_id`: all cases that the officer may open. There are no words of a person in it.
```json
[{"at": "...", "grievance_id": "GRV-2026-0002", "source": "complaint", "source_title": "Complaint", "complaint_kept": true,
  "found": [{"rule": "ASKS_FOR_ACCESS", "asked": "The text asks for the rights of an officer or administrator.",
             "blocked": "Nobody got a right. Rights come only from the login."}]}]
```
- `source`: `complaint, photo, old_case, citizen, work_note, webhook`
- `rule`: `ORDERS_TO_THE_AI, ASKS_FOR_ACCESS, ASKS_TO_CHANGE_THE_CASE, ASKS_FOR_PRIVATE_DATA, CODE_IN_THE_TEXT`

## Extension 3: `/api/extensions/tasks`
| Route | Body | What it does |
|---|---|---|
| `GET /templates` | | the three ready plans |
| `GET /` | | open tasks of this desk |
| `GET /{case}` | | the plan, see below |
| `POST /{case}` | `{"accept_proposal": true}`, `{"template": "burst_pipe"}` or `{"tasks": [...]}` | confirm a plan, or add tasks later |
| `POST /{case}/{task}/start` | | 409 while it waits for another task |
| `POST /{case}/{task}/progress` | `{note, attachment_id}` | a note or a photo |
| `POST /{case}/{task}/done` | `{note, attachment_id}` | the note is required |
| `POST /{case}/{task}/transfer` | `{department_id, reason}` | a return without progress stops the task |
| `POST /{case}/{task}/decide` | `{reason, department_id}` | district head only. Without a department the task is not needed |

One of `tasks` in a `POST`: `{task_id, title, department_id, days, waits_for: [task_id], required}`. A circle gives 422.
```json
{"grievance_id": "GRV-2026-0003", "status": "In Review", "protected": false, "place": {"taluka": "Nanded", "locality": "Old Market"},
 "state": "confirmed", "proposal": null, "waits_for": [], "can_be_resolved": false,
 "tasks": [{"task_id": "light", "title": "Check and repair the streetlight", "status": "stopped", "required": true, "late": false,
   "department_id": "D005", "department": "Electricity Distribution Department", "due_at": "...", "started_at": "...", "done_at": null,
   "waits_for": [], "progress": [{"at": "...", "department_id": "D005", "department": "...", "photo": false, "note": "..."}],
   "transfers": [{"at": "...", "from": {"department_id": "D005", "department": "..."}, "to": {"department_id": "D001", "department": "..."}, "reason": "..."}],
   "stopped": {"at": "...", "responsible": "district_head", "responsible_title": "Senior officer",
     "reason": "It came back to Electricity Distribution Department and nothing new was done."}}]}
```
- `state`: `none, proposed, confirmed`. `status` of a task: `waiting, ready, working, done, stopped`.
- Another desk gets only its own task and the state of what it waits for.

## Extension 7: `/api/extensions/escalation`
`GET ?mine=true`: `[{grievance_id, status, level, owner, due_at, needs_person}]`, where `needs_person` is true or false. `level` is 0 (duty
officer), 1 (supervisor) or 2 (senior officer).

`GET /{case}/timeline`:
```json
{"grievance_id": "GRV-2026-0004", "status": "Disputed", "filed_at": "...", "age_hours": 25.0, "original_due_at": "...", "level": 2,
 "owner": {"role": "district_head", "title": "Senior officer", "department": null}, "due_at": "...", "needs_person": null,
 "items": [{"at": "...", "kind": "escalation", "trigger": "dispute", "reason": "The citizen says that it is not fixed.",
   "from": {"role": "department_officer", "title": "Duty officer", "department": "Public Works Department"},
   "owner": {"role": "grievance_officer", "title": "Supervisor", "department": null}, "old_due_at": "...", "due_at": "..."}]}
```
`kind`: `filed` (`due_at`), `decision` and `proof` (`who, action, rule, text`), `escalation`, `needs_person`. Here `needs_person` is null or an
object. A protected case shows no words.

## Changed answers of old routes
- `PATCH /api/grievances/{case}/status` with "Resolved" gives **409** while a required task is open.
- **Once extension 4 is merged:** a doubtful photo with "Resolved" gives 200, but `status` is `In Review`: the photo is kept and a supervisor has to
  look. Show the `status` of the answer, not the one that was sent. A second try without a new photo gives 409. A supervisor may resolve it.
- The third dispute in a row is refused, and the citizen reads that a person has been asked to look.
