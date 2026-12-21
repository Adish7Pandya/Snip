"""Resolve public short codes and redirect to their destination."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.database import pool
from app.core.rate_limit import check_rate_limit, request_ip
from app.services.clicks import record_click

router = APIRouter()


@router.api_route("/{code}", methods=["GET", "HEAD"])
def redirect_code(code: str, request: Request):
    ip_address = request_ip(request)
    limit = check_rate_limit(ip_address, code)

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
        link = db.execute(
            "SELECT id, destination, deleted_at FROM links WHERE code = %s",
            (code,),
        ).fetchone()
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
    headers = {
        "Location": link["destination"],
        "Cache-Control": "no-store",
        "RateLimit-Limit": str(limit["limit"]),
        "RateLimit-Remaining": str(limit["remaining"]),
    }
    if request.method == "HEAD":
        return Response(status_code=302, headers=headers)

    record_click(link["id"], request, ip_address)
    return RedirectResponse(link["destination"], status_code=302, headers=headers)
