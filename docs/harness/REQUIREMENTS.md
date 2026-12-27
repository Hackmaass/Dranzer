# What the organizers ask for, and our proof

Source: https://hackfusion.in/problem-statement (read again on 27 December). Fill in "State" and "Proof" when a step is
done. State is only `works`, `partly` or `missing`. Proof is a test, a picture, a live case or a trace, never a feeling.

| # | Requirement | Step | State | Proof |
|---|---|---|---|---|
| 1 | Text and voice in Marathi, Hindi and English, also messy everyday speech | 2, 3, 4 | | |
| 2 | A structured draft: category, description, place, urgency, missing details | 2, 5 | | |
| 3 | The citizen confirms before anything is filed | 2 | | |
| 4 | Category Master is the only truth for department, deadline and flags | 1 | | |
| 5 | Sensitive and identity-hiding cases stay with a human, never closed by the AI | 1, 2 | | |
| 6 | A confidence limit decides between automatic work and a human | 1 | | |
| 7 | Similar past cases from a vector store, shown as support, not as the decision | 1, 5 | | |
| 8 | Duplicates grouped by meaning, place and time. Every case keeps its number and gets its own updates | 2, 5 | | |
| 9 | Late and returning cases are found early, with an alert before the deadline | 5 | | |
| 10 | Real actions: case saved, department set, webhook or work order, status message | 2, 6 | | |
| 11 | Work order or alert when a case is routed, resolved or escalated | 5, 6 | | |
| 12 | Every AI action logged as `AI_SYSTEM` with model, confidence, time and reason | 5 | | |
| 13 | Live trace of the agents, public link, no personal data in it | 5, 7 | | |
| 14 | Citizen chat to file and to follow a complaint | 2, 3 | | |
| 15 | Officer list: AI summary, mood, confidence, reason, duplicate groups, late alerts | 5 | | |
| 16 | Citizen confirms or disputes a solution. A dispute opens the case again | 2 | | |
| 17 | Extra: email or WhatsApp updates | 6 | | |
| 18 | Extra: map of problem areas | 5 | | |
| 19 | Extra: photo before and after | 5 | | |
| 20 | The AI never rejects, blames or closes a sensitive case | 1, 2 | | |
| 21 | Priority from severity, urgency and people affected, not from the number of reports | 1 | | |
| 22 | Every decision explained: confidence, past cases, exact rule | 5 | | |
| 23 | AI text is never shown as a fact: "AI suggestion, not verified" | 5 | | |
| 24 | README with the mock APIs and the architecture | 7 | | |
| 25 | Demo of 2 to 5 minutes: one auto-resolved, one sensitive with a human, one duplicate or late case | 5, 7 | | |

The auto-resolved case: a simple question that the official list answers. The chat answers it, asks whether to save it, and
saves it as `Auto-Resolved` only after a clear yes. The citizen can still say that the answer did not help.
