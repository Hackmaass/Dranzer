# Lane B: Dashboard and citizen app

Read [UI_AUDIT.md](UI_AUDIT.md) first; it holds the exact sizes, spacing and colours.

## Organiser requirements first

### B1. Citizen flow, complete in three languages - DONE

> Three steps, every app string in Marathi, Hindi and English. Checked at 360 px in all three. A native speaker should still read the Marathi and Hindi.
- Send `draft_token` on submit (done). If the server changes the category, say so kindly: "We sent this to the Women Support Cell because it may need urgent help."
- Translate every string. Status text, errors and "Citizen Verification & Dispute" are still English.
- Show one step at a time: tell us, check it, sent. Large microphone, 64 px.
**Done when:** a Marathi speaker files a complaint by voice without help and sees no English.

### B2. Voice that never dead-ends - DOING (needs a real phone and keys)

> Timer, 60 s limit, replay, delete with undo and phone-voice fallback checked in a browser with a simulated microphone.
- `VoiceRecorder`: show a timer and level meter, stop at 60 s, let the citizen replay before sending, release the microphone on unmount.
- `TtsPlayButton`: on native, failed speech shows an ElevenLabs error. Fall back to on-device speech with `expo-speech`.
- The web fallback reads the English text in a Marathi voice. Speak the localised text from A2.
**Done when:** tested on a real Android phone in Marathi, Hindi and English, with the network off for playback.

### B3. Officer decision screen - DONE

> Assign, undo and a failed save checked in the browser.
Apply audit fixes 1-5 and 8. A critical case shows why it was held, how long is left and one main action. Explain `SAFETY_SCREEN_HOLD` in plain words in `plainEnglish.ts`.
**Done when:** from login, an officer opens the most urgent case in one click.

### B4. Three demo stories - DOING (needs Supabase, ElevenLabs and Langfuse keys)

> All three passed twice with live Gemini: `backend/scripts/verify_demo_scenarios.py --local`.
Routine, sensitive, and duplicate/likely delay each run start to finish and match the video script. Hide demo controls from the normal view.

## Look and feel

### B5. Green design system - DONE

> Lowest text contrast 5.2:1, control borders 3.5:1.
Put the audit's colours, type and spacing in one token file per app. Replace raw `blue-*` classes. Fix sidebar grouping, the queue filter bar, and layouts at 360, 768, 1280 and 1920 px.
**Done when:** before/after screenshots exist for five screens, and no text pair is below 4.5:1.

### B6. Feels instant - DONE

> Skeletons, optimistic assignment, 8-second undo, reduced motion.
- Skeletons in the shape of the real content, with reserved space so nothing jumps.
- Split pages with `React.lazy` (the bundle is one 579 kB file) and load Leaflet only on the map.
- Debounce search by 250 ms and cancel stale requests. Serve photos as WebP with fixed dimensions.
- Empty states that say what to do next.
- Page transitions of 150-200 ms, off when the user prefers reduced motion.

### B7. Fast for daily users - DONE

> `/ J K Enter A Esc ?`, remembered filters, map loaded only when opened.
- Shortcuts: `/` search, `J`/`K` next and previous, `Enter` open, `A` assign, `?` list. Off while typing. Show hints in tooltips.
- Optimistic updates for assign, notes and filters, rolled back with a clear message on failure.
- Undo for 8 seconds on assign and status changes by **delaying the send**. Never offer undo after a citizen has been notified, and never be optimistic about closing a sensitive case.
- Give every page and case its own URL. Tabs are only in memory today, so refresh and Back lose the officer's place.

## Extras, only after B1-B4

Offline complaint drafts, a public page of anonymous district statistics, large-text mode, a printable case sheet.
