import hashlib
import json
import secrets
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation

from app.core import queue
from app.core.access import require_company_role
from app.core.database import pool
from app.core.queue import EMAIL_QUEUE
from app.core.rate_limit import check_daily_limit
from app.core.security import current_user, hash_password, start_session
from app.schemas.models import InviteAccept, InviteCreate
from app.services import mailer
from app.services.email_queue import queue_email, priority_for

router = APIRouter()


def invite_hash(token):
    # Store only the hash of the invite token, so a database leak cannot be used to sign in.
    return hashlib.sha256(token.encode()).hexdigest()


def send_invite(db, user_id, email, company_id, tasks, hours=24):
    # A one-time invite token, valid for 24, 48 or 168 hours.
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO invites "
        "(user_id, token_hash, expires_at) "
        "VALUES (%s, %s, now() + make_interval(hours => %s))",
        (user_id, invite_hash(token), hours),
    )
    # Queue the email; if RabbitMQ is down, send it the old way so invites still work.
    job = {"company_id": str(company_id), "email": email, "token": token}
    if not queue_email("invite", job, priority=1):
        tasks.add_task(mailer.send_invite, email, token)


@router.post("/admin/users")
@require_company_role("admin")
def invite_user(body: InviteCreate, tasks: BackgroundTasks, user=Depends(current_user)):
    email = body.email.lower()
    with pool.connection() as db:
        # Invites must use the company's own email domain, so outsiders cannot join.
        company = db.execute(
            "SELECT domain FROM companies WHERE id = %s",
            (user["company_id"],),
        ).fetchone()
        if "@" not in email or email.split("@")[-1] != company["domain"]:
            raise HTTPException(422, f"Invites must use @{company['domain']}")
        try:
            # Create the user as unverified with a random password; accepting the invite proves their email.
            invited = db.execute(
                "INSERT INTO users "
                "(company_id, full_name, email, password_hash, role) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id, email",
                (
                    user["company_id"],
                    body.full_name,
                    email,
                    hash_password(secrets.token_urlsafe(32)),
                    body.role,
                ),
            ).fetchone()
            send_invite(db, invited["id"], invited["email"], user["company_id"], tasks,
                        body.expires_hours)
        # This email already has an account.
        except UniqueViolation:
            raise HTTPException(409, "user already exists")
    return {"message": "invite sent"}


@router.get("/admin/users")
@require_company_role("admin")
def list_invites(user=Depends(current_user)):
    with pool.connection() as db:
        # Only users who have not accepted yet count as pending invites.
        return db.execute(
            "SELECT DISTINCT ON (u.id) u.id, u.full_name, u.email, u.role, "
            "i.expires_at, i.used_at, i.revoked_at, "
            "(i.expires_at <= now()) AS expired "
            "FROM users u JOIN invites i ON i.user_id = u.id "
            "WHERE u.company_id = %s AND u.email_verified_at IS NULL "
            "ORDER BY u.id, i.expires_at DESC",
            (user["company_id"],),
        ).fetchall()


@router.post("/admin/users/{user_id}/resend")
@require_company_role("admin")
def resend_invite(user_id: UUID, tasks: BackgroundTasks, expires_hours: int = 24,
                  user=Depends(current_user)):
    if expires_hours not in {24, 48, 168}:
        raise HTTPException(422, "expires_hours must be 24, 48 or 168")
    with pool.connection() as db:
        # Find the pending user, then cancel their old invite so only the newest link works.
        invited = db.execute(
            "SELECT id, email FROM users "
            "WHERE id = %s AND company_id = %s "
            "AND email_verified_at IS NULL",
            (user_id, user["company_id"]),
        ).fetchone()
        if not invited:
            raise HTTPException(404, "invited user not found")
        # AC3: at most 5 resends per person per day.
        wait = check_daily_limit(f"resend:{invited['id']}", 5, 24 * 60 * 60)
        if wait:
            raise HTTPException(429, "Resend limit reached (5 per day)",
                                headers={"Retry-After": str(wait)})

        db.execute(
            "UPDATE invites SET revoked_at = now() "
            "WHERE user_id = %s AND used_at IS NULL AND revoked_at IS NULL",
            (invited["id"],),
        )
        send_invite(db, invited["id"], invited["email"], user["company_id"], tasks,
                    expires_hours)
    return {"message": "invite resent"}


def check_invite(db, token):
    """Return the invite if it can still be used, else 410 with the reason."""
    # Lock the invite row (FOR UPDATE) so two clicks cannot both use it.
    invite = db.execute(
        "SELECT i.id, i.user_id, i.used_at, i.revoked_at, "
        "(i.expires_at <= now()) AS expired, u.email, u.full_name, u.role, "
        "c.name AS company_name "
        "FROM invites i JOIN users u ON u.id = i.user_id "
        "JOIN companies c ON c.id = u.company_id "
        "WHERE i.token_hash = %s FOR UPDATE OF i",
        (invite_hash(token),),
    ).fetchone()
    if not invite:
        raise HTTPException(410, "This is an invalid link")
    if invite["used_at"]:
        raise HTTPException(410, "This invite was already used")
    if invite["revoked_at"]:
        # A newer live invite means "replaced"; none means the admin cancelled it.
        newer = db.execute(
            "SELECT 1 FROM invites WHERE user_id = %s AND revoked_at IS NULL",
            (invite["user_id"],),
        ).fetchone()
        raise HTTPException(410, "This invite was replaced by a newer one" if newer
                            else "This invite was cancelled")
    if invite["expired"]:
        raise HTTPException(410, "Invite expired. Ask your admin to resend")
    return invite


@router.get("/invites/{token}")
def preview_invite(token: str):
    """Check the link without using it, so the set-password page can show the email."""
    with pool.connection() as db:
        invite = check_invite(db, token)
    return {key: invite[key] for key in ("email", "full_name", "role", "company_name")}


@router.post("/invites/{token}/accept")
def accept_invite(token: str, body: InviteAccept, response: Response):
    password_hash = hash_password(body.password)
    with pool.connection() as db:
        invite = check_invite(db, token)
        db.execute("UPDATE invites SET used_at = now() WHERE id = %s", (invite["id"],))
        db.execute(
            "UPDATE users SET email_verified_at = now(), password_hash = %s WHERE id = %s",
            (password_hash, invite["user_id"]),
        )
    # Accepting the invite proves the email, so sign them in straight away.
    return start_session(response, invite["user_id"])


@router.post("/admin/users/{user_id}/revoke")
@require_company_role("admin")
def revoke_invite(user_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        revoked = db.execute(
            "UPDATE invites i SET revoked_at = now() FROM users u "
            "WHERE i.user_id = u.id AND u.id = %s AND u.company_id = %s "
            "AND u.email_verified_at IS NULL "
            "AND i.used_at IS NULL AND i.revoked_at IS NULL RETURNING i.id",
            (user_id, user["company_id"]),
        ).fetchall()
    if not revoked:
        raise HTTPException(404, "no pending invite for this user")
    return {"message": "invite revoked"}


# The newest attempt for each email, joined with the email it belongs to.
LATEST_EMAIL_ROWS = (
    "SELECT DISTINCT ON (a.event_id) a.id, a.event_id, e.template, e.recipient, "
    "a.attempt, a.status, a.last_response, a.next_attempt_at, e.payload, "
    "a.created_at, a.updated_at "
    "FROM email_attempts a JOIN emails e ON e.event_id = a.event_id "
    "WHERE e.company_id = %s "
    "ORDER BY a.event_id, a.updated_at DESC"
)


@router.get("/admin/emails")
@require_company_role("admin")
def list_email_log(user=Depends(current_user)):
    """Show the latest state of each recent email, newest first (admin only)."""
    with pool.connection() as db:
        rows = db.execute(
            "SELECT id, event_id, template, recipient, attempt, status, "
            "last_response, next_attempt_at, created_at, updated_at "
            f"FROM ({LATEST_EMAIL_ROWS}) latest ORDER BY updated_at DESC LIMIT 100",
            (user["company_id"],),
        ).fetchall()
    return [{**row, "priority": priority_for(row["template"])} for row in rows]


def new_invite_payload(company_id, recipient):
    """Build a fresh invite job for a failed invite email."""
    with pool.connection() as db:
        invited = db.execute(
            "SELECT id FROM users WHERE email = %s AND company_id = %s "
            "AND email_verified_at IS NULL",
            (recipient, company_id),
        ).fetchone()
        if not invited:
            return None
        token = secrets.token_urlsafe(32)
        db.execute("UPDATE invites SET revoked_at = now() WHERE user_id = %s "
                   "AND used_at IS NULL AND revoked_at IS NULL", (invited["id"],))
        db.execute("INSERT INTO invites (user_id, token_hash, expires_at) "
                   "VALUES (%s, %s, now() + interval '24 hours')",
                   (invited["id"], invite_hash(token)))
    return {"company_id": str(company_id), "email": recipient, "token": token}


def retry_payload(row, company_id):
    if row["payload"] is None and row["template"] == "invite":
        return new_invite_payload(company_id, row["recipient"])
    return row["payload"]


def republish_email(row):
    """Put a failed email back on email.send with the SAME event_id."""
    queue.publish(
        "",
        EMAIL_QUEUE,
        row["template"],
        row["payload"],
        priority=priority_for(row["template"]),
        event_id=row["event_id"],
    )


@router.post("/admin/emails/retry-failed")
@require_company_role("admin")
def retry_all_failed(user=Depends(current_user)):
    """Retry every email whose latest state is failed (admin only)."""
    with pool.connection() as db:
        rows = db.execute(
            f"SELECT * FROM ({LATEST_EMAIL_ROWS}) latest "
            "WHERE status = 'failed'",
            (user["company_id"],),
        ).fetchall()

    count = 0
    for row in rows:
        payload = retry_payload(row, user["company_id"])
        if payload is not None:
            republish_email({**row, "payload": payload})
            count += 1
    return {"message": f"queued {count} retries", "count": count}


@router.post("/admin/emails/{email_id}/retry")
@require_company_role("admin")
def retry_email(email_id: UUID, user=Depends(current_user)):
    """Retry one failed email with the same event_id (admin only)."""
    with pool.connection() as db:
        found = db.execute(
            "SELECT a.event_id FROM email_attempts a "
            "JOIN emails e ON e.event_id = a.event_id "
            "WHERE a.id = %s AND e.company_id = %s",
            (email_id, user["company_id"]),
        ).fetchone()
        if found is None:
            raise HTTPException(404, "email log row not found")
        # Look at the newest attempt: only a failed email may be retried.
        row = db.execute(
            "SELECT a.event_id, a.status, e.template, e.payload, e.recipient "
            "FROM email_attempts a JOIN emails e ON e.event_id = a.event_id "
            "WHERE a.event_id = %s ORDER BY a.updated_at DESC LIMIT 1",
            (found["event_id"],),
        ).fetchone()

    if row["status"] != "failed":
        raise HTTPException(409, "only failed emails can be retried")
    payload = retry_payload(row, user["company_id"])
    if payload is None:
        raise HTTPException(422, "this email has no saved data to retry")
    republish_email({**row, "payload": payload})
    return {"message": "email retry queued"}
