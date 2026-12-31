# Harness: finish (Opus, after both merges)

**Starter prompt:** Read `CONTRACT.md` and this file in `docs/extensions/`. Run F1 to F5 in order. After each: tests, commit, push
`extensions`, tick the list in `progress/opus.md`. If ticks exist, continue at the first open one. Never touch `main`, `admin-web` or `citizen-app`.

## F1. Real photos (extension 4)
- Missing time or place asks for more evidence and does not hold the case. A copy, a cut, another place, a photo from before the complaint or an unclear
  photo holds it for a supervisor. **All old tests stay as they are and pass.**
- Read time and place from the photo of an officer or a department before they are removed. Never for a citizen. Use them once, then delete them.
- A supervisor's "accept" lets the case go on; "reject" and "request more" hold it. A desk cannot accept its own doubtful photo.

## F2. Silence (extension 5)
Fix with a failing test first: a citizen can overwrite the draft of another; reminders go on for a closed case; no reminders after a second repair; an
answer can be lost when a reminder is sent at the same moment; answers of a finished draft stay saved; any officer role may ask.

## F3. Break it (A3 of Astra)
`01_Source_Code/Other_Files/tests/extensions/test_attack.py`: the same dispute twice at once, a restart in the middle, clock jumps, a circle of three, a late dispute, an officer
without the right. Repair what it finds.

## F4. Six checks that anybody can see
- `scripts/extension_demo.py`: all six, on the real parts.
- Console: one button "Run the demo check" in each tab, with real answers of the server. The offline check sends a real complaint, loses the
  answer after the server saved it, and sends again: one case.
- Walk through it in a real browser on a fresh start, at laptop and phone size. Correct `DEMO.md`.

## F5. Finish
All tests in memory and on PostgreSQL, `PROGRESS.md`, `API.md`, and the text of the pull request to `main`. **Not merged. Ask first.**
