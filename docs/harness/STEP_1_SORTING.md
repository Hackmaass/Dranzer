# Step 1: safer sorting

**Goal.** Danger is found first. Clear complaints go straight to the right department. Unclear ones reach a person.

**May change.** `backend/app/services/` (`routing_service`, `gemini_service`, `sarvam_service`, `ai_client`,
`information_service`, `follow_up`, new files), `backend/app/agents/`, `backend/app/routers/grievances.py`,
`backend/app/db.py`, `backend/app/schemas.py`, `backend/app/config.py`, `database/`, tests.

**Failing tests first**
1. Danger is checked on its own, with its own time limit. It still works when the sorter is slow or down.
2. Sarvam Prism sorts. "None of these" goes to an officer.
3. Sarvam fails: Gemini sorts. Both fail: the complaint is saved and waits for an officer.
4. A joke is filed when the person confirms it. It only carries the suggestion "Not a complaint?".
5. The five weak points:
   - Clear everyday sentences no longer wait ("तीन दिवसांपासून पाणी नाही", "The light on our road is off").
   - Without any AI the rules find the sensitive sentences they missed.
   - Made-up words from a silent recording lead to "We could not hear you", not to a case.
   - Marathi and Hindi answers contain no English type or department names.
   - Orders to the AI removed by the draft still send the case to an officer.

**Check.** The four checks, then `backend/scripts/measure_sorting.py` once with real Sarvam (about Rs 1).

**Done when.** The tests pass and the script shows at least 95 of 100 ordinary and all 20 sensitive sentences right.

**Result (27 December).** Real Sarvam and Gemini, 163 made-up complaints: 100 of 100 ordinary, 40 of 40 dangerous,
9 of 9 jokes and 4 of 4 questions right. 192 of 194 ordinary sentences are sure enough to go straight to a department.
The questions were chosen with these sentences, so new wording will do a little worse.
Limit to remember: Sarvam answers 120 Prism questions a minute for the whole account. When it is full, Gemini sorts.
