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

## Results, 27 December

**The question: chosen by the AI, or from the fixed list?** 40 made-up conversations, each played both ways with the real
models. The person answers whatever is asked. A second model compares the pairs without knowing which is which.

| | AI chooses | Fixed list |
|---|---|---|
| Ended as expected | 40 of 40 | 40 of 40 |
| Better conversation | 13 | 4 (same: 3) |
| Reply time, typed: middle, 95 % | 0.6 s, 2.2 s | 0.6 s, 2.9 s |

The AI asked a question of its own 21 times. 20 were useful, all 21 were easy to answer, 1 asked for something already
told. The AI way stays. `python scripts/chat_conversations.py --compare` repeats the test.

**Voice.** Time from the end of the recording until the sound is ready, on this computer with the real services:

| Turn | Seconds |
|---|---|
| Usual answers, Marathi and Hindi | 0.5 to 1.5 |
| "Yes, register it" | 0.7 |
| Very first turn after a start | 4 to 5 |

- 151 stored clips (3.7 MB) in `data/voice/`. `python scripts/store_voice.py` makes missing ones after a change of words.
- 12 clips were heard back by the speech model, word for word. Help numbers are read digit by digit: "1 1 2".
- When an answer takes longer than 2.5 seconds, "Talk with me" says "One moment, please".
- With a weak connection (many timeouts) all nine test conversations still ended correctly, but a talk took 2 minutes.

**Found and fixed here**
- "।" at the end of spoken Hindi counted as a letter. "हाँ।", "नांदेड़।" and, worse, "…मेरा पति।" were missed by the word rules.
- A "yes" could wait 20 seconds for the search numbers of Gemini. Now at most about 5, and they are filled in later.
- When Gemini was away, made-up search numbers were stored as if they were real.

**Only the owner can judge** whether the voice sounds natural. No test can.
