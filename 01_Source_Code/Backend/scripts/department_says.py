"""Play the department: report work on the newest order of a case, signed like a real department system would do it.

    python -m scripts.department_says GRV-2026-0001 "Pothole filled with asphalt"

It needs the address of the server and WORK_ORDER_WEBHOOK_SECRET, the same one that the server has. The order number comes
from the dashboard login in DEMO_OFFICER_PASSCODE.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import time

import httpx

from app.config import get_settings
from app.services.webhook_service import HELD, sign_webhook


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case")
    parser.add_argument("report")
    parser.add_argument("--photo", type=Path, help="a JPEG, PNG or WebP of the repair")
    parser.add_argument("--server", default="http://localhost:8000")
    asked, settings = parser.parse_args(), get_settings()
    secret = settings.work_order_webhook_secret.strip()
    if not secret:
        raise SystemExit("WORK_ORDER_WEBHOOK_SECRET is empty, so the server accepts no report.")
    with httpx.Client(base_url=asked.server, timeout=30) as web:
        login = web.post("/api/auth/officer/login", json={"username": "collector", "password": settings.demo_officer_passcode})
        login.raise_for_status()
        head = {"Authorization": f"Bearer {login.json()['access_token']}"}
        orders = web.get("/api/admin/work-orders", params={"grievance_id": asked.case}, headers=head)
        orders.raise_for_status()
        order = next((o for o in orders.json() if o["dispatch_status"] != HELD), None)
        if not order:
            raise SystemExit("This case has no order that a department could report on.")
        report = {"summary": asked.report}
        if asked.photo:
            report["photo"] = base64.b64encode(asked.photo.read_bytes()).decode()
        body, now = json.dumps(report).encode(), str(int(time.time()))
        answer = web.post(
            f"/api/webhooks/work-orders/{order['work_order_id']}/complete", content=body,
            headers={"X-Nivaran-Timestamp": now, "X-Nivaran-Signature": sign_webhook(body, now, secret)},
        )
        print(answer.status_code, answer.text)


if __name__ == "__main__":
    main()
