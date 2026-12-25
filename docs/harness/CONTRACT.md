# Shared contract

## Rules that are never traded away

1. Sensitive and identity-hiding cases always go to a human. No model, app or setting can change that.
2. Policy flags, department and SLA come from the Category Master, never from code.
3. The app's category and confidence are hints. `routing_service.authorize_route` decides on the server.
4. Without a server-verified model reading, a case waits for an officer. Keyword rules only suggest.
5. "Work order sent" is not "resolved". Only an officer or proof resolves; only the citizen confirms.
6. Never merge or drop a duplicate. Every report keeps its own ID.
7. No personal data in traces, logs, embeddings or notifications.
8. Say "simulated" wherever something is simulated.

## AI or rules?

| Decision | Who decides |
|---|---|
| Transcribe, translate, summarise, suggest category | Gemini |
| Is the text dangerous or sensitive? | Rules **and** Gemini; either one is enough to hold |
| Department, SLA, identity hiding, auto-workflow | Category Master, by rule |
| Similar cases, duplicates | Embeddings suggest, officer confirms |
| Delay risk | Statistics, shown as an estimate |
| Closing a case | Officer, then citizen |

## API points both lanes depend on

- `POST /api/grievances/intake-draft` returns `draft_token`. Send it back unchanged on submit.
  If the citizen edits the text or category, the server reads the final version again.
- `POST /api/grievances` may return a **different** `category_id` than the one sent. Show the returned one.
- A routine case comes back as `In Progress`, with `policy_gate_reason` starting `AUTO_WORKFLOW_APPROVED`.
- `POST /api/grievances/{id}/dispute` with `confirm` returns 409 unless the case is resolved.
- `GET /api/admin/queue` is ordered: open first, then severity, then deadline. Do not re-sort by newest.

## Checks (run all before every commit; they are independent, so run them in parallel)

```bash
cd backend && .venv/Scripts/python -m pytest -q -n 4      # needs pytest-xdist
cd backend && .venv/Scripts/python evals/eval_suite.py --strict
cd admin-web && npm run build
cd citizen-app && npx --no-install tsc --noEmit
```

## Definition of done

A packet is DONE when its "Done when" line is shown by a test, a measurement or a screenshot. "Looks fine" is not evidence.

## Known limits, to be stated honestly to judges

- The 800 supplied rows contain only about 61 distinct sentences. 800/800 shows the dataset is covered, not that the system generalises.
- On first run, the offline router scored 25/40 on harder wording and missed 7 of 13 sensitive cases. That is why it may only suggest. It now scores 39/40 because those gaps were fixed, so that set no longer measures new wording.
- Live Gemini accuracy, real speech and the PostgreSQL path have not been measured on this branch.

## Requests between lanes

_(none yet)_
