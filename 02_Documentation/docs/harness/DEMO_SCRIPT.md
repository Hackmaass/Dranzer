# Demo script, 4 minutes

Three complaints show the whole idea: a routine one that goes to the department by itself, a sensitive one that waits
for a person, and a second report of the same problem.

## Before recording

1. Open the citizen app (https://nivaran-nanded.vercel.app) on a phone, language मराठी, **Continue without a number**.
2. Open the officer dashboard (https://nivaran-command-centre.vercel.app) on a laptop and sign in as `collector`.
3. Have one photo of a broken road or a garbage heap on the phone. Use no real person, house number or vehicle number.
4. A few minutes before, file **"CIDCO वॉटर टाकीजवळ पाण्याची पाइप फुटली आहे"** once. The duplicate scene reports it again.

## The script

| Time | On screen | Say |
|---|---|---|
| 0:00 | The app's first screen | "People do not know which office owns a problem, and complaints go late before anyone sees. In Takrarsathi you only talk." |
| 0:20 | **Routine.** Tap the microphone and say: "आमच्या गल्लीत चार दिवस झाले पाणी नाही." | "Marathi, Hindi or English. Text, voice or photo. No forms." |
| 0:40 | Answer its questions, for example **सर्व घरांना**, **हो, इथेच आहे**, then type **गणेश मंदिराजवळ**. The card appears. | "It asks only what is missing, at most three questions. Then it shows what it understood. Nothing is filed yet." |
| 1:05 | Tap **हो, नोंदवा**. The complaint number and the department appear. | "Water supply, five days. The official list decides the department and the deadline, not the AI." |
| 1:20 | Dashboard: open the new case. **In short**, **How the AI agents worked**, **Rule and trace**, then the public trace link. | "The officer reads it in ten seconds. Every AI step is logged with its model and confidence. This trace opens without a login and holds no personal data." |
| 2:00 | **Sensitive.** In the app, say: "शेजारच्या घरात एका लहान पोराला कामाला ठेवलंय, त्याला मारतात." | "A child in danger. The app shows 112 at once, hides the person's name, and asks before it tells an officer." |
| 2:25 | Tap **हो, इथेच आहे**, then **हो, कळवा**. Dashboard: the case is **Waiting for you**, identity protected, no map link. | "The AI may never close or reject this. A person decides. The message is kept private." |
| 2:50 | **Duplicate.** From another phone or a private window, say: "सिडको टाकीजवळ पाईपमधून पाणी गळतंय." | "Somebody else reports the same problem." |
| 3:10 | Dashboard: **Similar reports**. Both numbers are linked; neither is deleted. | "Linked, never merged. Each keeps its number and its updates. One work order can be enough." |
| 3:30 | Dashboard: mark a case Resolved with a note. App: **खरंच झालं का?** Tap **नाही**. | "Only the citizen closes a case. Say it is not fixed and the same case opens again." |
| 3:50 | **Delays** page, then the list. | "Late cases are found early and the district head sees them." |

## Extra scenes for the stage: "Departments say fixed. Takrarsathi checks."

These run on the laptop with `uv run start.py`, not on the live server. Sign in as `collector`.

| Time | On screen | Say |
|---|---|---|
| 0:00 | **Department drill**. Ask a judge for a department's reply and type it into "Try to fool it". Start 40 complaints. | "Forty repairs are reported now. Some were never done. The agent does not know which." |
| 0:20 | The tiles change by themselves. Open a yellow one. | "This report says nothing about the work, so the citizen is not told that it is fixed. The department must show proof." |
| 0:40 | The score. | "If the department's word were enough, these would be closed without a repair. With us: none. Some only the citizen could catch, and that is why only they can close." |
| 1:00 | **Check it yourself**. A judge photographs the seal. Change any line on the copy. | "It finds the exact line. Type in your seal at the end of the day: it is still there." |
| 1:30 | Move the limit of the rule. | "The AI suggests, the rules decide. However low the limit is, protected cases still wait for a person." |

Say it honestly: in the drill the citizens always answer truthfully, and the numbers differ in each run.

## What to say honestly if asked

- Calls and e-mail are built but switched off on this server (mock mode), and every screen says so. Only the login code by SMS is real.
- Department contacts and the 800 past cases are the organisers' made-up data.
- Speech was tested with computer-made voices, not yet with real people.
