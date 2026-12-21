import hashlib
import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation

from app.core.database import pool
from app.core.security import current_user, hash_password, start_session
from app.schemas.models import InviteCreate
from app.services import mailer

router = APIRouter()


def invite_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def require_admin(user):
    if user["role"] != "admin":
        raise HTTPException(403, "admin role required")


def send_invite(db, user_id, email, tasks):
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO invites "
        "(user_id, token_hash, expires_at) "
        "VALUES (%s, %s, now() + interval '24 hours')",
        (user_id, invite_hash(token)),
    )
    tasks.add_task(mailer.send_invite, email, token)


@router.post("/admin/users")
def invite_user(body: InviteCreate, tasks: BackgroundTasks, user=Depends(current_user)):
    require_admin(user)
    email = body.email.lower()
    with pool.connection() as db:
        company = db.execute(
            "SELECT domain FROM companies WHERE id = %s",
            (user["company_id"],),
        ).fetchone()
        if "@" not in email or email.split("@")[-1] != company["domain"]:
            raise HTTPException(422, "invite email must use your company domain")
        try:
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
            send_invite(db, invited["id"], invited["email"], tasks)
        except UniqueViolation:
            raise HTTPException(409, "user already exists")
    return {"message": "invite sent"}


@router.get("/admin/users")
def list_invites(user=Depends(current_user)):
    require_admin(user)
    with pool.connection() as db:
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
def resend_invite(user_id: str, tasks: BackgroundTasks,
                  user=Depends(current_user)):
    require_admin(user)
    with pool.connection() as db:
        invited = db.execute(
            "SELECT id, email FROM users "
            "WHERE id = %s AND company_id = %s "
            "AND email_verified_at IS NULL",
            (user_id, user["company_id"]),
        ).fetchone()
        if not invited:
            raise HTTPException(404, "invited user not found")

        db.execute(
            "UPDATE invites SET revoked_at = now() "
            "WHERE user_id = %s AND used_at IS NULL AND revoked_at IS NULL",
            (invited["id"],),
        )
        send_invite(db, invited["id"], invited["email"], tasks)
    return {"message": "invite resent"}


@router.get("/invites/{token}")
def accept_invite(token: str, response: Response):
    with pool.connection() as db:
        invite = db.execute(
            "SELECT i.id, i.user_id, i.used_at, i.revoked_at, "
            "(i.expires_at <= now()) AS expired "
            "FROM invites i WHERE i.token_hash = %s FOR UPDATE",
            (invite_hash(token),),
        ).fetchone()
        if not invite:
            raise HTTPException(410, "invite is invalid")
        if invite["revoked_at"]:
            raise HTTPException(410, "invite already replaced")
        if invite["used_at"]:
            raise HTTPException(410, "invite already used")
        if invite["expired"]:
            raise HTTPException(410, "invite expired")

        db.execute(
            "UPDATE invites SET used_at = now() WHERE id = %s",
            (invite["id"],),
        )
        db.execute(
            "UPDATE users SET email_verified_at = now() WHERE id = %s",
            (invite["user_id"],),
        )
    return start_session(response, invite["user_id"])
