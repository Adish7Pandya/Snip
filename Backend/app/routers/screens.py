"""Read-only endpoints that the new UI screens need. Nothing here changes data."""

import csv
import io
import time
from datetime import date, timedelta
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from redis.exceptions import RedisError

from app.core import queue
from app.core.access import get_visible_link, require_company_role
from app.core.config import SHORT_BASE_URL
from app.core.database import pool
from app.core.rate_limit import IP_LIMIT, WINDOW_SECONDS, normalized_ip, redis, request_ip
from app.core.security import current_user, sha

router = APIRouter()


# ---------- people pickers ----------
@router.get("/people")
def company_people(user=Depends(current_user)):
    """Everyone in the signed-in user's company (for member and share pickers)."""
    if user["role"] == "viewer":
        raise HTTPException(403, "viewers cannot list people")
    with pool.connection() as db:
        return db.execute(
            "SELECT id, full_name, email, role, "
            "CASE WHEN disabled_at IS NOT NULL THEN 'disabled' "
            "WHEN email_verified_at IS NULL THEN 'invited' ELSE 'active' END AS status "
            "FROM users WHERE company_id = %s ORDER BY full_name",
            (user["company_id"],),
        ).fetchall()


# ---------- link statistics ----------
def source_name(referrer):
    if not referrer:
        return "Direct / QR"
    return urlparse(referrer).hostname or referrer


@router.get("/links/{link_id}/stats")
def link_stats(link_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        link = get_visible_link(db, user, link_id)
        clicks = db.execute(
            "SELECT clicked_at::date AS day, referrer, ip_hash FROM clicks "
            "WHERE link_id = %s AND clicked_at > now() - interval '30 days'",
            (link_id,),
        ).fetchall()
        info = db.execute(
            "SELECT w.name AS workspace_name, u.full_name AS owner_name, "
            "(SELECT role FROM workspace_members WHERE workspace_id = w.id "
            "AND user_id = %s) AS my_role "
            "FROM links l JOIN workspaces w ON w.id = l.workspace_id "
            "JOIN users u ON u.id = l.owner_id WHERE l.id = %s",
            (user["id"], link_id),
        ).fetchone()
        shares = db.execute(
            "SELECT u.full_name, s.full_name AS shared_by, ls.created_at "
            "FROM link_shares ls JOIN users u ON u.id = ls.user_id "
            "JOIN users s ON s.id = ls.shared_by WHERE ls.link_id = %s",
            (link_id,),
        ).fetchall()

    per_day, sources = {}, {}
    for click in clicks:
        per_day[click["day"]] = per_day.get(click["day"], 0) + 1
        name = source_name(click["referrer"])
        sources[name] = sources.get(name, 0) + 1
    today = date.today()
    days = [today - timedelta(days=offset) for offset in range(29, -1, -1)]

    activity = [{"at": link["created_at"], "text": f"Created by {info['owner_name']}"}]
    if link["updated_at"] > link["created_at"]:
        activity.append({"at": link["updated_at"], "text": "Link edited"})
    activity += [{"at": row["created_at"],
                  "text": f"{row['shared_by']} shared it with {row['full_name']}"}
                 for row in shares]
    activity.sort(key=lambda item: item["at"], reverse=True)

    return {
        "link": {**link, "workspace_name": info["workspace_name"],
                 "owner_name": info["owner_name"], "my_role": info["my_role"]},
        "clicks_30d": len(clicks),
        "unique_visitors": len({click["ip_hash"] for click in clicks}),
        "top_source": max(sources, key=sources.get) if sources else None,
        "per_day": [{"day": day.isoformat(), "clicks": per_day.get(day, 0)} for day in days],
        "activity": activity[:10],
    }


@router.get("/links/{link_id}/clicks.csv")
def export_clicks(link_id: UUID, user=Depends(current_user)):
    with pool.connection() as db:
        link = get_visible_link(db, user, link_id)
        rows = db.execute(
            "SELECT clicked_at, referrer, device FROM clicks WHERE link_id = %s "
            "ORDER BY clicked_at DESC",
            (link_id,),
        ).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["clicked_at", "referrer", "device"])
    for row in rows:
        referrer = row["referrer"] or ""
        # A leading =, +, - or @ would run as a formula in Excel.
        if referrer.startswith(("=", "+", "-", "@")):
            referrer = "'" + referrer
        writer.writerow([row["clicked_at"].isoformat(), referrer, row["device"]])
    return Response(output.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="clicks-{link["code"]}.csv"'})


@router.get("/links/{link_id}/test-redirect")
def test_redirect(link_id: UUID, request: Request, user=Depends(current_user)):
    """Show what a visitor would get, without recording a click."""
    started = time.perf_counter()

    def step(text):
        return {"ms": round((time.perf_counter() - started) * 1000, 1), "text": text}

    with pool.connection() as db:
        link = get_visible_link(db, user, link_id)
    steps = [step(f"GET {SHORT_BASE_URL}/{link['code']}")]
    window = int(time.time()) // WINDOW_SECONDS * WINDOW_SECONDS
    try:
        hits = redis.get(f"snip:ip:{sha(normalized_ip(request_ip(request)))}:{window}") or 0
    except RedisError:
        hits = "?"
    steps.append(step(f"Rate limit counter: {hits} of {IP_LIMIT} this minute"))
    steps.append(step(f"Link found: {link['title'] or link['code']}"))
    steps.append(step(f"302 Found, Location: {link['destination']}"))
    steps.append(step("Cache-Control: private, max-age=90"))
    steps.append(step("Click not recorded (test run)"))
    return {"steps": steps}


# ---------- notification preferences ----------
@router.get("/notifications/prefs")
def read_prefs(user=Depends(current_user)):
    with pool.connection() as db:
        return db.execute(
            "SELECT event_type, in_app, email FROM notification_prefs WHERE user_id = %s",
            (user["id"],),
        ).fetchall()


# ---------- admin console ----------
@router.get("/admin/people")
@require_company_role("admin")
def admin_people(user=Depends(current_user)):
    """Every user with invite status and last sign-in."""
    with pool.connection() as db:
        return db.execute(
            "SELECT u.id, u.full_name, u.email, u.role, "
            "CASE WHEN u.disabled_at IS NOT NULL THEN 'disabled' "
            "WHEN u.email_verified_at IS NOT NULL THEN 'active' "
            "WHEN i.revoked_at IS NOT NULL THEN 'revoked' "
            "WHEN i.expires_at <= now() THEN 'expired' ELSE 'invited' END AS status, "
            "i.expires_at AS invite_expires_at, "
            # A session lasts 30 minutes, so this is when the newest one started.
            "(SELECT max(s.expires_at) - interval '30 minutes' FROM sessions s "
            "WHERE s.user_id = u.id) AS last_sign_in "
            "FROM users u LEFT JOIN LATERAL (SELECT * FROM invites WHERE user_id = u.id "
            "ORDER BY (revoked_at IS NULL) DESC, expires_at DESC LIMIT 1) i ON true "
            "WHERE u.company_id = %s ORDER BY u.created_at",
            (user["company_id"],),
        ).fetchall()


@router.get("/admin/company")
@require_company_role("admin")
def admin_company(user=Depends(current_user)):
    with pool.connection() as db:
        return db.execute(
            "SELECT c.name, c.domain, c.created_at, "
            "(SELECT count(*) FROM users WHERE company_id = c.id) AS users, "
            "(SELECT count(*) FROM workspaces WHERE company_id = c.id "
            "AND archived_at IS NULL) AS workspaces, "
            "(SELECT count(*) FROM links l JOIN workspaces w ON w.id = l.workspace_id "
            "WHERE w.company_id = c.id AND l.deleted_at IS NULL) AS links "
            "FROM companies c WHERE c.id = %s",
            (user["company_id"],),
        ).fetchone()


@router.get("/admin/audit")
@require_company_role("admin")
def admin_audit(user=Depends(current_user)):
    with pool.connection() as db:
        return db.execute(
            "SELECT a.id, a.action, a.event_id, a.details, a.created_at, "
            "u.full_name AS actor FROM audit_log a LEFT JOIN users u ON u.id = a.actor_id "
            "WHERE a.company_id = %s ORDER BY a.created_at DESC LIMIT 100",
            (user["company_id"],),
        ).fetchall()


WORK_QUEUES = [queue.CLICKS_QUEUE, queue.EMAIL_QUEUE, queue.NOTIFY_QUEUE,
               queue.AUDIT_QUEUE, queue.REPORTS_QUEUE, queue.TRASH_ERASE_QUEUE]


def queue_depth(name):
    """Messages and consumers of one queue (passive: never creates anything)."""
    result = queue.connect().queue_declare(queue=name, passive=True).method
    return {"messages": result.message_count, "consumers": result.consumer_count}


@router.get("/admin/health")
@require_company_role("admin")
def admin_health(user=Depends(current_user)):
    try:
        queues = [{"name": name, **queue_depth(name),
                   "dead": queue_depth(queue.dead_letter_name(name))["messages"]}
                  for name in WORK_QUEUES]
    except Exception:
        raise HTTPException(503, "RabbitMQ is not reachable")
    return {"queues": queues}
