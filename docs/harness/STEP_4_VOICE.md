# Step 4: natural voice

**Goal.** It sounds like a helpful neighbour, not like an office. It starts answering within about 3 seconds.

**May change.** `backend/app/services/chat_*.py`, `sarvam_service.py`, `tts_service.py`, new stored audio,
`citizen-app/` voice parts, tests, `backend/scripts/chat_conversations.py`.

**Rules for words**
- Everyday Marathi, Hindi or English, short sentences. First show that you understood, then one question.
- Never the same sentence twice. No official words. No promise and no date the system does not know.
- Good: "चार दिवस पाणी नाही? खूप त्रास होत असेल. हे कुठल्या भागात आहे?"
- Bad: "कृपया समस्येचे ठिकाण प्रविष्ट करा."

**Failing tests first.** A repeated sentence, an official word, a promise, two questions, a wrong language: each is
replaced. Fixed sentences come from stored audio without a call to Sarvam.

**Check.** `chat_conversations.py` plays 30 made-up conversations against the real models: noise, mixed languages, long
stories, changed minds, jokes, danger, orders to the AI. It measures the time to the first sound.

**Done when.** All 30 end the right way, the reply starts within about 3 seconds for most, and the table is in this file.
