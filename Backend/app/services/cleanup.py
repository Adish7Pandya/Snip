from datetime import datetime, timezone

from app.core.database import pool


def cleanup_old_rows(now=None):
    now = now or datetime.now(timezone.utc)
    with pool.connection() as db:
        db.execute(
            "DELETE FROM links WHERE deleted_at <= %s - interval '30 days'",
            (now,),
        )
        db.execute(
            "DELETE FROM rate_limits "
            "WHERE window_start < %s - interval '10 minutes'",
            (now,),
        )
