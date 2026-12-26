# Deploying to the AWS server

Pushing `main` deploys to the live server. GitHub runs all checks first; if one fails, the server is not touched.
Vercel publishes the dashboard by itself, whether or not the server update works.

## 1. Server settings: done by the deploy

`.github/scripts/prepare_env.sh` adds what is missing to `~/Hackfusion-4.0/.env` and keeps every good value. It saves
the old file in the home folder first and never prints a value.

| Setting | What the script does |
|---|---|
| `CITIZEN_IDENTITY_PEPPER` | Makes a random one if there is none. Never change it later: citizens would lose access to their complaints. |
| `CITIZEN_OTP_PROVIDER` | `twilio`. `mock` is refused on a live server. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite`, if it was empty or `gemini-2.5-flash`. |
| `ANONYMOUS_SESSION_MAX_REQUESTS`, `CITIZEN_OTP_NETWORK_MAX_ATTEMPTS` | `200`, because everyone at the venue shares one Wi-Fi. |

Add by hand only when you have the keys: `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET` and `TWILIO_VERIFY_SERVICE_SID`
for phone login. Without them people sign in without a number.

For natural Marathi speech, save `SARVAM_API_KEY` as a GitHub Actions secret; the deploy copies it to the server. To
replace it, change the secret and run the CI & Deploy workflow again. Without it the phone's own voice speaks.

The deploy checks the settings before it replaces the running server. If one is wrong, the old version keeps running.

## 2. Database copy: done by the deploy

It saves `~/nivaran-<date>.dump` before the migrations. If that fails the log shows a warning and the deploy continues,
because migrations 002 to 004 only add tables, columns and indexes. The previous version still works after they run.
Keep the file private: it contains citizens' contact details.

## 3. Build a new Android app

The app has new native parts (secure sign-in storage, speech, icons), so an old installed build will not get them.

## If something goes wrong

Restore the previous backend on the server, without a rebuild:

```bash
cd ~/Hackfusion-4.0
docker tag nivaran-backend:previous "$(docker inspect -f '{{.Config.Image}}' nivaran-backend)"
docker compose up -d --no-deps backend
```

Then revert the commit on `main`, or the next deploy brings the problem back.
