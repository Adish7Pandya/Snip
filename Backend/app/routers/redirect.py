"""Resolve public short codes and redirect to their destination."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.database import pool
from app.core.rate_limit import check_rate_limit, request_ip
from app.services.clicks import build_click_payload, publish_click

router = APIRouter()


@router.api_route("/{code}", methods=["GET", "HEAD"])
def redirect_code(code: str, request: Request):
    # Find the real client IP first, because the rate limit is per IP.
    ip_address = request_ip(request)
    limit = check_rate_limit(ip_address, code)

    # Too many requests: answer 429 and say when to retry.
    if not limit["allowed"]:
        return HTMLResponse(
            "<h1>Too many requests</h1>",
            status_code=429,
            headers={
                "Cache-Control": "no-store",
                "RateLimit-Limit": str(limit["limit"]),
                "RateLimit-Remaining": "0",
                "Retry-After": str(limit["retry_after"]),
            },
        )

    with pool.connection() as db:
        # One read is all a redirect needs from Postgres.
        link = db.execute(
            "SELECT l.id, l.destination, l.deleted_at, w.company_id "
            "FROM links l JOIN workspaces w ON w.id = l.workspace_id "
            "WHERE l.code = %s",
            (code,),
        ).fetchone()
    # Unknown code gives 404; a deleted link gives 410 so search engines drop it.
    if not link:
        return HTMLResponse(
            "<h1>Link not found</h1>",
            status_code=404,
            headers={"Cache-Control": "no-store"},
        )
    if link["deleted_at"] is not None:
        return HTMLResponse(
            "<h1>Link gone</h1>",
            status_code=410,
            headers={"Cache-Control": "no-store"},
        )
    # no-store stops browsers caching the redirect, so edits apply immediately.
    headers = {
        "Location": link["destination"],
        "Cache-Control": "no-store",
        "RateLimit-Limit": str(limit["limit"]),
        "RateLimit-Remaining": str(limit["remaining"]),
    }
    # HEAD only checks the link, so it is not counted as a click.
    if request.method == "HEAD":
        return Response(status_code=302, headers=headers)

    # The 302 is already decided here; the click goes to a queue, not Postgres.
    payload = build_click_payload(link["id"], link["company_id"], request, ip_address)
    if payload is not None:
        publish_click(payload)
    return RedirectResponse(link["destination"], status_code=302, headers=headers)
