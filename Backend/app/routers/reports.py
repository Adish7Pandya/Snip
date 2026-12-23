"""Request, list and download background click reports."""

import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response

from app.core import queue, storage
from app.core.access import workspace_role
from app.core.database import pool
from app.core.security import current_user
from app.schemas.models import ReportCreate

router = APIRouter(prefix="/reports")
logger = logging.getLogger(__name__)


# ---------- small helpers ----------
def find_recent_report(db, user, idempotency_key):
    """Return an earlier request with the same key inside 24 hours."""
    if not idempotency_key:
        return None
    return db.execute(
        "SELECT id, status, progress, file_format, created_at FROM reports "
        "WHERE requested_by = %s AND idempotency_key = %s "
        "AND created_at > now() - interval '24 hours' "
        "ORDER BY created_at DESC LIMIT 1",
        (user["id"], idempotency_key),
    ).fetchone()


def insert_report(db, body, user, idempotency_key):
    """Create the queued report row without building the file yet."""
    return db.execute(
        "INSERT INTO reports "
        "(workspace_id, requested_by, file_format, "
        "date_from, date_to, idempotency_key) "
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING "
        "id, status, progress, file_format, created_at",
        (
            body.workspace_id,
            user["id"],
            body.file_format,
            body.date_from,
            body.date_to,
            idempotency_key,
        ),
    ).fetchone()


def report_payload(body, row, user):
    """Build the event payload the report worker needs."""
    return {
        "company_id": str(user["company_id"]),
        "report_id": str(row["id"]),
        "workspace_id": str(body.workspace_id),
        "requested_by": str(user["id"]),
        "file_format": body.file_format,
        "date_from": body.date_from.isoformat(),
        "date_to": body.date_to.isoformat(),
    }


def mark_failed(db, report_id, message):
    """Keep a failed publish visible in the report list."""
    db.execute(
        "UPDATE reports SET status = 'failed', error = %s, updated_at = now() "
        "WHERE id = %s",
        (message, report_id),
    )


def is_expired(expires_at):
    """Return True once the seven-day download link has passed."""
    if expires_at is None:
        return False
    if getattr(expires_at, "tzinfo", None) is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at < datetime.now(timezone.utc)


# ---------- routes ----------
@router.post("", status_code=202)
def create_report(
    body: ReportCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user=Depends(current_user),
):
    """Queue a report and return immediately with its id."""
    # Reject impossible date ranges early.
    if body.date_from > body.date_to:
        raise HTTPException(422, "date_from must be on or before date_to")

    with pool.connection() as db:
        # Users can only report on workspaces they belong to.
        if not workspace_role(db, user, body.workspace_id):
            raise HTTPException(404, "workspace not found")
        # The same Idempotency-Key within 24 h returns the first report instead of making another.
        existing = find_recent_report(db, user, idempotency_key)
        if existing is not None:
            return {**dict(existing), "reused": True}
        row = insert_report(db, body, user, idempotency_key)

    # The row exists now; queue the heavy work for the report worker.
    payload = report_payload(body, row, user)
    try:
        queue.publish("", queue.REPORTS_QUEUE, "report.requested", payload)
    # If the queue is down, mark the report failed so the user sees it, then answer 503.
    except Exception:
        logger.exception("Could not queue report %s", row["id"])
        with pool.connection() as db:
            mark_failed(db, row["id"], "report queue is unavailable")
        raise HTTPException(503, "report queue is unavailable")

    return {**dict(row), "reused": False}


@router.get("")
def list_reports(user=Depends(current_user)):
    """Return the signed-in user's reports with status and progress."""
    with pool.connection() as db:
        return db.execute(
            "SELECT r.id, r.workspace_id, r.file_format, r.date_from, r.date_to, "
            "r.status, r.progress, r.error, r.created_at, r.expires_at "
            "FROM reports r JOIN workspaces w ON w.id = r.workspace_id "
            "WHERE r.requested_by = %s AND w.company_id = %s "
            "ORDER BY r.created_at DESC",
            (user["id"], user["company_id"]),
        ).fetchall()


@router.get("/{report_id}/download")
def download_report(report_id: UUID, user=Depends(current_user)):
    """Return the finished file, or 410 when its seven-day link expired."""
    with pool.connection() as db:
        row = db.execute(
            "SELECT r.* FROM reports r "
            "JOIN workspaces w ON w.id = r.workspace_id "
            "WHERE r.id = %s AND r.requested_by = %s AND w.company_id = %s",
            (report_id, user["id"], user["company_id"]),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "report not found")
    # Order matters: missing is 404, expired is 410, still building is 409.
    if is_expired(row["expires_at"]):
        raise HTTPException(410, "report link has expired")
    if row["status"] != "ready" or not row["file_key"]:
        raise HTTPException(409, "report is not ready yet")

    try:
        body, content_type = storage.read_report_file(
            row["file_key"], row["file_format"]
        )
    except storage.ReportStorageError as error:
        logger.exception("Could not read report %s", report_id)
        raise HTTPException(503, str(error)) from error

    # A short name so the downloaded file is easy to recognise.
    filename = f"snip-report-{str(row['id'])[:8]}.{row['file_format']}"
    return Response(
        content=body,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
