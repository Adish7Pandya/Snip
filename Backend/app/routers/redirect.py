"""Resolve public short codes and redirect to their destination."""

from html import escape

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.config import FRONTEND_URL
from app.core.database import pool
from app.core.rate_limit import check_rate_limit, request_ip
from app.services.clicks import build_click_payload, publish_click

router = APIRouter()


def public_page(status, title, message, extra="", headers=None):
    """A small standalone page for people who are not signed in."""
    html = (
        "<!doctype html><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{title} - Snip</title>"
        "<body style='font-family:Inter,system-ui,sans-serif;background:#f7f9fc;color:#0f172a;"
        "display:flex;min-height:90vh;align-items:center;justify-content:center'>"
        "<div style='background:#fff;border:1px solid #e2e8f0;border-radius:16px;padding:40px;"
        "max-width:420px;text-align:center'>"
        "<div style='display:inline-block;background:#4338ca;color:#fff;border-radius:8px;"
        "padding:6px 11px;font-weight:700'>s/</div>"
        f"<h2>{title}</h2><p style='color:#64748b'>{message}</p>{extra}"
        f"<p><a href='{FRONTEND_URL}/login' style='color:#4338ca'>Go to snip.to</a></p></div>"
    )
    return HTMLResponse(html, status_code=status,
                        headers={"Cache-Control": "no-store", **(headers or {})})


def preview_page(code):
    """AC8: /{code}+ shows where a link goes without following it."""
    with pool.connection() as db:
        link = db.execute(
            "SELECT l.destination, c.name, c.domain FROM links l "
            "JOIN workspaces w ON w.id = l.workspace_id "
            "JOIN companies c ON c.id = w.company_id "
            "WHERE l.code = %s AND l.deleted_at IS NULL",
            (code,),
        ).fetchone()
    if not link:
        return public_page(404, "This link doesn't exist", "HTTP 404 &middot; never cached")
    target = escape(link["destination"], quote=True)
    return public_page(
        200, f"snip.to/{escape(code)} goes to",
        f"<span style='word-break:break-all'>{target}</span><br><br>"
        f"{escape(link['name'])} &middot; @{escape(link['domain'])}",
        f"<p><a href='{target}' rel='noreferrer' style='display:inline-block;background:#4338ca;"
        "color:#fff;padding:10px 20px;border-radius:8px;text-decoration:none'>Continue</a></p>",
    )


@router.api_route("/{code}", methods=["GET", "HEAD"])
def redirect_code(code: str, request: Request):
    # Find the real client IP first, because the rate limit is per IP.
    ip_address = request_ip(request)
    limit = check_rate_limit(ip_address, code)

    # Too many requests: answer 429 and say when to retry.
    if not limit["allowed"]:
        return public_page(
            429, "Too many requests", f"Try again in {limit['retry_after']} seconds.",
            headers={
                "RateLimit-Limit": str(limit["limit"]),
                "RateLimit-Remaining": "0",
                "Retry-After": str(limit["retry_after"]),
            },
        )

    if code.endswith("+"):
        return preview_page(code[:-1])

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
        return public_page(404, "This link doesn't exist", "HTTP 404 &middot; never cached")
    if link["deleted_at"] is not None:
        return public_page(410, "This link was turned off", "HTTP 410 Gone")
    # AC8: a browser may reuse the redirect for 90 seconds; shared caches may not.
    headers = {
        "Location": link["destination"],
        "Cache-Control": "private, max-age=90",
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
