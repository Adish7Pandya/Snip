"""Create and manage short links inside workspaces."""

import logging
import re
import secrets
import string
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.errors import UniqueViolation

from app.core.access import (ensure_can_edit, get_visible_link, require_workspace_role,
                             workspace_role)
from app.core.database import pool
from app.core.security import current_user
from app.core.storage import QRStorageError, get_qr_image
from app.schemas.models import LinkCreate, LinkUpdate
from app.services.trash import publish_trash_message

router = APIRouter(prefix="/links")
BASE62 = string.ascii_letters + string.digits
logger = logging.getLogger(__name__)

# AC5: words that would clash with app or API paths.
RESERVED_ALIASES = {"admin", "api", "app", "auth", "login", "logout", "signup", "home",
                    "links", "workspaces", "reports", "notifications", "people", "invites",
                    "invite", "console", "static", "assets", "help", "settings", "docs",
                    "verify", "reset", "forgot", "magic", "preview", "health"}


def _check_alias(alias, role):
    if not re.fullmatch(r"[A-Za-z0-9-]{1,40}", alias):
        raise HTTPException(422, "Aliases use letters, numbers and hyphens, up to 40 characters")
    if alias.lower() in RESERVED_ALIASES:
        raise HTTPException(422, f"snip.to/{alias} is a reserved word")
    if len(alias) <= 3 and role != "coordinator":
        raise HTTPException(422, "Short aliases are for Coordinators")


def _new_code():
    # 7 random letters/digits: 62^7 possible codes, hard to guess.
    return "".join(secrets.choice(BASE62) for _ in range(7))


def _valid_destination(destination):
    try:
        # Only http(s) with a host: this blocks javascript: and other unsafe links.
        parsed = urlparse(destination)
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        return False


@router.post("")
def create_link(body: LinkCreate, user=Depends(current_user)):
    # Refuse unsafe destinations before touching the database.
    if not _valid_destination(body.destination):
        raise HTTPException(422, "destination must be an HTTP or HTTPS URL")
    with pool.connection() as db:
        # Viewers can read links but must not create them.
        role = workspace_role(db, user, body.workspace_id)
        if role is None:
            raise HTTPException(404, "workspace not found")
        if role not in {"coordinator", "member"}:
            raise HTTPException(403, "workspace member or coordinator role required")

    alias = (body.alias or "").strip()
    if alias:
        _check_alias(alias, role)
    # If two links happen to pick the same code, try again with a new one.
    for attempt in range(5):
        try:
            with pool.connection() as db:
                # Save the new link with a random short code.
                return db.execute(
                    "INSERT INTO links "
                    "(workspace_id, owner_id, code, destination, title) "
                    "VALUES (%s, %s, %s, %s, %s) RETURNING *",
                    (body.workspace_id, user["id"],
                     alias or _new_code(), body.destination, body.title),
                ).fetchone()
        except UniqueViolation:
            # Codes of links in Trash stay reserved too.
            if alias:
                raise HTTPException(409, f"snip.to/{alias} is already taken")
            if attempt == 4:
                raise HTTPException(503, "could not generate a unique short code")


@router.get("")
@require_workspace_role()
def list_links(workspace_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        # Only live links (not in Trash) of this workspace and company.
        return db.execute(
            "SELECT l.id, l.code, l.title, l.destination, l.created_at, "
            "l.owner_id, u.full_name AS owner_name, "
            "(u.disabled_at IS NOT NULL) AS owner_disabled, "
            "(SELECT count(*) FROM clicks c WHERE c.link_id = l.id "
            "AND c.clicked_at > now() - interval '30 days') AS clicks_30d FROM links l "
            "JOIN workspaces w ON w.id = l.workspace_id "
            "JOIN users u ON u.id = l.owner_id AND u.company_id = w.company_id "
            "WHERE w.company_id = %s AND l.workspace_id = %s "
            "AND l.deleted_at IS NULL "
            "ORDER BY l.created_at DESC",
            (user["company_id"], workspace_id),
        ).fetchall()


@router.get("/trash")
@require_workspace_role()
def list_trash(workspace_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        # Trash view: deleted links still inside the 30-day restore window.
        return db.execute(
            "SELECT l.id, l.workspace_id, l.code, l.title, l.destination, "
            "l.owner_id, l.created_at, l.deleted_at, u.full_name AS owner_name, "
            "d.full_name AS deleted_by_name "
            "FROM links l JOIN workspaces w ON w.id = l.workspace_id "
            "JOIN users u ON u.id = l.owner_id "
            "LEFT JOIN users d ON d.id = l.deleted_by "
            "WHERE l.workspace_id = %s AND w.company_id = %s "
            "AND l.deleted_at IS NOT NULL "
            "AND l.deleted_at > now() - interval '30 days' "
            "ORDER BY l.deleted_at DESC",
            (workspace_id, user["company_id"]),
        ).fetchall()


@router.get("/{link_id}")
def get_link(link_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        return get_visible_link(db, user, link_id)


@router.get("/{link_id}/qr.{file_format}")
def get_link_qr(link_id: UUID, file_format: Literal["png", "svg"],
                user=Depends(current_user)):
    with pool.connection() as db:
        link = get_visible_link(db, user, link_id)
    try:
        image = get_qr_image(
            user["company_id"], link["id"], link["code"], file_format
        )
    except QRStorageError as error:
        logger.exception("Could not load QR image for link %s", link_id)
        raise HTTPException(503, str(error)) from error
    # Tell the browser which image format it is getting.
    content_type = "image/png" if file_format == "png" else "image/svg+xml"
    return Response(content=image, media_type=content_type)


@router.patch("/{link_id}")
def update_link(link_id: UUID, body: LinkUpdate, user=Depends(current_user)):
    values = body.model_dump(exclude_unset=True)
    with pool.connection() as db:
        # First check the user can see the link, then that they may edit it.
        link = get_visible_link(db, user, link_id)
        role = workspace_role(db, user, link["workspace_id"])
        ensure_can_edit(user, link, role)

        # Build the UPDATE from only the fields that were sent.
        updates = []
        params = []
        if values.get("destination") is not None:
            if not _valid_destination(values["destination"]):
                raise HTTPException(422, "destination must be an HTTP or HTTPS URL")
            updates.append("destination = %s")
            params.append(values["destination"])
        if values.get("title") is not None:
            updates.append("title = %s")
            params.append(values["title"])
        if values.get("owner_id") is not None:
            if role != "coordinator":
                raise HTTPException(403, "only a coordinator can change the owner")
            owner = db.execute(
                "SELECT 1 FROM workspace_members wm JOIN users u ON u.id = wm.user_id "
                "WHERE wm.workspace_id = %s AND u.id = %s AND u.disabled_at IS NULL "
                "AND wm.role IN ('coordinator', 'member')",
                (link["workspace_id"], values["owner_id"]),
            ).fetchone()
            if not owner:
                raise HTTPException(422, "new owner must be a member of this workspace")
            updates.append("owner_id = %s")
            params.append(values["owner_id"])
        if not updates:
            return link

        params.extend([link_id, user["company_id"]])
        return db.execute(
            "UPDATE links SET " + ", ".join(updates) +
            ", updated_at = now() WHERE id = %s AND EXISTS ("
            "SELECT 1 FROM workspaces w WHERE w.id = links.workspace_id "
            "AND w.company_id = %s) RETURNING *",
            params,
        ).fetchone()


@router.delete("/{link_id}")
def delete_link(link_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        link = get_visible_link(db, user, link_id)
        role = workspace_role(db, user, link["workspace_id"])
        ensure_can_edit(user, link, role)
        # Soft delete: keep the row so it can be restored; RETURNING gives the exact time for the erase message.
        trashed = db.execute(
            "UPDATE links SET deleted_at = now(), deleted_by = %s "
            "WHERE id = %s AND deleted_at IS NULL RETURNING deleted_at",
            (user["id"], link_id),
        ).fetchone()

    # Start the 30-day countdown; the erase worker deletes the link when it ends.
    if trashed:
        publish_trash_message(user["company_id"], link_id, trashed["deleted_at"])
    return {"message": "link moved to trash"}


@router.post("/{link_id}/restore")
def restore_link(link_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        # Only links still inside the 30-day Trash window can come back.
        link = db.execute(
            "SELECT l.* FROM links l JOIN workspaces w ON w.id = l.workspace_id "
            "WHERE l.id = %s AND w.company_id = %s "
            "AND l.deleted_at IS NOT NULL "
            "AND l.deleted_at > now() - interval '30 days'",
            (link_id, user["company_id"]),
        ).fetchone()
        if not link:
            raise HTTPException(404, "link not found in trash")
        role = workspace_role(db, user, link["workspace_id"])
        ensure_can_edit(user, link, role)
        db.execute(
            "UPDATE links SET deleted_at = NULL, deleted_by = NULL "
            "WHERE id = %s",
            (link_id,),
        )
    return {"message": "link restored"}
