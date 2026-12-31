# Deploying to the AWS server

Pushing `main` deploys to the live server. GitHub runs all checks first; if one fails, the server is not touched.
Vercel publishes the dashboard by itself, whether or not the server update works.

## 1. Server settings: done by the deploy

`.github/scripts/prepare_env.sh` adds what is missing to `~/Hackfusion-4.0/.env` and keeps every good value. It saves
the old file in the home folder first and never prints a value. `NOTIFICATION_MODE` is never changed.

| Setting | What the script does |
|---|---|
| `CITIZEN_IDENTITY_PEPPER` | Makes a random one if there is none. Never change it later: citizens would lose access to their complaints. |
| `CITIZEN_OTP_PROVIDER` | `twilio`. `mock` is refused on a live server. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite`, if it was empty or `gemini-2.5-flash`. |
| `ANONYMOUS_SESSION_MAX_REQUESTS`, `CITIZEN_OTP_NETWORK_MAX_ATTEMPTS` | `200`, because everyone at the venue shares one Wi-Fi. |

### Change a key or the first officer password from GitHub

Save it under Settings > Secrets and variables > Actions, then start Actions > CI & Deploy > **Run workflow** on `main`.
"Re-run jobs" is not enough: it can skip the backend.

| GitHub secret | Without it |
|---|---|
| `DEMO_OFFICER_PASSCODE`, the first password of the login `collector`, at least 16 characters | The server keeps its current one |
| `SARVAM_API_KEY`, natural Marathi, Hindi and English speech | The server keeps its current one |
| `GEMINI_API_KEY`, photos, explanations and similar cases | The server keeps its current one, also when Google refuses the new one |
| `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID`, all three for phone login | People sign in without a number |
| `LANGFUSE_PUBLIC_KEY` (begins with `pk-lf-`) and `LANGFUSE_SECRET_KEY` (begins with `sk-lf-`), the public trace links | Cases have no trace link |
| `LANGFUSE_BASE_URL`, only for another region than `https://cloud.langfuse.com` | The European address above is used |

- A secret replaces the server's value. Deleting a secret changes nothing on the server.
- A value must not contain a single quote, a backslash or a line break.
- A Langfuse value of the wrong kind, such as the project ID, is not copied. The log shows a warning and the deploy goes on.
- With the three Twilio values, real login codes go out by SMS, even with `NOTIFICATION_MODE=mock`.
- A new `DEMO_OFFICER_PASSCODE` replaces the password of `collector`, also one that person chose, and ends their open
  sessions. This helps when the password is forgotten. All other logins stay as they are.

The deploy checks everything before it replaces the running server. If a value is wrong, it stops, puts the old settings
back, and the old version keeps running. The log names the setting, never its value.

## 2. Database copy: done by the deploy

It saves `~/takrarsathi-<date>.dump` before the migrations. If that fails the log shows a warning and the deploy continues,
because migrations 002 to 004 only add tables, columns and indexes. The previous version still works after they run.
Keep the file private: it contains citizens' contact details.

## 3. Build a new Android app

The app has new native parts (secure sign-in storage, speech, icons), so an old installed build will not get them.

## 4. The website on Vercel

`frontend/` is one website with one build: the citizen app at `/`, the officer dashboard at `/officer/`. Import the repository into
one Vercel project and deploy. Leave the Root Directory empty (or set `frontend`), and set no build commands and no variables:
`vercel.json` holds everything. After a change there, make the same change in `frontend/vercel.json`; a test compares them.

The website passes `/api` on to the server itself. So a new address of the website needs no change on the server. For another
server, change the address in both files. For the limits against too many tries, the server may see all visitors of the website as
one network.

The older websites, https://nivaran-command-centre.vercel.app and https://nivaran-nanded.vercel.app, are separate projects. They stay on
their last build until their Root Directory is emptied; then each shows this whole website. On the free plan Vercel publishes only
commits of the account owner: see "The websites and your commits" in [HANDOFF.md](../../HANDOFF.md).

## If something goes wrong

Restore the previous backend on the server, without a rebuild:

```bash
cd ~/Hackfusion-4.0
docker tag nivaran-backend:previous "$(docker inspect -f '{{.Config.Image}}' nivaran-backend)"
docker compose up -d --no-deps backend
```

Then revert the commit on `main`, or the next deploy brings the problem back.
