# Step 6: updates

**Goal.** The citizen sees every step in the chat. WhatsApp is ready but simulated.

**May change.** `backend/app/services/notification_service.py` (not the calling code), new
`services/whatsapp_gateway.py`, `chat_*.py`, `config.py`, `docker-compose.yml`, `citizen-app/`, tests, docs.

**What it does**
- Every change appears in the chat in simple words. After "Resolved": "Is it really fixed?"
- Messages exist in three languages. WhatsApp goes through the Cloud API or a plain HTTP gateway (for example WAHA).
  `NOTIFICATION_MODE=mock` stays.
- An officer can ask for one missing detail. The question appears in the citizen's chat.
- What the friend's calling code would need is written down, not changed.

**Failing tests first.** Mock mode never sends. Live mode with the gateway sends the right request once. Protected cases
and unverified numbers never get a message. The chat shows each update once.

**Done when.** The tests pass and the note for the calling code exists.
