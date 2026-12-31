"""Point the Twilio number at this server: SMS and calls to it become chats.

    uv run python scripts/connect_twilio.py          shows what the number does now, changes nothing
    uv run python scripts/connect_twilio.py --yes    changes it

Needs TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER and PUBLIC_BASE_URL in .env. No key is printed.
"""

from __future__ import annotations

from pathlib import Path
import sys

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402


def main() -> int:
    cfg = get_settings()
    account, base = cfg.twilio_account_sid.strip(), cfg.public_base_url.strip().rstrip("/")
    if not (account and cfg.twilio_auth_token.strip() and cfg.twilio_from_number.strip() and base.startswith("https://")):
        print("Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER and an https:// PUBLIC_BASE_URL first.")
        return 2
    door = f"{base}/api/extensions/channels"
    wanted = {"SmsUrl": f"{door}/sms", "SmsMethod": "POST", "VoiceUrl": f"{door}/call", "VoiceMethod": "POST"}
    numbers = f"https://api.twilio.com/2010-04-01/Accounts/{account}/IncomingPhoneNumbers"
    with httpx.Client(auth=(account, cfg.twilio_auth_token.strip()), timeout=20) as twilio:
        answer = twilio.get(f"{numbers}.json", params={"PhoneNumber": cfg.twilio_from_number.strip()})
        if answer.status_code != 200:
            print(f"Twilio answered {answer.status_code}. Check the account and the token.")
            return 1
        found = answer.json()["incoming_phone_numbers"]
        if not found:
            print("This account has no such number.")
            return 1
        print(f"Now:  SMS   {found[0]['sms_url'] or '-'}\n      calls {found[0]['voice_url'] or '-'}")
        print(f"New:  SMS   {wanted['SmsUrl']}\n      calls {wanted['VoiceUrl']}")
        if "--yes" not in sys.argv:
            print("Nothing was changed. Run it again with --yes to change it.")
            return 0
        answer = twilio.post(f"{numbers}/{found[0]['sid']}.json", data=wanted)
        print("Done." if answer.status_code == 200 else f"Twilio answered {answer.status_code}. Nothing was changed.")
        return 0 if answer.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
