# Step 3: the app is only a chat

**Goal.** No forms. Language, name, number (or "Continue without number"), then one chat screen.

**May change.** `citizen-app/`, `backend/app/main.py` and `otp_service.py` for the start, tests.

**What it does**
- Big microphone, text box and photo button below. "My complaints" on top.
- A code is asked only when the server can send one. An unverified number never opens old complaints.
- Silent by default. "Talk with me" turns the voice on, one tap stops it. Each message has a small Listen button.
- Lost internet: the message stays, is sent again by itself and never files twice.

**Failing tests first.** Server: start without Twilio, with Twilio, and a second person using the same number.
App: a browser test at phone size, 360 x 800, in three languages.

**Check.** The four checks and the browser test with a local server.

**Done when.** The browser test files, follows and closes one complaint in each language, and the old form is gone.
