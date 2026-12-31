# Step 6: real updates in the app, by phone and by work order email

The owner replaced the first version of this step on 27 December 2026.

**Goal.** Every update to a citizen is real. If sending fails, the case shows "not sent", never "sent".

**What it does**
- **Chat.** Every change appears in the chat in simple words. After "Resolved": "Is it really fixed?"
- **Email, only for work orders to departments.** Sent through Gmail (`GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`) to the address in
  `WORK_ORDER_EMAIL_TO`. Citizens get no email, and the chat does not offer or check one.
- **WhatsApp is only a button for officers** (built in step 5). Meta's Cloud API is not used: no WhatsApp keys, no templates, no
  incoming WhatsApp messages. The server itself never sends one, and no list says that it did.
- **Outgoing update calls.** Twilio calls and Sarvam speaks. The call says that it is a computer voice, gives the update, then
  asks "Is it really fixed?" or for one missing detail. The person speaks or presses 1 or 2. The answer is saved on the case.
  "Not fixed" reopens it.
- **Language.** Calls use the language that the citizen chose in the app, like the WhatsApp message of step 5. If it is not known: Marathi.
  Only fixed sentences in that language are read, never the officer's English note.
- **Incoming calls belong to the friend.** There a citizen calls a number and registers a complaint. The two stay separate.
  A short note tells the friend how their call can use our chat.

**Safety**
- Only checked numbers. Never for sensitive complaints or hidden identities. Never twice for the same update.
- In the first live phase only the people in `TEST_CONTACTS` are contacted.
- `NOTIFICATION_MODE=mock` stays until the owner types yes.
- The friend's calling code stays as it is (`dispatch_custom_outreach`, `/api/grievances/voice-gather`, the call script).
  What it still needs is written down.

**Deployment.** The deployment copies every key from the GitHub secrets to the server. No value is ever printed.

**Failing tests first.** Mock mode never sends. A refused or unanswered send shows "not sent" or "not sure", never "sent".
An unchecked number, a sensitive case, a hidden identity and a person outside `TEST_CONTACTS` never get anything. The same
update goes out once. Without a known language the words are Marathi. The officer's note is never read out. A forged Twilio
request is refused. "Not fixed" by phone reopens the case.

**Done when.** The tests pass, complaints by text, photo and voice in three languages can be followed to closing, and the
owner has the list of names and the note for the friend.
