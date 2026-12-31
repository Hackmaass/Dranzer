# Complaints by WhatsApp, SMS, phone call and email

Each message is one turn of the same chat as in the app. The same questions are asked and nothing is filed without a clear
yes. Buttons become a numbered list. Code: `01_Source_Code/Backend/app/extensions/channels/` and `01_Source_Code/Other_Files/whatsapp/`.

| Way in | Who is it | Needs |
|---|---|---|
| WhatsApp | The account of that number, the same as in the app | `WHATSAPP_GATEWAY_SECRET` and the gateway running |
| SMS | The account of that number | textbee keys, or Twilio keys and `PUBLIC_BASE_URL`; `NOTIFICATION_MODE=live`, the number in `TEST_CONTACTS` |
| "Call me" on WhatsApp | The same account: we dial the number that WhatsApp vouches for | Twilio keys, `PUBLIC_BASE_URL`, `NOTIFICATION_MODE=live`, the number in `TEST_CONTACTS` |
| Phone call to our number | Unchecked, new for each call: a caller's number can be faked | Twilio keys, `PUBLIC_BASE_URL` |
| Email | Unchecked, one for each address | Gmail keys, `EMAIL_INTAKE_TO`, `NOTIFICATION_MODE=live` |

News about a case goes back the way the person last wrote. This needs `NOTIFICATION_MODE=live`, and for phones the number in
`TEST_CONTACTS`. News of a private case is not sent; the person can ask for it.

## WhatsApp (Baileys)

Needs Node 22.13 or later. The gateway runs on any computer that stays on. Only one may run for each number.

1. Put the same `WHATSAPP_GATEWAY_SECRET` on the server and in `01_Source_Code/Other_Files/whatsapp/.env` (copy `01_Source_Code/Other_Files/whatsapp/.env.example`).
2. Name in `WHATSAPP_ONLY` who is answered: numbers, or names exactly as saved on the linked phone. Without it the gateway does not start.
3. In `01_Source_Code/Other_Files/whatsapp/`: `npm ci --ignore-scripts`, then `npm start`.
4. On the phone: WhatsApp, Linked devices, Link a device, scan the code. Without a second screen:
   `npm start -- --code 91XXXXXXXXXX` shows a code to type.

Text, voice messages, photos and locations are read. Groups, status updates, channels and your own messages are not. On linking,
WhatsApp also hands over recent chats and the address book. The gateway keeps only the numbers of the people in `WHATSAPP_ONLY`.

- **Baileys is not an official WhatsApp service.** WhatsApp can block a number that uses it. Use a spare number.
- **With `WHATSAPP_ONLY=everyone` on a private number, every person who writes gets the computer's answer**, friends too, and their words are stored on the
  server and sent to the AI services. List the people instead.
- The folder `01_Source_Code/Other_Files/whatsapp/login` opens the WhatsApp account. Never share it. To unlink: remove the device on the phone, delete the folder.

## "Call me" on WhatsApp

Write `कॉल`, `call` or `मुझे कॉल करो`. The phone rings, and the voice goes on with the open question, or asks what the problem is.
The yes is given with a key or by voice. The complaint number then also comes on WhatsApp. Four calls in ten minutes at most.

The keys on the server decide which Twilio account calls. A trial account has a few rules
([Twilio](https://www.twilio.com/docs/usage/trials/try-out-voice)): each phone must be a verified tester (5 at most), a call has 10 steps
and 10 minutes at most, and 75 minutes are free. `TWILIO_FROM_NUMBER` is the trial number shown in the console.

## SMS through an own Android phone (textbee)

[textbee](https://github.com/textbee/textbee) is open source: an Android phone sends and receives SMS with its own SIM. With
`TEXTBEE_API_KEY` set, every SMS of Takrarsathi goes out there and not through Twilio. Login codes still come from Twilio Verify.

1. Make an account on textbee.dev, confirm the email, install the app on the phone, sign in, allow SMS and switch on "Receive SMS".
2. In the dashboard make an API key: `TEXTBEE_API_KEY`.
3. Under Webhooks add `https://SERVER/api/extensions/channels/textbee` with the event `MESSAGE_RECEIVED` and a signing secret of 20 letters
   or more: `TEXTBEE_WEBHOOK_SECRET`.
4. In the app set a filter that forwards only the phones of the testers.

- **Use a spare SIM.** Without the filter in step 4 the phone hands every SMS to textbee, also bank codes. Our server reads only the
  numbers in `TEST_CONTACTS` and keeps nothing of the others.
- The free plan sends 50 messages a day and 300 a month. The SIM's own SMS price and daily limit count too, and a long Marathi answer is
  several SMS. The phone must stay on and online.

## SMS and calls (Twilio)

In `01_Source_Code/Backend/`, with the keys in `.env`: `uv run python scripts/connect_twilio.py` shows where the number points now. With `--yes` it
points it to this server. A trial account reaches only numbers that were verified at Twilio.

## Email (Gmail)

`EMAIL_INTAKE_TO` is the address that citizens write to. With `name+takrar@gmail.com` the mail lands in the inbox of
`name@gmail.com` and other mail is left closed. Reading begins with the first mail after the start. Nothing is marked or deleted.
Newsletters, automatic answers and mail that fails the sender check (DMARC) get no answer.
