from functools import wraps

from fastapi import HTTPException

from app.core.database import pool


def workspace_role(db, user, workspace_id):
    # Find this user's role in the workspace, only inside their own company.
    row = db.execute(
        "SELECT wm.role FROM workspace_members wm "
        "JOIN workspaces w ON w.id = wm.workspace_id "
        "WHERE wm.workspace_id = %s AND wm.user_id = %s "
        "AND w.company_id = %s AND w.archived_at IS NULL",
        (workspace_id, user["id"], user["company_id"]),
    ).fetchone()
    # A disabled account has no role anywhere.
    return row["role"] if row and not user.get("disabled_at") else None


def get_visible_link(db, user, link_id):
    # A disabled user can see nothing.
    if user.get("disabled_at"):
        raise HTTPException(404, "link not found")
    # A link is visible to workspace members, or to someone it was shared with (if not expired).
    link = db.execute(
        "SELECT l.* FROM links l JOIN workspaces w ON w.id = l.workspace_id "
        "WHERE l.id = %s AND w.company_id = %s "
        "AND l.deleted_at IS NULL "
        "AND ("
        "EXISTS (SELECT 1 FROM workspace_members wm "
        "WHERE wm.workspace_id = l.workspace_id AND wm.user_id = %s "
        "AND w.archived_at IS NULL) "
        "OR EXISTS (SELECT 1 FROM link_shares s "
        "WHERE s.link_id = l.id AND s.user_id = %s "
        "AND (s.expires_at IS NULL OR s.expires_at > now())))",
        (link_id, user["company_id"], user["id"], user["id"]),
    ).fetchone()
    # 404, not 403, so outsiders cannot even tell the link exists.
    if not link:
        raise HTTPException(404, "link not found")
    return link


def ensure_can_edit(user, link, role):
    # Coordinators can edit everything; members only their own links.
    if role == "coordinator":
        return
    if role == "member" and link["owner_id"] == user["id"]:
        return
    # Everyone else (viewers, other members) is refused.
    raise HTTPException(403, "you cannot edit this link")


# ---------- decorators: put the role rule right above the route ----------
def require_company_role(*allowed_roles):
    """Decorator: only users with one of these company roles may call the route.

    Use it under @router.get(...). The route must take `user=Depends(current_user)`.
    Example:  @require_company_role("admin")
    """

    def decorator(route):
        @wraps(route)  # keeps the route's signature so FastAPI still sees its arguments
        def wrapper(*args, **kwargs):
            # Stop early with 403 if the signed-in user has the wrong company role.
            if kwargs["user"]["role"] not in allowed_roles:
                raise HTTPException(403, " or ".join(allowed_roles) + " role required")
            return route(*args, **kwargs)

        return wrapper

    return decorator


def require_workspace_role(*allowed_roles):
    """Decorator: the user must belong to the workspace, with one of these roles.

    Give no roles to mean "any member". The route needs `workspace_id` and `user`.
    Example:  @require_workspace_role("coordinator")
    """

    def decorator(route):
        @wraps(route)
        def wrapper(*args, **kwargs):
            # Look up the user's role in this workspace.
            with pool.connection() as db:
                role = workspace_role(db, kwargs["user"], kwargs["workspace_id"])
            # Not a member: pretend the workspace does not exist (404, not 403).
            if role is None:
                raise HTTPException(404, "workspace not found")
            # A member, but without the needed role.
            if allowed_roles and role not in allowed_roles:
                raise HTTPException(403, f"workspace {' or '.join(allowed_roles)} role required")
            return route(*args, **kwargs)

        return wrapper

    return decorator
