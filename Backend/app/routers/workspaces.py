from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation

from app.core.access import workspace_role
from app.core.database import pool
from app.core.security import current_user
from app.schemas.models import WorkspaceCreate, WorkspaceMemberInput, WorkspaceMemberRole

router = APIRouter(prefix="/workspaces")


def _require_coordinator(db, user, workspace_id):
    role = workspace_role(db, user, workspace_id)
    if role is None:
        raise HTTPException(404, "workspace not found")
    if role != "coordinator":
        raise HTTPException(403, "workspace coordinator role required")


def _check_role_level(company_role, workspace_member_role):
    levels = {"viewer": 1, "member": 2, "coordinator": 3, "admin": 4}
    if levels.get(workspace_member_role, 0) > levels.get(company_role, 0):
        raise HTTPException(422, "workspace role cannot exceed company role")


def _eligible_user(db, user, email):
    return db.execute(
        "SELECT id, role FROM users WHERE lower(email) = %s "
        "AND company_id = %s AND email_verified_at IS NOT NULL "
        "AND disabled_at IS NULL AND role IN ('member','viewer')",
        (email.lower(), user["company_id"]),
    ).fetchone()


@router.post("")
def create_workspace(body: WorkspaceCreate, user=Depends(current_user)):
    if user["role"] not in {"coordinator", "admin"}:
        raise HTTPException(403, "company coordinator or admin role required")
    try:
        with pool.connection() as db:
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
            _add_initial_members(db, user, workspace["id"], body.members)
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
        return db.execute(
            "SELECT w.id, w.name, w.description, w.created_at, wm.role "
            "FROM workspaces w JOIN workspace_members wm "
            "ON wm.workspace_id = w.id "
            "WHERE w.company_id = %s AND w.archived_at IS NULL "
            "AND wm.user_id = %s ORDER BY w.created_at DESC",
            (user["company_id"], user["id"]),
        ).fetchall()


@router.get("/{workspace_id}/members")
def list_workspace_members(workspace_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        if not workspace_role(db, user, workspace_id):
            raise HTTPException(404, "workspace not found")
        return db.execute(
            "SELECT u.id, u.full_name, u.email, wm.role "
            "FROM workspaces w JOIN workspace_members wm ON wm.workspace_id = w.id "
            "JOIN users u ON u.id = wm.user_id WHERE w.id = %s "
            "AND w.company_id = %s AND u.company_id = w.company_id "
            "AND u.disabled_at IS NULL ORDER BY u.full_name",
            (workspace_id, user["company_id"]),
        ).fetchall()


@router.post("/{workspace_id}/members")
def add_workspace_member(workspace_id: UUID, body: WorkspaceMemberInput,
                         user=Depends(current_user)):
    try:
        with pool.connection() as db:
            _require_coordinator(db, user, workspace_id)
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
def update_workspace_member(workspace_id: UUID, user_id: UUID,
                            body: WorkspaceMemberRole,
                            user=Depends(current_user)):
    with pool.connection() as db:
        _require_coordinator(db, user, workspace_id)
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
def remove_workspace_member(workspace_id: UUID, user_id: UUID,
                            user=Depends(current_user)):
    with pool.connection() as db:
        _require_coordinator(db, user, workspace_id)
        target = db.execute(
            "SELECT wm.role FROM workspace_members wm "
            "JOIN workspaces w ON w.id = wm.workspace_id "
            "WHERE wm.workspace_id = %s AND wm.user_id = %s "
            "AND w.company_id = %s",
            (workspace_id, user_id, user["company_id"]),
        ).fetchone()
        if not target:
            raise HTTPException(404, "workspace member not found")
        if target["role"] == "coordinator":
            raise HTTPException(403, "a workspace coordinator cannot be removed")
        db.execute(
            "DELETE FROM workspace_members WHERE workspace_id = %s AND user_id = %s "
            "AND EXISTS (SELECT 1 FROM workspaces w WHERE w.id = %s "
            "AND w.company_id = %s)",
            (workspace_id, user_id, workspace_id, user["company_id"]),
        )
    return {"message": "member removed"}


@router.post("/{workspace_id}/archive")
def archive_workspace(workspace_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        _require_coordinator(db, user, workspace_id)
        db.execute(
            "UPDATE workspaces SET archived_at = now() "
            "WHERE id = %s AND company_id = %s AND archived_at IS NULL",
            (workspace_id, user["company_id"]),
        )
    return {"message": "workspace archived"}
