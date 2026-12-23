"""Read and update in-app notifications for the signed-in user."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.database import pool
from app.core.security import current_user
from app.services.email_queue import SECURITY_TEMPLATES

router = APIRouter()

# The title depends only on the event type, so it lives here and not in every row.
TITLES = {
    "link.shared": "A link was shared with you",
    "report.ready": "Your report is ready",
}


class PrefUpdate(BaseModel):
    event_type: str
    in_app: bool = True
    email: bool = True


@router.get("/notifications")
def list_notifications(user=Depends(current_user)):
    """Return the newest notifications and the unread count."""
    with pool.connection() as db:
        # Latest 50 notifications for this user only.
        rows = db.execute(
            "SELECT id, type, body, link, read_at, created_at "
            "FROM notifications WHERE user_id = %s "
            "ORDER BY created_at DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
        # Count unread ones separately for the bell badge.
        unread = db.execute(
            "SELECT count(*) AS total FROM notifications "
            "WHERE user_id = %s AND read_at IS NULL",
            (user["id"],),
        ).fetchone()
    items = [{**row, "title": TITLES.get(row["type"], "Notification")} for row in rows]
    return {"unread_count": int(unread["total"]), "items": items}


@router.post("/notifications/read-all", status_code=204)
def mark_all_read(user=Depends(current_user)):
    """Mark every notification for this user as read."""
    with pool.connection() as db:
        # Only touch this user's unread rows.
        db.execute(
            "UPDATE notifications SET read_at = now() "
            "WHERE user_id = %s AND read_at IS NULL",
            (user["id"],),
        )
    return None


@router.put("/notifications/prefs")
def update_prefs(body: PrefUpdate, user=Depends(current_user)):
    """Save whether this event type should appear in app or by email."""
    # Security emails (codes, reset links) can never be turned off.
    if body.event_type in SECURITY_TEMPLATES and not body.email:
        raise HTTPException(422, "security emails cannot be turned off")
    with pool.connection() as db:
        # Upsert: one preference row per user and event type.
        db.execute(
            "INSERT INTO notification_prefs (user_id, event_type, in_app, email) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (user_id, event_type) DO UPDATE "
            "SET in_app = EXCLUDED.in_app, email = EXCLUDED.email",
            (user["id"], body.event_type, body.in_app, body.email),
        )
    return {"message": "preferences saved"}
