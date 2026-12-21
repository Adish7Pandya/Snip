from fastapi import HTTPException


def workspace_role(db, user, workspace_id):
    row = db.execute(
        "SELECT wm.role FROM workspace_members wm "
        "JOIN workspaces w ON w.id = wm.workspace_id "
        "WHERE wm.workspace_id = %s AND wm.user_id = %s "
        "AND w.company_id = %s AND w.archived_at IS NULL",
        (workspace_id, user["id"], user["company_id"]),
    ).fetchone()
    return row["role"] if row and not user.get("disabled_at") else None


def get_visible_link(db, user, link_id):
    if user.get("disabled_at"):
        raise HTTPException(404, "link not found")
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
    if not link:
        raise HTTPException(404, "link not found")
    return link


def ensure_can_edit(user, link, role):
    if role == "coordinator":
        return
    if role == "member" and link["owner_id"] == user["id"]:
        return
    raise HTTPException(403, "you cannot edit this link")
