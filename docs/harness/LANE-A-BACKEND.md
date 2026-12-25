# Lane A: Backend

Status values: TODO, DOING, DONE, BLOCKED (say on what).

## Organiser requirements first

### A0. Server-side routing safety - DONE
Safety screen, signed drafts, severity-ordered queue, signed phone webhook, honest routine status.
Evidence: `tests/test_routing_safety.py`, 83 tests passing.

### A1. Measure live AI - DONE

> 26 Dec, live `gemini-3.5-flash-lite` (Google closed 2.5 Flash to new keys): golden 32/32, holdout 60/60, challenge 39/40, sensitive recall 100%, history sample 98.3% of 120, no offline answers. Typical answer 0.7 s against 4 s for `gemini-3.5-flash`. Rerun: `python -m evals.eval_suite --live-gemini --strict`.
Run `evals/eval_suite.py --live-gemini`. Ask a teammate to write 60 new complaints (20 Marathi, 20 Hindi, 20 mixed; at least 20 sensitive) without seeing `routing_service.py`, and add them as a new split.
**Done when:** the report shows live accuracy per language, and zero sensitive cases reach the auto workflow.

### A2. Speech that works - DOING (needs an ElevenLabs key and real voices)

> `/api/tts` returns 503 with the text, timeouts and pause after failures are in. Real speech in and out is not tested. Four computer-made Marathi and Hindi recordings were transcribed correctly by Gemini.
- Record 15 real clips (Marathi, Hindi, English; some with street noise) and store expected transcripts. Report word error rate and category accuracy.
- `gemini_service.py` and `tts_service.py` have no timeout. Add one (12 s speech-to-text, 8 s text-to-speech), one retry, and a circuit breaker like `modal_client.py`.
- `/api/tts` returns silent audio with status 200 when it fails. Return 503 plus the localised text so the phone can speak it itself.
- Cap audio size and length; reject empty clips with a clear message.
**Done when:** the clip report exists, and a test shows a hung provider returns within the limit.

### A3. Real webhook and proof of work - DONE

> `tests/test_delivery.py`. Signed, replay-protected, simulated until `WORK_ORDER_WEBHOOK_URL` and its secret are set.
Work orders are saved as `SIMULATED_SENT`; nothing leaves the server. Add an outbox table and a sender that posts to a configurable n8n URL with an HMAC signature, retries with backoff and an idempotency key. Add a signed callback so the department can mark work complete. That moves the case to `Resolved`; the citizen then confirms.
**Done when:** a routine case runs end to end through a real HTTP call, and a repeated callback changes nothing.

### A4. Officer corrects the category - DONE

> `PATCH /api/grievances/{id}/category`; protection can only become stricter.
Officers can change department and assignee but not category. Add `PATCH /api/grievances/{id}/category` that re-reads policy and SLA, writes the audit log and stores the correction as a verified example. A sensitive case stays under human review after the change.
**Done when:** tests cover routine to sensitive, sensitive to routine, and the audit entry.

### A5. Merge the two finished branches - DONE

> OTP login and private media merged in 88e97af, server-side routing kept.
`feat/wp-01c-media-security` already contains `feat/wp-01b-citizen-identity`: OTP login, verified ownership, safe media. Both conflict with `main` in `db.py`, `grievances.py`, `media_service.py` and three app files. Do not rebuild this work. Resolve with its author, keeping `authorize_route` in the submit path.
**Done when:** both test suites pass together.

## Speed and strength

### A6. Remove repeated queries - DONE

> `get_vault_aliases` and migration 003 indexes.
`routers/admin.py:_attach_aliases` runs one query per ticket (up to 500). Use one join or `ANY(%s)`. Batch updates in `sweep_open_grievances`. Add an index matching `_QUEUE_ORDER_SQL`, and check the plan with `EXPLAIN ANALYZE` on 5,000 rows.
**Done when:** a test counts queries for the queue and the count does not grow with rows.

### A7. Redis - TODO
Use it for four things only: Category Master and analytics cache (60 s, cleared on write), rate limits, live-event fan-out, and idempotency keys. If Redis is down the app must still work. Never cache personal data.
**Done when:** the dashboard p95 is measured before and after, and tests pass with Redis stopped.

### A8. No double tickets - DONE

> Checked in the browser: reply lost, Send pressed again, one complaint exists.
Accept an `Idempotency-Key` on submit, so a retry on a weak network returns the first ticket. Rate-limit draft, submit, upload and speech per user.
**Done when:** ten parallel identical submits create one ticket.

### A9. Safe under parallel use - TODO
Two simultaneous actions can read the same previous audit hash and fork the chain. Take a PostgreSQL advisory lock around read-and-append. Move slow AI steps after ticket creation into a worker, so the citizen gets an ID at once.
**Done when:** 50 parallel writes leave `chain_valid` true, and submit p95 is under 1 s excluding AI.

### A10. Named officers and permissions - TODO
Replace the shared passcode with officer accounts: Argon2id hashes, department-scoped roles, HttpOnly Secure SameSite cookies with CSRF protection (the token is in `localStorage` today). Only the owning department and a supervisor can open a sensitive case.
**Done when:** a Water officer gets 403 on a Women Support Cell case.

### A11. See and recover - TODO
JSON logs with a request ID, OpenTelemetry on HTTP, database and AI calls, p50/p95/p99 per route, nightly backup **with a tested restore**, and rollback to the previous image if the health check fails.

### A12. Limit paid AI calls - DONE

> 30 per person and 300 per network every 5 minutes for drafts, speech and the assistant. Sign-in without a number is limited to 10 per network every 5 minutes: raise `ANONYMOUS_SESSION_MAX_REQUESTS` before a demo on shared Wi-Fi.

### A13. Corruption complaints wait for an officer - DONE

> Approved by the owner on 26 Dec. `INTEGRITY_HOLD` keeps the category and its official flags. No false holds in the 800 supplied cases. Checked with a spoken Marathi complaint.

## Extras, only after A1-A5

- **Learning from corrections:** retrain a small classifier on A4's examples. Promote it only if it beats the old one on a fixed test set with zero safety failures. It may add human review, never remove it.
- WhatsApp intake; recurring-problem alerts by locality; SLA model tested on later dates (today's 0.68 AUC is measured on its own training rows).

## Already covered or not needed now

| Idea | Decision |
|---|---|
| SQL injection | Values are parameterised. Check that `update_grievance` column names can only come from code, and add a test |
| API keys on the server | Already so |
| Payment idempotency | No payments; the same idea is A8 |
| Load balancer, several servers | A7 and A9 make it possible. One EC2 box is enough for the finale |
| Moving off AWS | No. Staying on AWS |
