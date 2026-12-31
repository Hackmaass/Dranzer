# The guided demo

One complaint, from a phone through every office, without a password. It never touches the real cases.

```
phone  /?demo=1            ┐
laptop /officer/#/demo     ┴─> website ─> /api/demo/... on the real server ─> second server "demo"
```

The second server is the same program with `APP_ENV=development`: cases in memory, no database, no AI key, no phone
line. It has no public port. `01_Source_Code/Backend/app/routers/demo.py` passes on only the addresses that the two apps need. Without
`DEMO_SERVER_URL` every one of them answers 404, and the sign-in page shows no link to it. A restart empties it.

## On this computer

```bash
cd frontend
EXPO_PUBLIC_API_URL=same-origin VITE_API_BASE_URL=http://localhost:8090 VITE_PHONE_URL=http://<address in the Wi-Fi>:8090 npm run build
cd .. && node tests/guided_demo.mjs --serve
```

Open `http://localhost:8090/officer/#/demo`. The tests need `PLAYWRIGHT_CORE`, like the other browser tests.
`node tests/guided_demo.mjs --shots <folder>` plays the whole story and takes a picture of every step.

## The story

1. Phone: scan the code, press "Continue" two times, write "Pipe burst, road damaged, street light off", answer, register.
2. Laptop: "Open Grievance officer", "Work of several offices", "Give out these tasks", "Start work".
3. "Next office" three times: Water Supply, Public Works, Electricity. Each one: "Start", "It is done", a note.
4. "Next office" is Water Supply again: a message to the citizen, "Mark as fixed".
5. Phone: "No, not fixed". Laptop: "Open Supervisor", "Restart work", "Mark as fixed".
6. Phone: "No, not fixed". Laptop: "Open District head", the same.
7. Phone: "Yes, it is fixed". The complaint is closed, under the same number.

"Next office" turns gold when another office, or the citizen, has to do something. The laptop follows the first complaint
that arrives after the page was opened; "Start again with a new complaint" waits for the next one.
