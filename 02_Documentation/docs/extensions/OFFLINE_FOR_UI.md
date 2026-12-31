# Offline outbox for the citizen UI

The citizen app has its own outbox now: `01_Source_Code/Frontend/citizen-app/src/chat/outbox.ts` (Android) and `outbox.web.ts` (browser, encrypted). This page is about `01_Source_Code/Other_Files/extension-console/outbox.js`, which the console uses.

1. Copy `01_Source_Code/Other_Files/extension-console/outbox.js` into `01_Source_Code/Frontend/citizen-app` as-is (zero imports, works with `<script>` or `import`).
2. Create one instance: `const outbox = TakrarsathiOutbox.createOutbox({ getAuthHeaders: () => ({ Authorization: "Bearer " + token }) });`.
3. Before calling `/api/chat` (or submitting a complaint), call `await outbox.enqueue({ message_id, url, method: "POST", body })` with a stable `message_id`.
4. Call `await outbox.flush()` right away and wire `outbox.attachOnlineListener()` so queued items send in FIFO order when the connection returns.
5. Do not change `message_id` on retry: the server answers each ID once, so a lost response never creates a second case.
6. Two tabs are safe: `flush()` uses Web Locks plus an IndexedDB claim lease so both tabs never send the head item together.
7. If the page closes mid-send, the item stays in IndexedDB (`takrarsathi-outbox`, store `items`) and sends on reopen.
8. **After sending (2xx):** `outbox.js` deletes the item automatically so private complaint text is not kept on the device.
9. **At logout:** always call `await outbox.clear()` (and `outbox.detachOnlineListener()`) to wipe every unsent private draft and counter.
10. Show the user a plain offline note ("Saved on this phone, waiting to send") while `outbox.list()` is non-empty.
11. A report that the server refuses for good (400, 413, 422) stays in `outbox.list()` with `refused: true`, and the next ones go on. Show it, let the user correct it, then `outbox.remove(message_id)`.
12. For `POST /api/grievances` the ID goes into the header `Idempotency-Key`; for `/api/chat` it is `message_id` in the body.
