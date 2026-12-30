# Complaints by WhatsApp, SMS, phone call and email

Each message is one turn of the same chat as in the app. The same questions are asked and nothing is filed without a clear
yes. Buttons become a numbered list. Code: `backend/app/extensions/channels/` and `whatsapp/`.

| Way in | Who is it | Needs |
|---|---|---|
| WhatsApp | The account of that number, the same as in the app | `WHATSAPP_GATEWAY_SECRET` and the gateway running |
| SMS | The account of that number | Twilio keys, `PUBLIC_BASE_URL`, `NOTIFICATION_MODE=live`, the number in `TEST_CONTACTS` |
| Phone call | Unchecked, new for each call: a caller's number can be faked | Twilio keys, `PUBLIC_BASE_URL` |
| Email | Unchecked, one for each address | Gmail keys, `EMAIL_INTAKE_TO`, `NOTIFICATION_MODE=live` |

News about a case goes back the way the person last wrote. This needs `NOTIFICATION_MODE=live`, and for phones the number in
`TEST_CONTACTS`. News of a private case is not sent; the person can ask for it.

## WhatsApp (Baileys)

Needs Node 22.13 or later. The gateway runs on any computer that stays on. Only one may run for each number.

1. Put the same `WHATSAPP_GATEWAY_SECRET` on the server and in `whatsapp/.env` (copy `whatsapp/.env.example`).
2. Name in `WHATSAPP_ONLY` who is answered: numbers, or names exactly as saved on the linked phone. Without it the gateway does not start.
3. In `whatsapp/`: `npm ci --ignore-scripts`, then `npm start`.
4. On the phone: WhatsApp, Linked devices, Link a device, scan the code. Without a second screen:
   `npm start -- --code 91XXXXXXXXXX` shows a code to type.

Text, voice messages, photos and locations are read. Groups, status updates, channels and your own messages are not. On linking,
WhatsApp also hands over recent chats and the address book. The gateway keeps only the numbers of the people in `WHATSAPP_ONLY`.

- **Baileys is not an official WhatsApp service.** WhatsApp can block a number that uses it. Use a spare number.
- **With `WHATSAPP_ONLY=everyone` on a private number, every person who writes gets the computer's answer**, friends too, and their words are stored on the
  server and sent to the AI services. List the people instead.
- The folder `whatsapp/login` opens the WhatsApp account. Never share it. To unlink: remove the device on the phone, delete the folder.

## SMS and calls (Twilio)

In `backend/`, with the keys in `.env`: `uv run python scripts/connect_twilio.py` shows where the number points now. With `--yes` it
points it to this server. A trial account reaches only numbers that were verified at Twilio.

## Email (Gmail)

`EMAIL_INTAKE_TO` is the address that citizens write to. With `name+takrar@gmail.com` the mail lands in the inbox of
`name@gmail.com` and other mail is left closed. Reading begins with the first mail after the start. Nothing is marked or deleted.
Newsletters, automatic answers and mail that fails the sender check (DMARC) get no answer.
