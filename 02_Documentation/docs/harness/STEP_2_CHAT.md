# Step 2: the chat on the server

**Goal.** One address, `POST /api/chat`, takes text, voice, photo or location and gives back one short reply.

**May change.** New `backend/app/routers/chat.py` and `backend/app/services/chat_*.py`, `geo_service.py`, `db.py`,
`schemas.py`, `config.py`, `main.py`, `security.py`, `database/`, tests.

**How it decides**
- The server owns the facts: what, where, since when, photo, danger. A model only words the reply and picks facts out
  of the person's own sentences. A reply that promises, asks two things or uses the wrong language is not shown.
- It asks only for what is missing, one question at a time, at most three. Then it shows one summary.
- Nothing is filed before a clear yes. Sending the same message twice never files twice.
- Place: "Is the problem where you are now?" GPS gives the taluka. Then a landmark. Refused GPS is fine.
- Anonymous and sensitive cases keep only the taluka.
- "What happened to my complaint?" and "fixed" or "not fixed" work in the same chat.
- Danger: 112 is shown at once, and Tele-MANAS 14416 for self-harm. Then a person gets the case.

**Failing tests first.** One for each line above, in three languages where words matter. Also: a stranger cannot read
or continue someone else's chat; a lost connection can continue; an unverified number never shows old complaints.

**Check.** The four checks.

**Done when.** A test files a complaint in Marathi with four messages and follows it to "closed" inside the chat.

**Result (27 December).** 98 chat tests, also on PostgreSQL. `scripts/chat_conversations.py` holds 30 conversations with
the real models: 29 end as expected, the last one goes to an officer. Reply time: middle 0.8 s, 95 % 4.9 s (filing).
