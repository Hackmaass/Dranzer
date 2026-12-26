#!/usr/bin/env bash
# Adds the settings that a new version needs to the server's .env, so nobody has to log in for it.
# A good value that is already there is only replaced by one saved as a GitHub secret. No value is ever printed.
set -euo pipefail
ENV_FILE="${1:-.env}"
# ci-cd.yml hands these over. One that is not saved on GitHub arrives empty and keeps the server's value.
FROM_GITHUB="DEMO_OFFICER_PASSCODE SARVAM_API_KEY TWILIO_API_KEY_SID TWILIO_API_KEY_SECRET TWILIO_VERIFY_SERVICE_SID"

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
cp "$ENV_FILE" "$HOME/nivaran-env-$(date +%F-%H%M%S)"
[ -z "$(tail -c 1 "$ENV_FILE")" ] || echo >> "$ENV_FILE"

# Never replace a real one: citizens would lose access to their complaints.
ensure CITIZEN_IDENTITY_PEPPER "$(openssl rand -hex 32)"
ensure CITIZEN_OTP_PROVIDER twilio mock
ensure GEMINI_MODEL gemini-3.5-flash-lite gemini-2.5-flash
# Everyone at the venue shares one Wi-Fi.
ensure ANONYMOUS_SESSION_MAX_REQUESTS 200
ensure CITIZEN_OTP_NETWORK_MAX_ATTEMPTS 200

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
