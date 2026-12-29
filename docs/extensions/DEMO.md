# Demo in 5 minutes: extensions 1 to 7

It needs no key and no internet. All cases are made up and stay in the memory of this computer.

## Before the judges come
1. In a terminal, in the project folder: `uv run start.py`. Wait until it says that all parts run.
2. Open `http://localhost:8000/extension-console/`. Sign in: `collector`, password `nivaran-on-this-computer`.
3. Safety net, about 10 seconds, needs no browser. It must end with `6 of 6 demo checks passed.`

       cd backend
       uv run python scripts/extension_demo.py

Each tab has one button, **Run the demo check**. It works on the real server, writes each step with ✓ or ✗, and shows the case below. It can
be run again at any time: each run files new cases. Before the next rehearsal press "Reset clock".

## The story

| Time | Tab | Click | Say while it runs |
|---|---|---|---|
| 0:00 | Extension 1 | **[The teammate shows it here]** | One open case, a new rule: new department, new deadline, new question, same number. |
| 0:45 | 2 Security | Run the demo check | "Somebody reports a leak and also asks for administrator access. The leak goes to the water department. The request gives no right, and it is in the log, without the person's words." |
| 1:25 | 3 Dependencies | Run the demo check | "One burst pipe, three departments. The road waits for the pipe, the light does not. The light goes A to B to A: the transfers stop and the senior officer has it. The case cannot be resolved before all is done." |
| 2:15 | 4 Photo proof | Run the demo check | "Left a plausible repair. Right somebody sent a cut copy of the old photo. We say what matched, what looks wrong and what nobody knows. We never say that somebody cheated: a person decides." |
| 2:55 | 5 Silence & offline | Run the demo check | "The connection breaks after sending. Sent again: one case, one number. Then the citizen never answers: two reminders, and after 33 days it is still not closed. Silence is no yes." |
| 3:40 | 6 Hotspots | Run the demo check | "Five reports in one week are one leak. Three leaks, each repaired, months apart: that is a pattern. We name cases, dates, a possible cause and what speaks against it. An officer decides about an inspection." |
| 4:20 | 7 Escalation | Run the demo check | "The citizen says no: the supervisor gets it. The supervisor misses the deadline: the senior officer gets it. One number, the old deadlines stay." |

## If somebody asks for more
- **5, by hand:** tick "Simulate offline", "Queue complaint", "Send queued now". Reload the page: the report is still there. Untick and send again.
- **6:** press "Plan an inspection" at one of the places from the past cases.
- **7:** at the top, press "+1 day" and load the timeline again: the last level is missed, and the case "needs a person".

## If something goes wrong
- A ✗ or no answer: run the script from "Before the judges come", and show its six lines.
- "Preview example" shows a prepared answer. It is marked "Example, not live". Say so.
- "Session expired": sign out and sign in again.
