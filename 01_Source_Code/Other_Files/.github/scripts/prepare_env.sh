#!/usr/bin/env bash
# Adds the settings that a new version needs to the server's .env, so nobody has to log in for it.
# A good value that is already there is only replaced by one saved as a GitHub secret. No value is ever printed.
set -euo pipefail
ENV_FILE="${1:-.env}"
# ci-cd.yml hands these over. One that is not saved on GitHub arrives empty and keeps the server's value.
FROM_GITHUB="DEMO_OFFICER_PASSCODE SARVAM_API_KEY GEMINI_API_KEY TWILIO_API_KEY_SID TWILIO_API_KEY_SECRET TWILIO_VERIFY_SERVICE_SID \
LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY LANGFUSE_BASE_URL TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN TWILIO_FROM_NUMBER \
GMAIL_ADDRESS GMAIL_APP_PASSWORD WORK_ORDER_EMAIL_TO TEST_CONTACTS GOOGLE_MAPS_API_KEY \
TWILIO_WHATSAPP_FROM SUPERVISOR_PHONES SUPERVISOR_EMAILS WHATSAPP_GATEWAY_SECRET EMAIL_INTAKE_TO TEXTBEE_API_KEY TEXTBEE_WEBHOOK_SECRET"

last_line() {
  { grep -E "^$1=" "$ENV_FILE" || true; } | tail -n 1
}

last_value() {
  last_line "$1" | cut -d= -f2- | tr -d "\"'\r" | sed 's/^ *//; s/ *$//'
}

stop() {
  echo "::error::$1 Nothing was changed: the old version keeps running."
  exit 1
}

# Check them all before anything is written.
for name in $FROM_GITHUB; do
  value="${!name:-}"
  # Spaces and line breaks around a value come from copying it.
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  case "$value" in
    *[\'\\[:cntrl:]]*) stop "$name contains a single quote, a backslash or a line break." ;;
  esac
  printf -v "$name" '%s' "$value"
done
if [ -n "$DEMO_OFFICER_PASSCODE" ] && [ "${#DEMO_OFFICER_PASSCODE}" -lt 16 ]; then
  stop "DEMO_OFFICER_PASSCODE has fewer than 16 characters."
fi

# must_begin NAME START HINT: a value of the wrong kind is not copied. It is not worth stopping the deploy for.
must_begin() {
  if [ -n "${!1}" ] && [[ "${!1}" != "$2"* ]]; then
    echo "::warning::$1 does not begin with $2 and was not copied. $3"
    printf -v "$1" '%s' ""
  fi
}
LANGFUSE_HINT="Take it from Langfuse, Settings, API Keys. The project ID from the web address is not a key."
must_begin LANGFUSE_PUBLIC_KEY pk-lf- "$LANGFUSE_HINT"
must_begin LANGFUSE_SECRET_KEY sk-lf- "$LANGFUSE_HINT"
must_begin LANGFUSE_BASE_URL https:// "It is only needed for another region, for example https://us.cloud.langfuse.com"
must_begin TWILIO_ACCOUNT_SID AC "It stands on the first page of the Twilio console."
must_begin TWILIO_WHATSAPP_FROM + "It is the WhatsApp sender at Twilio, for its sandbox +14155238886."
must_begin TWILIO_FROM_NUMBER + "It is the number that Twilio gave you, with the country code."

# The Langfuse keys only work together. Half of a new pair would break the one on the server, so ask Langfuse
# about the set that the server would have after this.
if [ -n "$LANGFUSE_PUBLIC_KEY$LANGFUSE_SECRET_KEY$LANGFUSE_BASE_URL" ]; then
  ADDRESS="${LANGFUSE_BASE_URL:-$(last_value LANGFUSE_BASE_URL)}"
  ADDRESS="${ADDRESS:-$(last_value LANGFUSE_HOST)}"
  ADDRESS="${ADDRESS:-https://cloud.langfuse.com}"
  ANSWER="$(printf 'user = "%s:%s"\n' "${LANGFUSE_PUBLIC_KEY:-$(last_value LANGFUSE_PUBLIC_KEY)}" \
    "${LANGFUSE_SECRET_KEY:-$(last_value LANGFUSE_SECRET_KEY)}" | curl -s -K - -o /dev/null -m 15 -w '%{http_code}' \
    "${ADDRESS%/}/api/public/projects" || true)"
  if [ "$ANSWER" != 200 ]; then
    echo "::warning::Langfuse did not accept the keys as a pair (answer ${ANSWER:-none}). None was copied, the server's values stay."
    LANGFUSE_PUBLIC_KEY="" LANGFUSE_SECRET_KEY="" LANGFUSE_BASE_URL=""
  fi
fi

# A Gemini key that Google refuses would switch off photos and explanations, so ask Google first.
# The key goes in through the input, because other programs can read a command line.
if [ -n "$GEMINI_API_KEY" ]; then
  ANSWER="$(printf 'header = "x-goog-api-key: %s"\n' "$GEMINI_API_KEY" | curl -s -K - -o /dev/null -m 15 -w '%{http_code}' \
    'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1' || true)"
  case "$ANSWER" in
    200 | 429) ;;
    *)
      echo "::warning::Google did not accept GEMINI_API_KEY (answer ${ANSWER:-none}). It was not copied, the server's value stays."
      GEMINI_API_KEY=""
      ;;
  esac
fi

# The same for Twilio. This only reads the account; nobody is called.
if [ -n "$TWILIO_ACCOUNT_SID$TWILIO_AUTH_TOKEN" ]; then
  ACCOUNT="${TWILIO_ACCOUNT_SID:-$(last_value TWILIO_ACCOUNT_SID)}"
  ANSWER="$(printf 'url = "https://api.twilio.com/2010-04-01/Accounts/%s.json"\nuser = "%s:%s"\n' "$ACCOUNT" "$ACCOUNT" \
    "${TWILIO_AUTH_TOKEN:-$(last_value TWILIO_AUTH_TOKEN)}" | curl -s -K - -o /dev/null -m 15 -w '%{http_code}' || true)"
  if [ "$ANSWER" != 200 ]; then
    echo "::warning::Twilio did not accept the account and the token as a pair (answer ${ANSWER:-none}). None was copied, the server's values stay."
    TWILIO_ACCOUNT_SID="" TWILIO_AUTH_TOKEN=""
  fi
fi

# Gmail: only the login is tried, no email is sent. curl says 67 when the login is refused.
if [ -n "$GMAIL_ADDRESS$GMAIL_APP_PASSWORD" ]; then
  LOGIN="${GMAIL_APP_PASSWORD:-$(last_value GMAIL_APP_PASSWORD)}"
  ANSWER=0
  printf 'user = "%s:%s"\n' "${GMAIL_ADDRESS:-$(last_value GMAIL_ADDRESS)}" "${LOGIN// /}" \
    | curl -s -K - -o /dev/null -m 20 smtps://smtp.gmail.com:465 || ANSWER=$?
  if [ "$ANSWER" = 67 ]; then
    echo "::warning::Gmail did not accept GMAIL_ADDRESS with its app key. None was copied. Make a new one at https://myaccount.google.com/apppasswords"
    GMAIL_ADDRESS="" GMAIL_APP_PASSWORD=""
  elif [ "$ANSWER" != 0 ]; then
    echo "::warning::Gmail could not be asked from this server (curl $ANSWER). The login was copied without a check."
  fi
fi

# ensure NAME VALUE [BAD]: set it when it is missing, empty, an example, or equal to BAD. The last line wins.
ensure() {
  local now
  now="$(last_value "$1")"
  if [ -z "$now" ] || [[ "$now" == replace-with* ]] || { [ -n "${3:-}" ] && [ "$now" = "$3" ]; }; then
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
    echo "  $1: added"
  else
    echo "  $1: kept"
  fi
}

umask 077
cp "$ENV_FILE" "$HOME/takrarsathi-env-$(date +%F-%H%M%S)"
[ -z "$(tail -c 1 "$ENV_FILE")" ] || echo >> "$ENV_FILE"

# Never replace a real one: citizens would lose access to their complaints.
ensure CITIZEN_IDENTITY_PEPPER "$(openssl rand -hex 32)"
ensure CITIZEN_OTP_PROVIDER twilio mock
ensure GEMINI_MODEL gemini-3.5-flash-lite gemini-2.5-flash
# Everyone at the venue shares one Wi-Fi.
ensure ANONYMOUS_SESSION_MAX_REQUESTS 200
ensure CITIZEN_OTP_NETWORK_MAX_ATTEMPTS 200
# Twilio opens this address during a call.
ensure PUBLIC_BASE_URL "${VITE_API_BASE_URL:-https://nivaran.3.105.246.159.sslip.io}"

# The second server of docker-compose.yml, for the guided demo. Only the backend can reach it.
ensure DEMO_SERVER_URL http://demo:8000

# Real calls, messages and emails only when the GitHub *variable* NOTIFICATION_MODE says exactly "live".
MODE=mock
[ "${NOTIFICATION_MODE:-}" != live ] || MODE=live
[ "$(last_value NOTIFICATION_MODE)" = "$MODE" ] || printf 'NOTIFICATION_MODE=%s\n' "$MODE" >> "$ENV_FILE"
echo "  NOTIFICATION_MODE: $MODE"

# The browser version of the citizen app calls this server from its own address.
CITIZEN_WEB="https://nivaran-nanded.vercel.app"
ORIGINS="$(last_value ALLOWED_ORIGINS)"
if [ -n "$ORIGINS" ] && [[ ",$ORIGINS," != *",$CITIZEN_WEB,"* ]]; then
  printf 'ALLOWED_ORIGINS=%s\n' "$ORIGINS,$CITIZEN_WEB" >> "$ENV_FILE"
  echo "  ALLOWED_ORIGINS: $CITIZEN_WEB added"
fi

# Between single quotes Docker Compose takes $ and # as they are.
for name in $FROM_GITHUB; do
  line="$name='${!name}'"
  if [ -z "${!name}" ]; then
    echo "  $name: not saved on GitHub, the server's value stays"
  elif [ "$(last_line "$name")" = "$line" ]; then
    echo "  $name: kept"
  else
    printf '%s\n' "$line" >> "$ENV_FILE"
    echo "  $name: copied from GitHub"
  fi
done
