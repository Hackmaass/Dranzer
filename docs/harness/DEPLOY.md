# Deploying to the AWS server

Pushing `main` deploys to the live server. Do these steps first.

## 1. Update `~/Hackfusion-4.0/.env` on the server

| Setting | Value |
|---|---|
| `GEMINI_MODEL` | `gemini-3.5-flash-lite`. Google has closed `gemini-2.5-flash` to new keys. |
| `CITIZEN_IDENTITY_PEPPER` | New random secret, different from `JWT_SECRET`. Make one with `openssl rand -hex 32`. Never change it later: citizens would lose access to their complaints. |
| `CITIZEN_OTP_PROVIDER` | `twilio`. `mock` is refused on a live server. |
| `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID` | Needed for phone-code login. Without them only login without a number works. |
| `ANONYMOUS_SESSION_MAX_REQUESTS` | `200` for a demo where everyone shares one Wi-Fi. The default is 10 every 5 minutes. |

The deploy script checks the required secrets before it replaces the running server. If one is missing, the
deploy fails and the old version keeps running.

## 2. Back up the database

```bash
pg_dump "$DATABASE_URL" --no-owner --format=custom --file="nivaran-$(date +%F-%H%M).dump"
```

Keep the file private: it contains citizens' contact details. Migrations 002 and 003 only add tables and
indexes, so the previous version still works after they run.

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
