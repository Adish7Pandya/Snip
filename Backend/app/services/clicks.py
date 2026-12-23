"""Build click events for RabbitMQ instead of writing clicks in the request."""

import hashlib
import logging
import threading
from collections import deque

from starlette.requests import Request

from app.core import queue
from app.core.queue import CLICKS_EXCHANGE

logger = logging.getLogger(__name__)
BOT_WORDS = ("bot", "crawler", "spider", "preview", "facebookexternalhit",
             "whatsapp", "telegram", "discord")
CLICK_BUFFER_MAX = 1000

_pending = deque()
_dropped = 0
_buffer_lock = threading.Lock()
_flush_lock = threading.Lock()


# ---------- event building ----------
def build_click_payload(link_id, company_id, request: Request, ip_address):
    """Turn request details into a click payload, or None for ignored hits."""
    # Test runs send this header so they are not counted as real clicks.
    if request.headers.get("x-snip-test-run") == "true":
        return None

    # Skip bots and link previews so click counts reflect real people.
    user_agent = request.headers.get("user-agent", "").lower()
    if any(word in user_agent for word in BOT_WORDS):
        return None

    # A rough mobile/desktop split is enough for the stats.
    device = "mobile" if "mobile" in user_agent or "android" in user_agent else "desktop"
    return {
        "company_id": str(company_id),
        "link_id": str(link_id),
        "referrer": request.headers.get("referer"),
        "device": device,
        "ip_hash": hashlib.sha256(ip_address.encode()).hexdigest(),
        # Bots never reach this point, so the stored value is always false.
        "is_bot": False,
    }


# ---------- local buffer ----------
def buffer_click(payload):
    """Keep one click locally when RabbitMQ is down, up to 1,000 events."""
    global _dropped
    with _buffer_lock:
        # Keep memory bounded: when full, drop the newest click rather than crash.
        if len(_pending) >= CLICK_BUFFER_MAX:
            _dropped += 1
            logger.warning("Click buffer full; dropped %s click events", _dropped)
            return False
        _pending.append(payload)
        return True


def flush_click_buffer():
    """Re-publish buffered clicks as soon as RabbitMQ is reachable again."""
    # Only one thread re-publishes at a time, so clicks keep their order.
    with _flush_lock:
        while True:
            with _buffer_lock:
                if not _pending:
                    return
                payload = _pending[0]

            try:
                queue.publish(
                    CLICKS_EXCHANGE, "click.recorded", "click.recorded", payload
                )
            except Exception:
                logger.debug("RabbitMQ still down; %s clicks waiting", len(_pending))
                return

            with _buffer_lock:
                # Remove it only after the broker accepted it, so nothing is lost.
                if _pending and _pending[0] is payload:
                    _pending.popleft()


def buffer_stats():
    """Return buffered and dropped counts for tests and health checks."""
    with _buffer_lock:
        return {"buffered": len(_pending), "dropped": _dropped}


def reset_buffer():
    """Clear the local buffer between tests."""
    global _dropped
    with _buffer_lock:
        _pending.clear()
        _dropped = 0


# ---------- publishing ----------
def publish_click(payload):
    """Publish one click, buffering it instead of failing the redirect."""
    # Older buffered clicks go first, to keep the order.
    flush_click_buffer()
    try:
        return queue.publish(
            CLICKS_EXCHANGE, "click.recorded", "click.recorded", payload
        )
    except Exception:
        # Never fail a redirect because of the broker: hold the click and retry later.
        logger.warning("RabbitMQ unavailable; buffering click")
        buffer_click(payload)
        return None
