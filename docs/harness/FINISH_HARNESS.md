# Finish Harness: Final Hardening & Handover Checklist

Goal: complete Atharv's remaining work on `harness/build` cleanly and truthfully so Omkar inherits a verified, well-documented repository ready for UI polish, live testing, and APK retry.

## Scope

1. **Audit (done)**
   - Confirm Expo EAS failure reason from `status.expo.dev` (active degraded performance incident, not code).
   - Inspect latest `CI & Deploy` (`52121755638`) warnings for live env keys (`LANGFUSE_*`, `TWILIO_VERIFY_*`, `GOOGLE_MAPS_API_KEY`, `TEST_CONTACTS`, `NOTIFICATION_MODE`).
   - Audit `HANDOFF.md` item #5 (`case_lifecycle.py`, `update_calls.py`, `routers/calls.py`, `security.py`) without touching protected teammate calling code (`dispatch_custom_outreach`, `/api/grievances/voice-gather`, call script).

2. **Backend robustness fixes (TDD: failing tests first)**
   - [x] Cap repeated citizen disputes (`MAX_DISPUTES = 5` in `case_lifecycle.py`), keeping idempotent retry on the exact same dispute reason and surfacing HTTP 409 / clean chat message when exceeded. Changed later: a dispute always reopens the case, and from the fifth on a person is asked to look.
   - [x] Guard `update_calls.py` against missing category, missing `row` after dedupe race, and DB errors when updating post-Twilio status inside the background thread (prevent 500s / unhandled thread errors).
   - [x] Verify existing tests stay green with zero weakened assertions (`tests/test_finish_harness.py`, `tests/test_update_calls.py`, `tests/test_break_work.py`).

3. **Verification**
   - [x] Backend targeted suites green locally (`test_finish_harness.py`, `test_update_calls.py`, `test_break_work.py`); full `pytest -q` runs in `CI & Deploy` on push to `main`.
   - [x] `cd admin-web && npm run build` (`vite build`, 3.97s).
   - [x] `cd citizen-app && npx tsc --noEmit && npm test` (9 listening checks passed).
   - [x] `python -m py_compile start.py` (OK).

4. **Documentation refresh for clean handover**
   - [x] Update `README.md` top & quickstart section to reflect the current chat-first app, `uv run start.py`, and accurate status (removing stale form-first confusion while staying concise).
   - [x] Update `HANDOFF.md` with exact fixes, current Expo/Langfuse/key status, and what remains purely optional or owner-gated.
   - [x] `docs/harness/REQUIREMENTS.md` unchanged (already 21 `works`, 4 `partly`, 0 `missing`).

5. **Ship**
   - [ ] Commit strictly by filename on `harness/build`, push, merge to `main`, push `main`.
   - [ ] Wait for `CI & Deploy` on `main` to go green and verify `/api/health`, dashboard HTTP 200, and citizen app HTTP 200.
   - [ ] Deliver concise final status + ready-to-send handover message for Omkar.

## Explicitly out of scope (do not touch)
- Protected teammate calling code (`dispatch_custom_outreach`, `/api/grievances/voice-gather`, call script).
- Flipping `NOTIFICATION_MODE` to `live` (requires explicit owner yes).
- Citizen videos, new UI redesign, or spamming Expo EAS while `status.expo.dev` reports degraded performance.
- Committing `.env`, secrets, or `backend/scripts/sarvam_first_call.py`.
