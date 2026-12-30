# Harness: finish everything

Base: `main` at `296c1aa`. All work stays on this computer: commit on local `main`, never push (a push deploys).
Run the prompts in order. Each ends with its tests, a commit and a tick. The look of the apps does not change.

Rules for every prompt:
- A failing test first. Never weaken a test or a safety rule.
- AI proposes; fixed rules and signed-in officers decide. Protected cases: no words, names or numbers leave the system.
- Nothing is sent to a real person unless the owner sets `NOTIFICATION_MODE=live` and the keys. The calls code stays as it is.
- Never print or copy a key. Works without any key.

## Prompts

- [ ] **U1 Sign in by role.** On this computer the officer page offers every role, department and taluka with one click and no
  password. The server refuses this when it is not a development server with its data in memory.
- [ ] **U2 The Android app.** Run the real app on an Android emulator. A person must see at once where to begin: language, "continue
  without a number", name and number. Then walk through: sign in, file a complaint, my complaints, log out. Fix what cannot be reached.
- [ ] **U3 Alerts that arrive (requirement 9).** A late or escalated case goes to the phone and mail of the person who has it now, once
  for each step. Measure the delay risk again and give it the best honest score that the data allow.
- [ ] **U4 Work orders for each step (requirement 11).** Routed, resolved and escalated each send a signed order to the department. On this
  computer a mock department receives them over HTTP, so nothing is only "simulated".
- [ ] **U5 Updates by WhatsApp, SMS and mail (requirement 17).** Each change of status goes out by itself, in the language of the citizen, only
  to a checked number, never for a protected case.
- [ ] **U6 What Omkar left open.** Go through "What is open" in `HANDOFF.md` and finish what needs no key and no person.
- [ ] **U7 Demo video (requirement 25).** A script that records the three scenes in a real browser and makes one video of 2 to 5 minutes.
- [ ] **U8 Test everything.** All tests in memory and on PostgreSQL, 7 of 7 demo checks, both browser journeys, the Android walk. Then update
  `REQUIREMENTS.md`, `HANDOFF.md` and this file with what works, what does not, and what only the owner can give.
