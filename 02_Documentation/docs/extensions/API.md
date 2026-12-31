# API of extensions 1 to 7

For the UI teammate. The answers below come from `01_Source_Code/Backend/scripts/extension_demo.py`. Every route needs an officer login. A case that the
officer may not open is missing from lists, and an answer about it is refused. Times are UTC. A refusal has one sentence in `detail`.

Routes for the citizen are marked **citizen**. All other routes need an officer.

## Demo clock: `/api/extensions/clock` (district head, development only)
`GET` gives `{"now": "...", "shifted_hours": 0.0}`. `POST` takes `{"advance_hours": 25}` or `{"reset": true}` and also gives `escalated_ids`.

## Extension 1: `/api/extensions/policy`
| Route | Who | What it does |
|---|---|---|
| `GET /` | officer | `{active, since, types, departments, local_rules, questions, supplied: ["V1","V2","V3","V4"], bad_masters: {"V3": [...]}, may_activate}` |
| `GET /log` | officer | newest first: `[{at, by, version, result: "activated"/"repeated"/"refused", active, before, faults}]` |
| `POST /activate` | supervisor | `{"version": "V2"}`. `V1` brings the original rules back. `{"version": "V3", "bad_master": "unknown_field"}` shows a refusal |
| `POST /preview?offset=&limit=` | supervisor | same body as `activate`, saves nothing: `{active, version, same, plan, as_of, checked, affected, counts: {moves, shorter, longer, newly_overdue, new_questions, review, protected, kept_by_officer, withdrawn}, rows, departments}`. Send `plan` back with `activate`: if a complaint or the rules changed since, it is refused with 409 |
| `POST /preview/upload` | supervisor | the same for four files that nobody has seen before |
| `GET /reconcile` | supervisor | the approved preview against what happened: `{version, planned, applied, pending, changed_since}` or null |
| `POST /upload` | supervisor | form with `version` and the files `departments, categories, local_rules, fields`: all four count, or none |
| `GET /questions?category_id=&taluka=&language=` | everybody | what the active rules ask for this type: `{version, department, sla_days, questions}` |
| `GET /mine/{case}?language=` | **citizen** | `{version, department_id, due_at, missing: [question], next}` |
| `POST /mine/{case}` | **citizen** | `{"answers": {"landmark": "City library", "days_seen": null}, "language": "mr"}`. `null` means "I do not know". Wrong answers are in `refused` |
| `GET /cases/{case}` | officer | the rules of one case, below. The answers of a protected case are hidden; `?reveal=true` shows them and is logged |

After an activation: `{version, before, result: "activated" | "repeated", types, departments, local_rules, questions, cases_checked, cases_changed, cases_waiting}`.
`cases_waiting` are checked by the server in the next minutes. A faulty update gives **422**, and nothing changes:
```json
{"detail": "Nothing was changed. V4 stays active.", "active": "V4",
 "faults": [{"file": "grievance_category_master.csv", "row": 8, "column": "required_fields", "reason": "C007: The question floor_number is not in fields.csv."}]}
```
One question: `{"field_id": "access_blocked", "question": "Is access blocked?", "type": "text | integer | boolean | choice", "constraint": "1..100",
"choices": [{"value": true, "label": "Yes"}]}`. Show buttons when `choices` is not empty.

One case for the officer. In `steps` each pair is before and after:
```json
{"grievance_id": "GRV-2026-0006", "status": "In Progress", "version": "V4", "filed_at": "...", "department_id": "D021", "department": "Road Inspection Cell",
 "sla_days": 3, "due_at": "...", "human_review": false, "protected": false, "evidence_mode": "before_after", "escalation_hours": [12, 6],
 "missing": {"access_blocked": {"question": "Is access blocked?", "why": "Not answered yet."}}, "answers": {"landmark": "City library"},
 "steps": [{"at": "...", "version": "V2", "department": ["D001", "D021"], "due_at": ["...", "..."], "sla_days": [5, 4], "review_added": false, "protected": false}],
 "open_work_orders": [{"work_order_id": "...", "department_id": "D021", "status": "SIMULATED_SENT"}]}
```

## Extension 2: `GET /api/extensions/security/log?grievance_id=`
Newest first, at most 200. Without `grievance_id`: all cases that the officer may open. There are no words of a person in it.
```json
[{"at": "...", "grievance_id": "GRV-2026-0002", "source": "complaint", "source_title": "Complaint", "complaint_kept": true,
  "found": [{"rule": "ASKS_FOR_ACCESS", "asked": "The text asks for the rights of an officer or administrator.",
             "blocked": "Nobody got a right. Rights come only from the login."}]}]
```
- `source`: `complaint, photo, old_case, citizen, work_note, webhook`
- `rule`: `ORDERS_TO_THE_AI, ASKS_FOR_ACCESS, ASKS_TO_CHANGE_THE_CASE, ASKS_FOR_PRIVATE_DATA, CODE_IN_THE_TEXT, HIDDEN_WORDS`. The last one stands beside another rule: the order was hidden, for example in a code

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
- `outlook` (officers of the case, null when nothing is open): `{expected_at, case_due_at, late_hours, path: [task_id], holds_up: task_id, spare_hours: {task_id: hours}}`.
- Another desk gets only its own task and the state of what it waits for.

## Extension 4: `/api/extensions/evidence`
`GET /{case}`: the review of the two current photos.
```json
{"pair": "64 letters", "verdict": "needs_review", "matched": ["..."], "suspicious": ["The after photo looks like a crop of the before photo."],
 "uncertain": ["Only a person can confirm that the reported problem was fixed."], "holds": true, "unclear": false, "decision": null, "reviewed_at": "..."}
```
- `verdict`: `plausible`, `needs_review` (a doubt: a copy, a cut, another place, taken before the complaint) or `more_evidence` (time, place or a clear picture is
  missing, which is no sign of cheating).
- `POST /{case}/decision`: `{pair, decision: "accept" | "reject" | "request_more", reason}`. The first decision for a pair stays. Only a supervisor accepts a photo
  in doubt (403). "reject" and "request_more" hold the case until there is a new photo.
- `GET /demo` (development): two made-up pairs, with `before` and `after` as PNG in base64.
- Time and place of an officer's photo are read when it is uploaded, used once and deleted. They are in no answer. Nothing is read from a citizen's photo. An app
  that makes a photo smaller often loses both: send the file as the camera made it.

## Extension 5: `/api/extensions/silence`
| Route | What it does |
|---|---|
| `GET /mine` **citizen** | open questions on the own cases: `[{grievance_id, question, language, since, prompt, reminders: [{number, sent_at, text}]}]` |
| `POST /drafts` **citizen** | save an unfinished report: `{draft_id, language, resume_step, prompt, answers, urgent, protected}`. 404: it belongs to somebody else. 409: it was sent already |
| `GET /drafts/{id}` **citizen** | open it again at `resume_step` |
| `POST /drafts/{id}/complete` **citizen** | after sending. The saved answers are deleted |
| `GET /` | `{items, summary}`: who is silent. `summary.urgent_unfinished_count` is only a number, for supervisors |
| `GET /{case}` | the state and the reminders of one case |
| `POST /{case}/ask` | `{prompt, language, urgent}`: ask the citizen for a detail |
| `POST /{case}/answered` | the detail arrived |

`question`: `fixed, missing_detail, unfinished_report`. For officers `next` is `{what: "reminder" | "reminder_and_person" | "a_person_decides", at}`. Silence never closes a case. To send again after a lost connection: [OFFLINE_FOR_UI.md](OFFLINE_FOR_UI.md).

## Extension 6: `/api/extensions/hotspots` (supervisors)
`GET /`: `{notice, findings}`. A finding: `key, category_id, place, taluka, incident_count, report_count, incidents: [[{id, date, place, repaired}]], related,
cause, against, strength (low, medium, strong), proposal, decision, repair_held_days, trend (shorter, longer, steady or null), again_by, open_now, urgency, departments, live, inspection`.
The most urgent stands first.
`POST /{key}/decision`: `{decision: "accept" | "refuse", reason, officer_id?, days?}`. With `officer_id` a field worker gets the inspection at once.
`GET /lasting`: how often a repair came back within 30, 60 and 90 days. `GET /demo` (development): one leak against returning leaks.
`GET /inspections`, `POST /inspections/{number}/check` `{result: "verified" | "returned", note}`: the supervisor. `GET /my-inspections`,
`POST /my-inspections/{number}/start` and `/done` `{note}`: the field worker. Nobody checks their own work.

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
`kind`: `filed` (`due_at`), `decision` and `proof` (`who, action, rule, text`), `escalation`, `warning` (`reason, owner, due_at`: the deadline is near), `needs_person`. Here `needs_person` is null or an
object. A protected case shows no words.

## Changed answers of old routes
- `GET /api/categories` and `GET /api/departments` give the active version. The number of types and departments changes, so do not write IDs or numbers into the app.
- A new complaint may carry `"details": {"landmark": "..."}`, the answers to the questions of extension 1. It is optional: what is missing is asked in the chat.
- With `evidence_mode` "before_after" the "Resolved" of a case needs a photo from before and one of the repair, else **409**. If the citizen sent
  none, the office adds it: `POST /api/grievances/{case}/before-photo` or `POST /api/field/cases/{case}/before-photo` with `{"attachment_id": "..."}`.
  A supervisor may send `"proof_exception": "why"` with the status instead. It stands in the history of the case.
- `PATCH /api/grievances/{case}/status` with "Resolved" gives **409** while a required task is open.
- A doubtful or unclear photo with "Resolved" gives 200, but `status` is `In Review`: the photo is kept and a supervisor has to
  look. Show the `status` of the answer, not the one that was sent. A second try without a new photo gives 409 when the photo is in doubt. A supervisor may resolve it.
- A dispute always reopens the same case. From the fifth one on, a person is asked to look each time.
