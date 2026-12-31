# Takrarsathi · what a judge should be able to see

Review date 26 December 2026. The comparison starts at main commit `b6fd0e3`. This branch is a prototype under review. No AWS or hosting changes.

## The problem in everyday words

When a person reports a broken water pipe, the difficult part often starts after they get a reference number. Who owns the repair? Has somebody accepted it? What if the report goes to the wrong office? Who notices if the deadline is tomorrow? What if the citizen returns and says the leak is still there?

Takrarsathi should do what a careful grievance officer would do. Listen in the citizen's language, show what was understood, identify who can help, record an action, watch the deadline and keep a route back to a person. Assignment is a step toward a repair. Calling it resolved at that point breaks trust.

[HackFusion's brief](https://hackfusion.in/problem-statement) allows a college or district. [The supplied notes](../../../01_Source_Code/Other_Files/data/README_dataset_notes.txt) describe Nanded as an illustrative district. The challenge does not require all of Maharashtra. Demonstrate the 16 sample talukas, 30 service rows and 20 directory entries. Keep local aliases, jurisdiction, permitted services, assignees and deadlines configurable. For another district, replace a reviewed directory and geographic definitions. Do not tell a citizen in another district that their case reached a Nanded office.

## Evidence from the current project

| Organizer need | What exists on main | How this branch changes it and what remains |
|---|---|---|
| Understand and confirm | Expo Android/web recording, typed input, language selector, evidence picker, editable transcript and confirmation. Gemini handles several tasks in one request. | Backend separates optional speech transcription from filing. Confirmation now defaults to false. The client still needs wiring, location defaults removed and a real-device test. |
| Enforce policy | The five-step LangGraph flow uses the category table. The submitted category and confidence could control the decision. | Checks text again, considers earlier protected signals, validates the destination, and allows automatic completion only for a narrow answer the citizen accepts. Legacy submissions can omit a draft token. Add server-side draft sessions and assisted intake for unknowns. |
| Use memory | Historical lookup via PostgreSQL/pgvector when configured, with an offline text fallback. | Excludes restricted cases from shared evidence. Check live multilingual retrieval and show why a precedent is useful. The 800-row replay deliberately excludes historical retrieval. |
| Group duplicates | A proposed group can link tickets without removing IDs. Officer confirmation and dismissal exist. | Closer category and locality checks. Test different gates or landmarks in the same locality, concurrency and cross-language paraphrases. A common locality alone is weak evidence. |
| Warn early | Deadline calculation, historical category delays, a periodic check, admin alert views and live events. | Sweeper can reach beyond 500 rows and the queue ranks active critical cases before limiting results. The risk estimate is advisory. Explicit affected-population evidence and acknowledged supervisor escalation remain open. |
| Act and allow redress | Assignment, simulated work orders, notification outbox, confirm/dispute, event stream and audit chain. | Physical repairs stay open. Only the filing citizen can confirm a resolution. Disputes reopen the same ID and escalate. A mock action is allowed. Show a receipt and prove retry safety for every transition. |
| Explain and protect | Officer dashboard has queue, dossier, maps, history, outreach, analytics and audits. Demo citizen identity and an officer passcode exist. | Restricted cases skip external traces and auto-public traces are off by default. Validate a separate synthetic-only judge trace. Department authorization, private attachment access and verified identity must be tested before real use. Review #3 and #4 separately. |

## What the numbers mean

Same local FastAPI test client, synthetic setup, no cloud keys, no database server and no historical retrieval. Each trial sent text and broad location to draft creation, then used the draft to submit a new ticket. The evaluator checked labels afterward. This measures performance on supplied wording available during development. No private judging test was available.

| Check | Main | This branch |
|---|---:|---:|
| Correct category | 640 / 800 | 800 / 800 |
| Correct department | 649 / 800 | 800 / 800 |
| Correct default officer | 649 / 800 | 800 / 800 |
| Correct category deadline in days | 640 / 800 | 800 / 800 |
| Immediately marked resolved on intake | 382 | 0 |
| Automatic closures among 127 protected rows on this replay | 0 | 0 |

The zero in the last row is specific to the supplied inputs. The risk appears when a harmless category accompanies dangerous words. The new API tests include stalking under parks, a fallen power line under roads, and a private health report under clinic facilities. No automatic closure or shared duplicate lookup is permitted in those checks.

[Separate wording probe](../../../01_Source_Code/Backend/evals/field_phrasing.csv) uses 8 examples each in Marathi, Hindi, English and mixed language. On the first run 27/32 categories and 28/32 departments matched. One disclosure of medical records went to the right health department under the wrong privacy treatment. After correcting that safety rule, 28/32 categories and departments match. Four require clarification. All eight protected examples now trigger a hold. This set has become a regression check. Ask other speakers to create a new sealed set before the demo. Correction of 31 December 2026: this probe called `draft_review.review_route`, which no route of the app uses. The live word rules matched 27/32 and missed two of the eight protected examples when no AI answers. They now match 29/32 with none missed, and the probe reads the live rules.

The revised deadline evaluation uses the latest fifth of submission dates by row count and only outcomes already known at submission. On 109 later resolved rows the risk score achieved 0.647 ROC-AUC, a modest ability to rank late cases. This is not a percentage of cases fixed. Open cases are excluded. Rely on deterministic pre-deadline checks as a safety net. Eight offline duplicate pairs are too small to prove quality.

## What to show in the final video

1. **Routine information request, 40 seconds.** The citizen asks “Which department handles potholes?” The demo directory supplies Public Works. Show the answer, explicit acceptance, automatic resolution and the option to dispute. The server accepts a narrowly worded directory query. A repair request must stay open. This is a proposed routine-service interpretation. The brief does not prescribe this particular example.
2. **Sensitive case, 60 seconds.** A Marathi speaker describes being followed near a park. Check the transcript and broad location. Show the protected review queue, restricted details, no external notification, a clear policy reason and a named duty role. Keep the raw complaint out of public traces.
3. **Shared incident and early warning, 80 seconds.** Two residents report a pipeline leak at the same location. Show two IDs, a suggested cluster, supporting evidence, an open mock work order and a warning before the deadline. Have an officer propose a fix. The citizen disputes it and sees the same case reopen. Show a sanitized action history.

The official rubric gives 20% each to problem understanding and working implementation, 15% each to useful innovation and feasibility, and 10% each to security, accessibility and traceability/demo. The deliverables include an explanatory GitHub README, an accessible live trace link and a 2–5 minute video. Keep contacts simulated. Public traces must use a separately reviewed synthetic project.

## What to do about speech

The main branch can return a silent WAV when synthesis fails. Its default [Eleven Multilingual v2](https://elevenlabs.io/docs/overview/models/) does not list Marathi. The web fallback can speak with the browser. The native fallback currently shows text. The old offline draft test passes fake bytes and cannot establish recognition quality.

Try [Saaras v4](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) for short mixed-language speech and [Bulbul v4 Flash](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul) for a short localized read-back. Compare using the same recordings. [Sarvam pricing](https://docs.sarvam.ai/api/getting-started/pricing) describes introductory credits for verified users. Leave cloud services off when budget or consent is unavailable. Prefer [on-device Android recognition](https://developer.android.com/reference/android/speech/SpeechRecognizer) when installed and [Expo Speech](https://docs.expo.dev/versions/latest/sdk/speech/) for a supported voice. Always allow typing and correction.

Make 24 consented fictional clips, six per language group, with several speakers, background noise and place names. Include negations, a number and danger words. Count action-changing errors, exact place retention, re-records, successful read-back, intelligibility and p95 waiting time. Require confirmation for every draft. A clinician's name or private complaint has no place in a public demo trace.

## Go / no-go

Proceed with a synthetic pilot when the three flows work from actual clients, the officer can see why each action happened, a missing service fails safely, real audio is understandable and the demonstration link works signed out. The current branch still needs client integration. A production pilot additionally needs verified identity, department-scoped authorization, encrypted private storage, tested recovery, transparent correction and escalation ownership and approved government data.
