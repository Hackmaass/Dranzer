#!/usr/bin/env bash
# Adds the settings that a new version needs to the server's .env, so nobody has to log in for it.
# A good value that is already there is never changed, and no value is ever printed.
set -euo pipefail
ENV_FILE="${1:-.env}"

last_value() {
  { grep -E "^$1=" "$ENV_FILE" || true; } | tail -n 1 | cut -d= -f2- | tr -d "\"'\r" | sed 's/^ *//; s/ *$//'
}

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

# A key saved as a GitHub secret. A new one there replaces the one here.
if [ -n "${SARVAM_API_KEY:-}" ] && [ "$(last_value SARVAM_API_KEY)" != "$SARVAM_API_KEY" ]; then
  printf 'SARVAM_API_KEY=%s\n' "$SARVAM_API_KEY" >> "$ENV_FILE"
  echo "  SARVAM_API_KEY: added from GitHub"
fi
