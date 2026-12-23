"""Send queued emails with retries, logging, and a dead-letter queue.

Run it as its own process:  python -m app.workers.email_worker
"""

import json
import logging
import smtplib
import time

from app.core import queue
from app.core.config import EMAIL_RETRY_DELAYS_MS, EMAIL_SEND_DELAY_SECONDS
from app.core.database import pool
from app.core.idempotency import claim_event
from app.core.queue import rabbit_consumer, EMAIL_QUEUE, EMAIL_RETRY_QUEUES, declare_topology
from app.services import mailer
from app.services.email_queue import SECRET_TEMPLATES
from app.services.email_templates import render_email

logger = logging.getLogger(__name__)
CONSUMER = "email_worker"
PREFETCH = 1  # one unacked message at a time, so priority really works
MAX_ATTEMPTS = 4  # now, +10 s, +1 min, +10 min


def parse_message(body):
    """Decode one JSON envelope from RabbitMQ."""
    return json.loads(body.decode("utf-8"))


def get_attempt(properties):
    """Read which attempt this is from the message header (first try = 1)."""
    headers = getattr(properties, "headers", None) or {}
    return int(headers.get("attempt", 1))


def get_priority(properties):
    """Read the message priority, using 1 when none was set."""
    return int(getattr(properties, "priority", None) or 1)


def is_permanent_error(error):
    """A 5xx SMTP answer means retrying will never help."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return True
    code = getattr(error, "smtp_code", None)
    if code is None:
        return False  # timeouts and connection errors are temporary
    return 500 <= int(code) < 600


def describe_error(error):
    """Make a short, readable text for the 'last SMTP response' column."""
    code = getattr(error, "smtp_code", None)
    detail = getattr(error, "smtp_error", None)
    if code is not None:
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", errors="replace")
        return f"{code} {detail}"[:500]
    return f"{type(error).__name__}: {error}"[:500]


def next_retry_queue(attempt):
    """Return the retry queue for this failed attempt, or None after the last."""
    if attempt >= MAX_ATTEMPTS:
        return None
    return EMAIL_RETRY_QUEUES[attempt - 1]


def retry_delay_seconds(attempt):
    """Return how long the retry queue for this attempt makes us wait."""
    defaults = [10_000, 60_000, 600_000]
    delays = list(EMAIL_RETRY_DELAYS_MS) + defaults[len(EMAIL_RETRY_DELAYS_MS):]
    return delays[attempt - 1] / 1000


def write_log(db, envelope, to, attempt, status, response, delay_seconds=None):
    """Save the email once, plus one row for this attempt, so admins can see it."""
    # Never store codes or tokens; a fresh one is requested instead of retried.
    saved_payload = None
    if envelope["type"] not in SECRET_TEMPLATES:
        saved_payload = json.dumps(envelope["payload"])

    # These facts are the same for every attempt, so they are stored only once.
    db.execute(
        "INSERT INTO emails (event_id, company_id, template, recipient, payload) "
        "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (event_id) DO NOTHING",
        (
            envelope["event_id"],
            envelope["payload"].get("company_id"),
            envelope["type"],
            to,
            saved_payload,
        ),
    )
    db.execute(
        "INSERT INTO email_attempts "
        "(event_id, attempt, status, last_response, next_attempt_at, updated_at) "
        "VALUES (%s, %s, %s, %s, "
        "CASE WHEN %s::float IS NULL THEN NULL "
        "ELSE now() + make_interval(secs => %s::float) END, now()) "
        "ON CONFLICT (event_id, attempt) DO UPDATE SET "
        "status = EXCLUDED.status, last_response = EXCLUDED.last_response, "
        "next_attempt_at = EXCLUDED.next_attempt_at, updated_at = now()",
        (envelope["event_id"], attempt, status, response, delay_seconds, delay_seconds),
    )


def email_turned_off(db, envelope):
    """True when the recipient switched this kind of email off."""
    payload = envelope["payload"]
    user_id = payload.get("shared_with_user_id") or payload.get("requested_by")
    if envelope["type"] not in ("link.shared", "report.ready") or not user_id:
        return False
    row = db.execute(
        "SELECT email FROM notification_prefs WHERE user_id = %s AND event_type = %s",
        (user_id, envelope["type"]),
    ).fetchone()
    return row is not None and not row["email"]


def send_once(db, envelope, to, subject, text, attempt):
    """Claim the event and send it in ONE transaction; return False if duplicate."""
    with db.transaction():
        # Skip this email if we already sent it.
        if not claim_event(db, CONSUMER, envelope["event_id"]):
            return False
        # If SMTP fails here, the exception rolls back the claim above,
        # so the retry will not be mistaken for a duplicate.
        mailer.send_mail_strict(to, subject, text)
        write_log(db, envelope, to, attempt, "sent", "250 accepted")
    return True


def handle_failure(channel, method, envelope, to, attempt, priority, error):
    """Log the failure, then retry later or move the message to the DLQ."""
    permanent = is_permanent_error(error)
    retry_queue = None if permanent else next_retry_queue(attempt)
    response = describe_error(error)

    # Remember the failure, with the time of the next try if there is one.
    delay = retry_delay_seconds(attempt) if retry_queue else None
    status = "retrying" if retry_queue else "failed"
    with pool.connection() as db:
        write_log(db, envelope, to, attempt, status, response, delay)

    if retry_queue is None:
        # Permanent error or attempt 4: nack without requeue -> email.dlq.
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        return

    # Send it to the TTL retry queue; it comes back to email.send later.
    queue.publish(
        "",
        retry_queue,
        envelope["type"],
        envelope["payload"],
        priority=priority,  # keep the priority, so an OTP stays at 9
        event_id=envelope["event_id"],
        headers={"attempt": attempt + 1},
    )
    channel.basic_ack(delivery_tag=method.delivery_tag)


def handle_message(channel, method, properties, body):
    """Try to send one email, then ack, retry, or dead-letter it."""
    envelope = parse_message(body)

    # Drop jobs we cannot render or that have no recipient.
    message = render_email(envelope["type"], envelope["payload"])
    if message is None or not message[0]:
        logger.warning("Dropping email job %s", envelope["type"])
        channel.basic_ack(delivery_tag=method.delivery_tag)
        return
    to, subject, text = message

    # Read how many tries this email has had and how urgent it is.
    attempt = get_attempt(properties)
    priority = get_priority(properties)

    # Slow the worker down on purpose when testing a backlog.
    if EMAIL_SEND_DELAY_SECONDS > 0:
        time.sleep(EMAIL_SEND_DELAY_SECONDS)

    try:
        with pool.connection() as db:
            if not email_turned_off(db, envelope):
                send_once(db, envelope, to, subject, text, attempt)
    except Exception as error:
        handle_failure(channel, method, envelope, to, attempt, priority, error)
        return

    # Sent (or a harmless duplicate): the message is finished.
    channel.basic_ack(delivery_tag=method.delivery_tag)


@rabbit_consumer
def on_message(channel, method, properties, body):
    """Callback RabbitMQ calls for each delivery; errors are handled by the decorator."""
    handle_message(channel, method, properties, body)


def main():
    """Start the email worker."""
    logging.basicConfig(level=logging.INFO)
    channel = queue.connect()
    declare_topology()
    channel.basic_qos(prefetch_count=PREFETCH)
    channel.basic_consume(queue=EMAIL_QUEUE, on_message_callback=on_message)
    logger.info("email_worker waiting on %s", EMAIL_QUEUE)
    channel.start_consuming()


if __name__ == "__main__":
    main()
