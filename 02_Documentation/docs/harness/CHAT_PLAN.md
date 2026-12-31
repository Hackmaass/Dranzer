# Plan: one chat instead of forms, one login per officer

Work on the branch `harness/build`. The rules in [CONTRACT.md](CONTRACT.md) always win over this plan.

## Goal

An old person who only knows Marathi can raise and follow a complaint by talking, typing or sending a photo.
The server works out the type, department, place, priority and duplicates.
Each officer signs in with their own name and password and sees only their own work.
Every point of the organizers' problem statement is met: [REQUIREMENTS.md](REQUIREMENTS.md) holds the list and the proof.

## Best tool for each job (hybrid)

| Job | First choice | If it fails |
|---|---|---|
| Hear speech | Sarvam Saaras | Gemini |
| Danger check | Fixed rules **and** Sarvam Prism, either one is enough | Fixed rules |
| Sort into a type | Sarvam Prism, with "none of these" | Gemini, then an officer |
| Write the next chat reply | Sarvam-105B | Gemini, then stored sentences |
| Choose the question that helps most | Gemini | Sarvam-105B, then the stored questions |
| Speak | Sarvam Bulbul | ElevenLabs (not Marathi), then the phone's own voice |
| Photo, and the officer's explanation | Gemini, with the similar past cases it was given | Fixed text |
| Similar cases (RAG) | Gemini embeddings and pgvector | Word comparison |
| What may be filed, who sees it, deadlines | Fixed server rules and the Category Master | nothing else |

## Progress

Update this list in the same commit as the work. A new session starts at the first open box.

- [x] [Step 1: safer sorting](STEP_1_SORTING.md)
- [x] [Step 2: the chat on the server](STEP_2_CHAT.md)
- [x] [Step 3: the app is only a chat](STEP_3_APP.md)
- [x] [Step 4: natural voice and 40 test conversations](STEP_4_VOICE.md)
- [x] [Step 5: officer logins, simple cases, own dashboards](STEP_5_OFFICERS.md)
- [x] [Step 6: real updates in the app, by phone and by work order email](STEP_6_UPDATES.md)
- [x] [Step 7: finish and show it](STEP_7_FINISH.md) *(7/8 checks green and live on `main` `2837cd5`; Android APK retry pending Expo EAS outage)*
- [x] Final test: 30 new complaints (15 typed, 10 with a photo, 5 spoken, all three languages), repairs, and the table in
  [REQUIREMENTS.md](REQUIREMENTS.md)
- [x] `HANDOFF.md` in the main folder for Omkar, who takes over the development

**Order (owner, 27 December, evening).** First what the organizers require, then the extras (calls, Gmail and WhatsApp buttons).
Skip videos from citizens, new features and extra design work. An extra that blocks is left out and written into `HANDOFF.md`.

## How to work

1. Read the step file. Write its failing tests first and see them fail.
2. Build it. Run the four checks from CONTRACT.md at the same time. All must pass.
3. Commit by file name, never `git add .`. After steps 4 and 7, when every check passes, the owner allows (27 December):
   push, merge into `main`, publish the browser version of the app, and file up to 3 complaints marked TEST on the live
   site. Everything else still needs a yes first: real messages, calls, spending money, other changes on the server.
4. Never open or print a key. Made-up people only. Do not change the friend's calling code
   (`dispatch_custom_outreach`, `/api/grievances/voice-gather`, the call script).
5. Build basic app and dashboard screens in the current style. The friend improves the design later.

## Sarvam credit used for tests

Limit since 27 December, evening: at most 10 more credits for all tests and voice clips together (the first limit was Rs 50).
When they are used up, go on without Sarvam and write down what was not tested.

| Date | Test | Rs |
|---|---|---|
| 27 Dec | Before the plan: sorting, officer text, speech | about 3 |
| 27 Dec | Step 1: choosing the questions for Prism, then the check with 163 complaints | about 4 |
| 27 Dec | Step 2: choosing questions and writers, then 2 x 30 conversations | about 3 |
| 27 Dec | Step 3: 12 journeys in a browser with real speech, photo and text | about 4 |
| 27 Dec | Step 4: choosing the voices, 2 x 2 x 40 conversations, office questions, journeys | about 14 |
| 27 Dec | Step 4: 151 stored voice clips | about 12 |
| | **Together, before the new limit** | **about 40** |
