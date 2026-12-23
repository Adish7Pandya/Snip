from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.core import queue
from app.core.access import ensure_can_edit, get_visible_link, workspace_role
from app.core.database import pool
from app.core.queue import EVENTS_EXCHANGE
from app.core.security import current_user
from app.schemas.models import ShareCreate

router = APIRouter()


def _editable_link(db, user, link_id):
    # Only people who can edit a link may manage who it is shared with.
    link = get_visible_link(db, user, link_id)
    role = workspace_role(db, user, link["workspace_id"])
    ensure_can_edit(user, link, role)
    return link


@router.post("/links/{link_id}/shares")
def create_share(link_id: UUID, body: ShareCreate, user=Depends(current_user)):
    # Sharing lasts 7 days, 30 days, or until removed (null).
    if body.days not in {None, 7, 30}:
        raise HTTPException(422, "days must be 7, 30, or null")
    with pool.connection() as db:
        link = _editable_link(db, user, link_id)
        role = workspace_role(db, user, link["workspace_id"])
        # Links are shared only with Viewers of the same company.
        target = db.execute(
            "SELECT id, full_name, email, email_verified_at FROM users "
            "WHERE lower(email) = %s AND company_id = %s "
            "AND role = 'viewer' AND disabled_at IS NULL",
            (body.email.lower(), user["company_id"]),
        ).fetchone()
        # An invited Viewer who has not accepted yet cannot receive shares.
        if target and target["email_verified_at"] is None:
            raise HTTPException(
                422,
                "Viewer has not accepted their invite",
            )
        # Members belong in the workspace; sharing is for outside Viewers.
        if not target:
            other = db.execute(
                "SELECT role FROM users WHERE lower(email) = %s AND company_id = %s",
                (body.email.lower(), user["company_id"]),
            ).fetchone()
            if other and other["role"] in ("member", "coordinator"):
                raise HTTPException(422, "Add Members to the workspace instead")
            message = (
                "Add Members to the workspace instead"
                if role == "member"
                else "target must be an active, verified Viewer in your company"
            )
            raise HTTPException(422, message)
        # Sharing again just updates the end date (upsert).
        db.execute(
            "INSERT INTO link_shares (link_id, user_id, shared_by, expires_at) "
            "VALUES (%s, %s, %s, CASE WHEN %s::int IS NULL THEN NULL "
            "ELSE now() + make_interval(days => %s) END) "
            "ON CONFLICT (link_id, user_id) DO UPDATE SET "
            "shared_by = EXCLUDED.shared_by, expires_at = EXCLUDED.expires_at, "
            "created_at = now()",
            (link_id, target["id"], user["id"], body.days, body.days),
        )

    # The workers send the email and create the in-app notification.
    queue.publish(
        EVENTS_EXCHANGE,
        "link.shared",
        "link.shared",
        {
            "company_id": str(user["company_id"]),
            "actor_id": str(user["id"]),
            "link_id": str(link_id),
            "link_title": link["title"] or link["code"],
            "shared_with_user_id": str(target["id"]),
            "shared_with_email": target["email"],
            "shared_with_name": target["full_name"],
            "shared_by_name": user["full_name"],
        },
    )
    return {"message": "link shared"}


@router.get("/links/{link_id}/shares")
def list_shares(link_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        _editable_link(db, user, link_id)
        # Show only shares that have not expired.
        return db.execute(
            "SELECT u.id AS user_id, u.full_name, u.email, "
            "s.expires_at AS ends, sharer.full_name AS shared_by "
            "FROM link_shares s JOIN users u ON u.id = s.user_id "
            "JOIN links l ON l.id = s.link_id "
            "JOIN workspaces w ON w.id = l.workspace_id "
            "JOIN users sharer ON sharer.id = s.shared_by "
            "WHERE s.link_id = %s AND w.company_id = %s "
            "AND u.company_id = w.company_id AND sharer.company_id = w.company_id "
            "AND u.disabled_at IS NULL "
            "AND (s.expires_at IS NULL OR s.expires_at > now()) "
            "ORDER BY s.created_at DESC",
            (link_id, user["company_id"]),
        ).fetchall()


@router.delete("/links/{link_id}/shares/{user_id}")
def delete_share(link_id: UUID, user_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        _editable_link(db, user, link_id)
        # Delete only if the target is in the same company.
        deleted = db.execute(
            "DELETE FROM link_shares s USING users u "
            "WHERE s.link_id = %s AND s.user_id = u.id AND u.id = %s "
            "AND u.company_id = %s RETURNING s.user_id",
            (link_id, user_id, user["company_id"]),
        ).fetchone()
        if not deleted:
            raise HTTPException(404, "share not found")
    return {"message": "share removed"}


@router.get("/shared-with-me")
def shared_with_me(user=Depends(current_user)):
    with pool.connection() as db:
        # Links others shared with me that are still alive and in date.
        return db.execute(
            "SELECT l.id, l.workspace_id, l.code, l.title, l.destination, l.created_at, "
            "w.name AS workspace_name, sharer.full_name AS shared_by, "
            "s.created_at AS shared_at, "
            "(SELECT count(*) FROM clicks c WHERE c.link_id = l.id "
            "AND c.clicked_at > now() - interval '30 days') AS clicks_30d, "
            "s.expires_at AS access_ends FROM link_shares s "
            "JOIN links l ON l.id = s.link_id "
            "JOIN workspaces w ON w.id = l.workspace_id "
            "JOIN users recipient ON recipient.id = s.user_id "
            "JOIN users sharer ON sharer.id = s.shared_by "
            "WHERE s.user_id = %s AND w.company_id = %s "
            "AND recipient.company_id = w.company_id "
            "AND sharer.company_id = w.company_id "
            "AND l.deleted_at IS NULL "
            "AND (s.expires_at IS NULL OR s.expires_at > now()) "
            "ORDER BY s.created_at DESC",
            (user["id"], user["company_id"]),
        ).fetchall()
