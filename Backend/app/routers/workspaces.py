from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation

from app.core.access import require_company_role, require_workspace_role
from app.core.database import pool
from app.core.security import current_user
from app.schemas.models import WorkspaceCreate, WorkspaceMemberInput, WorkspaceMemberRole

router = APIRouter(prefix="/workspaces")


def _check_role_level(company_role, workspace_member_role):
    # A workspace role can never be higher than the person's company role.
    levels = {"viewer": 1, "member": 2, "coordinator": 3, "admin": 4}
    if levels.get(workspace_member_role, 0) > levels.get(company_role, 0):
        raise HTTPException(422, "workspace role cannot exceed company role")


def _eligible_user(db, user, email):
    # Only active, verified Members or Viewers of this company can be added.
    return db.execute(
        "SELECT id, role FROM users WHERE lower(email) = %s "
        "AND company_id = %s AND email_verified_at IS NOT NULL "
        "AND disabled_at IS NULL AND role IN ('member','viewer')",
        (email.lower(), user["company_id"]),
    ).fetchone()


@router.post("")
@require_company_role("coordinator", "admin")
def create_workspace(body: WorkspaceCreate, user=Depends(current_user)):
    try:
        with pool.connection() as db:
            # Create the workspace and make its creator the coordinator, in one transaction.
            workspace = db.execute(
                "INSERT INTO workspaces "
                "(company_id, name, description, created_by) "
                "VALUES (%s, %s, %s, %s) RETURNING *",
                (user["company_id"], body.name, body.description, user["id"]),
            ).fetchone()
            db.execute(
                "INSERT INTO workspace_members "
                "(workspace_id, user_id, role, added_by) "
                "VALUES (%s, %s, 'coordinator', %s)",
                (workspace["id"], user["id"], user["id"]),
            )
            # Add the people chosen in the form; any invalid one cancels the whole workspace.
            _add_initial_members(db, user, workspace["id"], body.members)
    # The same person was listed twice.
    except UniqueViolation:
        raise HTTPException(409, "a member is already in this workspace")
    return workspace


def _add_initial_members(db, user, workspace_id, members):
    for member in members:
        target = _eligible_user(db, user, member.email)
        if not target:
            raise HTTPException(422, "members must be active, verified users in this company")
        _check_role_level(target["role"], member.role)
        db.execute(
            "INSERT INTO workspace_members (workspace_id, user_id, role, added_by) "
            "VALUES (%s, %s, %s, %s)",
            (workspace_id, target["id"], member.role, user["id"]),
        )


@router.get("")
def list_workspaces(user=Depends(current_user)):
    with pool.connection() as db:
        # Only workspaces this user belongs to, and not archived ones.
        return db.execute(
            "SELECT w.id, w.name, w.description, w.created_at, wm.role, "
            "(SELECT count(*) FROM links l WHERE l.workspace_id = w.id "
            "AND l.deleted_at IS NULL) AS links_count, "
            "(SELECT count(*) FROM workspace_members m "
            "WHERE m.workspace_id = w.id) AS people_count "
            "FROM workspaces w JOIN workspace_members wm "
            "ON wm.workspace_id = w.id "
            "WHERE w.company_id = %s AND w.archived_at IS NULL "
            "AND wm.user_id = %s ORDER BY w.created_at DESC",
            (user["company_id"], user["id"]),
        ).fetchall()


@router.get("/{workspace_id}/members")
@require_workspace_role()
def list_workspace_members(workspace_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        return db.execute(
            "SELECT u.id, u.full_name, u.email, wm.role "
            "FROM workspaces w JOIN workspace_members wm ON wm.workspace_id = w.id "
            "JOIN users u ON u.id = wm.user_id WHERE w.id = %s "
            "AND w.company_id = %s AND u.company_id = w.company_id "
            "AND u.disabled_at IS NULL ORDER BY u.full_name",
            (workspace_id, user["company_id"]),
        ).fetchall()


@router.post("/{workspace_id}/members")
@require_workspace_role("coordinator")
def add_workspace_member(workspace_id: UUID, body: WorkspaceMemberInput,
                         user=Depends(current_user)):
    try:
        with pool.connection() as db:
            # Check the person really exists in this company before adding them.
            target = _eligible_user(db, user, body.email)
            if not target:
                raise HTTPException(422, "member must be active and verified in this company")
            _check_role_level(target["role"], body.role)
            db.execute(
                "INSERT INTO workspace_members (workspace_id, user_id, role, added_by) "
                "VALUES (%s, %s, %s, %s)",
                (workspace_id, target["id"], body.role, user["id"]),
            )
    except UniqueViolation:
        raise HTTPException(409, "user is already in this workspace")
    return {"message": "member added"}


@router.patch("/{workspace_id}/members/{user_id}")
@require_workspace_role("coordinator")
def update_workspace_member(workspace_id: UUID, user_id: UUID,
                            body: WorkspaceMemberRole,
                            user=Depends(current_user)):
    with pool.connection() as db:
        # Load the member's current roles; a coordinator's role is protected.
        target = db.execute(
            "SELECT wm.role, u.role AS company_role FROM workspace_members wm "
            "JOIN workspaces w ON w.id = wm.workspace_id "
            "JOIN users u ON u.id = wm.user_id WHERE wm.workspace_id = %s "
            "AND wm.user_id = %s AND w.company_id = %s "
            "AND u.company_id = w.company_id",
            (workspace_id, user_id, user["company_id"]),
        ).fetchone()
        if not target:
            raise HTTPException(404, "workspace member not found")
        # Coordinators cannot be changed or removed, so a workspace is never left without one.
        if target["role"] == "coordinator":
            raise HTTPException(403, "a workspace coordinator cannot be changed")
        _check_role_level(target["company_role"], body.role)
        db.execute(
            "UPDATE workspace_members SET role = %s "
            "WHERE workspace_id = %s AND user_id = %s "
            "AND EXISTS (SELECT 1 FROM workspaces w WHERE w.id = %s "
            "AND w.company_id = %s)",
            (body.role, workspace_id, user_id, workspace_id, user["company_id"]),
        )
    return {"message": "member role updated"}


@router.delete("/{workspace_id}/members/{user_id}")
@require_workspace_role("coordinator")
def remove_workspace_member(workspace_id: UUID, user_id: UUID,
                            user=Depends(current_user)):
    with pool.connection() as db:
        target = db.execute(
            "SELECT wm.role FROM workspace_members wm "
            "JOIN workspaces w ON w.id = wm.workspace_id "
            "WHERE wm.workspace_id = %s AND wm.user_id = %s "
            "AND w.company_id = %s",
            (workspace_id, user_id, user["company_id"]),
        ).fetchone()
        if not target:
            raise HTTPException(404, "workspace member not found")
        # Same rule when removing someone.
        if target["role"] == "coordinator":
            raise HTTPException(403, "a workspace coordinator cannot be removed")
        # Remove only a member of this company's workspace.
        db.execute(
            "DELETE FROM workspace_members WHERE workspace_id = %s AND user_id = %s "
            "AND EXISTS (SELECT 1 FROM workspaces w WHERE w.id = %s "
            "AND w.company_id = %s)",
            (workspace_id, user_id, workspace_id, user["company_id"]),
        )
    return {"message": "member removed"}


@router.post("/{workspace_id}/archive")
@require_workspace_role("coordinator")
def archive_workspace(workspace_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        # Archiving hides the workspace instead of deleting its links.
        db.execute(
            "UPDATE workspaces SET archived_at = now() "
            "WHERE id = %s AND company_id = %s AND archived_at IS NULL",
            (workspace_id, user["company_id"]),
        )
    return {"message": "workspace archived"}
