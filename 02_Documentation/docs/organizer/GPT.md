# GPT / Codex master prompt · backend and evaluation

Work in `work/gpt-backend` from `origin/feat/nivaran-organizer-first`. Read `docs/organizer/CONTRACT.md` first. You own the FastAPI service, its evaluation and append-only migrations. Inspect status and open PR overlap first. Preserve work already present. No client, deployment, AWS, main branch, supplied CSV or shared harness edits. Run the following packets in order. Start with code and tests where the evidence is missing.

For each packet produce a focused working prompt at `docs/organizer/gpt/<packet>.md` from the current code, target user outcome, owned paths, red test, implementation plan, verification commands and stopping condition. Execute that prompt yourself. Update `docs/organizer/gpt/STATUS.md` with evidence, blockers and exact client requests. Resume at the first unverified check. Keep a failing example before each fix. No production data or external side effects. Use disposable databases and simulated recipients. Do not assign a success label to an unavailable service.

## G1 · Intake and policy first

Run the backend checks and inspect `services/routing.py`, `draft_review.py`, `routers/grievances.py` and the five LangGraph nodes under `backend/app`. Verify 800 unique submissions without label leakage and the separate wording probes. Review the four abstentions with independent speakers. Collect new phrasing before changing rules. Test dynamically changed flags, re-keyed categories, missing departments, untrusted hints, white space, unsupported locations, Marathi suffixes, transliteration, two hazards and edited or omitted draft tokens. Unknowns must get assisted intake and preserve the complaint rather than forcing an arbitrary service. Design a first-class unassigned review inbox if no valid category exists. Do not replace the master with a second permission list.

Use Gemini only to propose structured observations from allowed input. Validate against the active catalog, preserve the source text and ask for clarification when uncertain. No language guesses from script alone. Never let generated text remove a safety hold. Before deployment, bind every material intake field to a server-side draft session, prevent bypass by resubmission, add idempotent ticket creation and reject duplicate side effects under retries. Limit endpoint usage, validate media and ensure no sensitive content enters public telemetry.

## G2 · Speech and authorization

Keep optional speech off by default and the server key private. Verify the current speech adapter using synthetic recorded clips when consent and credentials are supplied. Compare Marathi, Hindi, English and mixed speech against the current Gemini path. Test 402, 429, timeout, bad audio, unknown language and silent responses. Keep the transcript editable and separate from translation. Test EXIF removal, upload size and safe object access. Agree contract changes through your own report.

Read #3 and #4 before implementation. Do not merge them automatically. Add missing server authorization tests for owner, unrelated citizen, assigned officer, other department, supervisor and protected reviewer. Enforce scope on queries, events, search, detail, attachments, export, assignment and state changes. Secure identity must precede real data. Retain the demo-only boundary. Use a vetted password library with Argon2id only if a real password store exists. Cookies require secure, HTTP-only, SameSite settings and CSRF handling if adopted. Keep tokens out of logs.

## G3 · Evidence, duplicates, action and appeals

Use pgvector retrieval on authorized cases. Document the local lexical fallback and never label it a semantic benchmark. Filter restricted evidence before ranking, cite IDs and policy reasons, and show that a retrieved closure cannot override present policy. Verify paraphrases across languages, nearby distinct assets, old reports and private incidents. Keep independent IDs and deny silent merges.

Use a transactional outbox with stable keys per case, action and version. Exercise a local mock receiver for route, resolution, dispute and escalation. Record queued, acknowledged, failed, retried and withheld outcomes with timestamps. Handle retries without duplicate assignment or notification. Never send to the directory placeholders. Add an officer correction with a reason and an explicit supervisor appeal that preserves prior history. No automated rejection or legal conclusions.

## G4 · Deadlines and observability

Use configured SLA days, elapsed time, urgency and affected population with explicit evidence. Advisory rank cannot lower protected urgency. Make a single dangerous incident outrank many minor reports. Test 500+ tickets, pagination, concurrent sweep workers, restart, monotonic alerts, a just-before-deadline event and a disputed case. Use only prior outcomes for time-split evaluation. Report sample size, false alarms and missed alerts. Risk is a warning.

Record AI_SYSTEM, timestamp, actual model or rule version, evidence IDs, tool outcome, confidence source and an understandable reason at each step. Use safe request IDs and timing for structured logs and tracing. No content, contact details, precise locations, bearer tokens, raw media or full prompts. Test a separate synthetic trace and check signed-out access only when publication has been authorized.

## G5 · Prove completion before expanding

Run `python docs/organizer/run.py check gpt` and add database integration and concurrent retry tests against a disposable Postgres/pgvector instance. Record offline and live results separately. Repeat all three end-to-end demos with clients. Benchmark p50/p95/error rate with cache on, off and unavailable. Only public directory reads may use the optional Redis cache. Keep policy uncached. Test restore and rollback in disposable infrastructure. Plan worker queues, horizontal scale and the load balancer after measurements. Never migrate hosting in this task.

Before any extra features, report each organizer requirement as verified, partial, failed or untested. A submission needs a README, a safe accessible trace and a 2–5 minute walkthrough. Freeze the demo and preserve failures. Defer self-training until verified officer corrections, a genuinely independent test set and zero safety regressions exist.
