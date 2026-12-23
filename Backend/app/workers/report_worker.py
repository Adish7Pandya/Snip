"""Build queued reports one at a time and publish report.ready."""

import json
import logging
from uuid import UUID

from app.core import queue, storage
from app.core.database import pool
from app.core.idempotency import process_once
from app.core.queue import (
    EVENTS_EXCHANGE,
    REPORTS_QUEUE,
    REPORT_RETRY_QUEUES,
    declare_topology,
)
from app.services.report_files import build_csv, build_pdf

logger = logging.getLogger(__name__)
CONSUMER = "report_worker"
PREFETCH = 1
MAX_RETRIES = 3


# ---------- database work ----------
def parse_message(body):
    """Decode one JSON envelope from RabbitMQ."""
    return json.loads(body.decode("utf-8"))


def already_processed(db, event_id):
    """Skip a delivery this worker has already finished."""
    row = db.execute(
        "SELECT 1 FROM processed_events WHERE consumer = %s AND event_id = %s",
        (CONSUMER, event_id),
    ).fetchone()
    return row is not None


def load_report(db, report_id):
    """Read the report request created by the API."""
    return db.execute(
        "SELECT r.*, w.company_id FROM reports r "
        "JOIN workspaces w ON w.id = r.workspace_id WHERE r.id = %s",
        (report_id,),
    ).fetchone()


def set_status(db, report_id, status, progress, error=None):
    """Store a visible step in the queued → running → ready progress."""
    db.execute(
        "UPDATE reports SET status = %s, progress = %s, error = %s, "
        "updated_at = now() WHERE id = %s",
        (status, progress, error, report_id),
    )


def load_click_rows(db, report):
    """Read only clicks on links this requester is allowed to see."""
    return db.execute(
        "SELECT c.clicked_at, l.title, l.code, c.referrer, c.device "
        "FROM clicks c "
        "JOIN links l ON l.id = c.link_id "
        "JOIN workspaces w ON w.id = l.workspace_id "
        "WHERE w.id = %s AND w.company_id = %s AND l.deleted_at IS NULL "
        "AND c.clicked_at >= %s AND c.clicked_at < %s::date + interval '1 day' "
        "AND (EXISTS (SELECT 1 FROM workspace_members wm "
        "WHERE wm.workspace_id = l.workspace_id AND wm.user_id = %s) "
        "OR EXISTS (SELECT 1 FROM link_shares s "
        "WHERE s.link_id = l.id AND s.user_id = %s "
        "AND (s.expires_at IS NULL OR s.expires_at > now()))) "
        "ORDER BY c.clicked_at DESC",
        (
            report["workspace_id"],
            report["company_id"],
            report["date_from"],
            report["date_to"],
            report["requested_by"],
            report["requested_by"],
        ),
    ).fetchall()


# ---------- file work ----------
def build_file(report, rows):
    """Render the requested format and return bytes plus its content type."""
    if report["file_format"] == "csv":
        return build_csv(rows), "text/csv", "csv"
    return build_pdf(rows, report), "application/pdf", "pdf"


def store_file(report, body, content_type, extension):
    """Save the finished bytes in MinIO and return the object key."""
    return storage.save_report_file(
        report["company_id"],
        report["id"],
        extension,
        body,
        content_type,
    )


def mark_failed(db, report_id, message):
    """Record the final failure so the user can try again."""
    set_status(db, report_id, "failed", 100, message)


def failure_count(properties):
    """Count how many times this message came back from the retry queues."""
    headers = getattr(properties, "headers", None) or {}
    # Our own counter: x-death is lost because each retry is a freshly published message.
    if headers.get("failures"):
        return int(headers["failures"])
    deaths = headers.get("x-death") or []
    total = 0
    for death in deaths:
        if death.get("queue") in REPORT_RETRY_QUEUES:
            total += int(death.get("count", 0))
    return total


def retry_queue_for(failures):
    """Pick the next retry delay, or None when retries are exhausted."""
    index = failures - 1
    if index < 0 or index >= len(REPORT_RETRY_QUEUES):
        return None
    return REPORT_RETRY_QUEUES[index]


def requester_email(report):
    """Look up the requester's address so the 'report ready' email has a recipient."""
    with pool.connection() as db:
        row = db.execute(
            "SELECT email FROM users WHERE id = %s", (report["requested_by"],)
        ).fetchone()
    return row["email"] if row else None


def publish_ready(report, file_key):
    """Tell notification and email workers that the report is ready."""
    payload = {
        "requested_by_email": requester_email(report),
        "company_id": str(report["company_id"]),
        "report_id": str(report["id"]),
        "workspace_id": str(report["workspace_id"]),
        "requested_by": str(report["requested_by"]),
        "file_format": report["file_format"],
        "download_url": f"/reports/{report['id']}/download",
        "file_key": file_key,
    }
    queue.publish(
        EVENTS_EXCHANGE, "report.ready", "report.ready", payload, priority=1
    )


# ---------- RabbitMQ callback ----------
def handle_report(channel, method, envelope, properties=None):
    """Build one report, retry on failure, and dead-letter after 3 retries."""
    event_id = envelope["event_id"]
    report_id = UUID(envelope["payload"]["report_id"])

    with pool.connection() as db:
        # Skip a report this worker has already finished.
        if already_processed(db, event_id):
            channel.basic_ack(delivery_tag=method.delivery_tag)
            return
        report = load_report(db, report_id)
        if report is None:
            logger.warning("Report %s no longer exists", report_id)
            channel.basic_ack(delivery_tag=method.delivery_tag)
            return
        # Show progress so the user can see the report is being built.
        set_status(db, report_id, "running", 10)

    try:
        with pool.connection() as db:
            report = load_report(db, report_id)
            rows = load_click_rows(db, report)
            set_status(db, report_id, "running", 60)

        # Build the file, save it, and only then mark the report ready.
        body, content_type, extension = build_file(report, rows)
        file_key = store_file(report, body, content_type, extension)

        with pool.connection() as db:
            with process_once(db, CONSUMER, event_id) as is_new:
                if is_new:
                    db.execute(
                        "UPDATE reports SET status = 'ready', progress = 100, "
                        "error = NULL, file_key = %s, updated_at = now() WHERE id = %s",
                        (file_key, report_id),
                    )
        if not is_new:
            channel.basic_ack(delivery_tag=method.delivery_tag)
            return

        publish_ready(report, file_key)
    # Any failure: retry through the TTL queues, or give up and mark the report failed.
    except Exception as error:
        failures = failure_count(properties) + 1
        retry_queue = retry_queue_for(failures)
        logger.exception(
            "Report %s failed (attempt %s/%s)", report_id, failures, MAX_RETRIES + 1
        )

        # Retries used up: record the failure and send the message to the dead-letter queue.
        if retry_queue is None:
            with pool.connection() as db:
                mark_failed(db, report_id, str(error)[:300])
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
            return

        with pool.connection() as db:
            set_status(db, report_id, "queued", 0, f"retrying after failure {failures}")
        # Put it in the next retry queue; it comes back to reports.build after the delay.
        queue.publish(
            "",
            retry_queue,
            envelope["type"],
            envelope["payload"],
            event_id=event_id,
            headers={"failures": failures},
        )
        channel.basic_ack(delivery_tag=method.delivery_tag)
        return

    channel.basic_ack(delivery_tag=method.delivery_tag)


def on_message(channel, method, properties, body):
    """Decode a delivery and hand it to the single-report handler."""
    try:
        envelope = parse_message(body)
        handle_report(channel, method, envelope, properties)
    except Exception:
        logger.exception("Ignoring malformed report message")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)


def main():
    """Start the report worker and consume until it is stopped."""
    logging.basicConfig(level=logging.INFO)
    channel = queue.connect()
    declare_topology()
    channel.basic_qos(prefetch_count=PREFETCH)
    channel.basic_consume(queue=REPORTS_QUEUE, on_message_callback=on_message)
    logger.info("report_worker waiting on %s", REPORTS_QUEUE)
    channel.start_consuming()


if __name__ == "__main__":
    main()
