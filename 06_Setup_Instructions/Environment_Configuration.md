# Environment configuration

`start.py` needs **no** settings. For anything else, copy the template and fill in only what you have:

```bash
cp 01_Source_Code/Other_Files/.env.example 01_Source_Code/.env
```

The backend reads `01_Source_Code/.env`. Never commit it. **Delete the lines you have no real value for:** an example key left in the file is treated as
a real one. Every limit and default is in [`config.py`](../01_Source_Code/Backend/app/config.py).

## Smallest file for a computer

```ini
APP_ENV=development
JWT_SECRET=any-long-random-text-of-32-characters-or-more
CITIZEN_IDENTITY_PEPPER=another-long-random-text-of-32-characters
DEMO_OFFICER_PASSCODE=choose-a-first-password
CITIZEN_OTP_PROVIDER=mock
DEV_CITIZEN_MOCK_OTP=123456
NOTIFICATION_MODE=mock
```

## Core

| Variable | Meaning | Needed |
|---|---|---|
| `APP_ENV` | `development`, `staging` or `production`. The last two refuse weak secrets, test codes and a missing database | Yes |
| `JWT_SECRET` | Signs the logins. At least 32 random characters | Yes |
| `CITIZEN_IDENTITY_PEPPER` | Keys the hash of phone numbers. At least 32 characters, different from `JWT_SECRET`, never changed later | Live server |
| `DEMO_OFFICER_PASSCODE` | First password of the login `collector`. At least 16 characters on a live server | Yes |
| `ALLOWED_ORIGINS` | Addresses of the websites that may call the server, with commas | When they differ from the defaults |
| `PUBLIC_BASE_URL` | Public HTTPS address of the server, for calls | Calls |
| `EXPO_PUBLIC_API_URL`, `VITE_API_BASE_URL` | Address of the server, set when the citizen app or the dashboard is **built or started** | Frontends |

## Database and storage

| Variable | Without it |
|---|---|
| `DATABASE_URL` | Everything stays in memory and is lost at a restart |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET` | Photos are stored in a local folder |
| `REQUIRE_REMOTE_STORAGE` | `true` on a live server: never fall back to the local folder |

## Features that need outside credentials

Each is optional. The project runs without all of them.

| Feature | Variables | Without them |
|---|---|---|
| Reading text and photos, comparing by meaning | `GEMINI_API_KEY` | Fixed rules suggest, and an officer decides |
| Listening and speaking in Marathi, Hindi and English; sorting; chat replies | `SARVAM_API_KEY` | Gemini listens, the phone's own voice speaks |
| Second voice | `ELEVENLABS_API_KEY` | Not used |
| Phone login by SMS code | `CITIZEN_OTP_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID` | People continue without a number, or use the test code on a computer |
| Public decision traces | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Local trace numbers only |
| Calls, SMS and WhatsApp updates | `NOTIFICATION_MODE=live`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, `TWILIO_WHATSAPP_FROM`, `TEST_CONTACTS` | Recorded as `SIMULATED_SENT` |
| SMS through an own phone | `TEXTBEE_API_KEY`, `TEXTBEE_WEBHOOK_SECRET` | Twilio, or not used |
| Email in and out | `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `WORK_ORDER_EMAIL_TO`, `EMAIL_INTAKE_TO` | Recorded as simulated |
| Work orders to a department's system | `WORK_ORDER_WEBHOOK_URL`, `WORK_ORDER_WEBHOOK_SECRET` | Recorded as simulated |
| Alerts to supervisors by phone and mail | `SUPERVISOR_PHONES`, `SUPERVISOR_EMAILS` | Shown on the dashboard |
| Complaints by WhatsApp | `WHATSAPP_GATEWAY_SECRET` here, and `whatsapp/.env` with `TAKRARSATHI_URL`, `WHATSAPP_GATEWAY_SECRET`, `WHATSAPP_ONLY` | The app and the website |
| Area name from GPS | `GOOGLE_MAPS_API_KEY` | The chat asks for the place in words |

In live mode only the numbers in `TEST_CONTACTS` are contacted. An empty list means nobody.

To see which AI keys work, without printing them: `cd 01_Source_Code/Backend && uv run python scripts/check_keys.py`.

## Rules in numbers

| Variable | Default | Meaning |
|---|---|---|
| `AUTO_RESOLVE_CONFIDENCE_THRESHOLD` | `0.85` | Below it an officer decides |
| `DUPLICATE_SIMILARITY_THRESHOLD` | `0.82` | From here on two reports may be the same problem |
| `DUPLICATE_TIME_WINDOW_DAYS` | `14` | How far back similar reports are searched |

## All other settings of the template

The defaults are good for a first run. Leave these out unless you need them.

| Variable | Default | Meaning |
|---|---|---|
| `DEV_CITIZEN_MOCK_OTP` | empty | Test code for the phone login. Works only with `APP_ENV=development` and `CITIZEN_OTP_PROVIDER=mock` |
| `CITIZEN_OTP_MAX_ATTEMPTS`, `CITIZEN_OTP_WINDOW_SECONDS` | `5`, `300` in the template | Limit of tries for a code, in this time |
| `OFFICER_SESSION_HOURS`, `ANONYMOUS_TOKEN_EXPIRE_HOURS` | `8`, `8` in the template | How long a login lasts |
| `TRUSTED_PROXY_IPS` | empty | Addresses of an own reverse proxy, so that limits see the real visitor |
| `BACKEND_PORT` | `8000` | Port of the server |
| `CITIZEN_APP_URL`, `DASHBOARD_URL` | the team's websites | Links inside messages. Set your own when you send real messages |
| `SIMULATE_UPDATES` | `false` | `true`: write down which updates would go out, marked as simulated |
| `DEMO_SERVER_URL` | empty | A second server with made-up cases for the guided demo |
| `SUPABASE_ANON_KEY` | empty | Public key of the Supabase project |
| `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | as in the template, `768` | Models of Google. The number must fit the vector columns of the database |
| `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID` | as in the template | Voice and model of the second voice |
| `ALLOW_CLOUD_MEDIA` | `false` | Allows the optional routes for speech that need the citizen's consent |
| `REDIS_REST_URL`, `REDIS_REST_TOKEN` | empty | Optional cache for the public directory |
| `MODAL_ML_ENDPOINT`, `MODAL_API_TOKEN` | empty | Optional own models on Modal. **Not part of the finished project**: nothing depends on them |
| `MODAL_TIMEOUT_SECONDS`, `MODAL_CB_FAILURE_THRESHOLD`, `MODAL_CB_RECOVERY_SECONDS` | `4.0`, `3`, `60` | When Modal is skipped because it is slow or away |
