import hashlib
import logging

from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout
from starlette.requests import Request

from app.core.database import pool

logger = logging.getLogger(__name__)
BOT_WORDS = ("bot", "crawler", "spider", "preview", "facebookexternalhit")


def record_click(link_id, request: Request, ip_address: str):
    if request.headers.get("x-snip-test-run") == "true":
        return

    user_agent = request.headers.get("user-agent", "").lower()
    is_bot = any(word in user_agent for word in BOT_WORDS)
    if is_bot:
        return

    device = "mobile" if "mobile" in user_agent or "android" in user_agent else "desktop"
    ip_hash = hashlib.sha256(ip_address.encode()).hexdigest()

    try:
        with pool.connection(timeout=0.1) as db:
            db.execute(
                "INSERT INTO clicks (link_id, referrer, device, ip_hash, is_bot) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    link_id,
                    request.headers.get("referer"),
                    device,
                    ip_hash,
                    is_bot,
                ),
            )
    except (PsycopgError, PoolTimeout):
        logger.exception("Could not record click for link %s", link_id)
