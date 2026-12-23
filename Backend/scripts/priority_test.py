"""AC21 demo: an OTP email overtakes a backlog of 500 digest emails.

Before running, start the email worker with a small delay and no real SMTP:
    SMTP_DRY_RUN=true  EMAIL_SEND_DELAY_SECONDS=0.2
    python -m app.workers.email_worker
Then (with the API running):
    python -m scripts.priority_test --email someone@yourcompany.com
"""

import argparse
import time
from datetime import datetime, timezone

import httpx

from app.core import queue
from app.core.database import pool
from app.services.email_queue import PRIORITY_BULK

DIGEST_COUNT = 500


def queue_digests(count):
    """Publish many low-priority digest emails."""
    for number in range(count):
        payload = {"email": f"digest-{number}@example.test"}
        queue.publish("", queue.EMAIL_QUEUE, "digest", payload, priority=PRIORITY_BULK)
    print(f"queued {count} digest emails")


def request_otp(api_url, email):
    """Ask the API for a sign-in code, like a real user would."""
    reply = httpx.post(f"{api_url}/auth/otp/request", json={"email": email})
    print("OTP request:", reply.status_code, reply.json())


def read_send_order(started_at):
    """Return (template, sent_time) for emails sent since the test began."""
    with pool.connection() as db:
        return db.execute(
            "SELECT e.template, a.created_at FROM email_attempts a "
            "JOIN emails e ON e.event_id = a.event_id "
            "WHERE a.status = 'sent' AND e.template IN ('digest', 'otp') "
            "AND a.created_at >= %s ORDER BY a.created_at",
            (started_at,),
        ).fetchall()


def wait_for_emails(started_at, expected, timeout_seconds):
    """Poll the email tables until all emails are sent or time runs out."""
    deadline = time.time() + timeout_seconds
    rows = read_send_order(started_at)
    while len(rows) < expected and time.time() < deadline:
        time.sleep(2)
        rows = read_send_order(started_at)
    return rows


def print_order(rows):
    """Print where the OTP landed in the send order."""
    positions = [i + 1 for i, row in enumerate(rows) if row["template"] == "otp"]
    for number, row in enumerate(rows[:10], start=1):
        print(f"{number:>4}. {row['template']:<7} {row['created_at'].isoformat()}")
    if len(rows) > 10:
        print("     ...")
    if not positions:
        print("OTP was never sent (asked again within 60 seconds, or unknown email?)")
        return
    print(f"OTP was sent as number {positions[0]} of {len(rows)}")
    print("PASS" if positions[0] <= len(rows) // 10 else "FAIL: OTP did not overtake")


def main():
    """Run the whole test."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True, help="an existing user's email")
    parser.add_argument("--api", default="http://localhost:8000")
    args = parser.parse_args()

    started_at = datetime.now(timezone.utc)
    queue.connect()
    queue.declare_topology()
    queue_digests(DIGEST_COUNT)
    request_otp(args.api, args.email)
    rows = wait_for_emails(started_at, DIGEST_COUNT + 1, timeout_seconds=300)
    print_order(rows)


if __name__ == "__main__":
    main()
