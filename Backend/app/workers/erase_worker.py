"""Erase links for good when their delayed Trash message arrives.

Run it as its own process:  python -m app.workers.erase_worker
"""

import json
import logging
from datetime import datetime

from app.core import queue
from app.core.database import pool
from app.core.idempotency import claim_event
from app.core.queue import rabbit_consumer, TRASH_ERASE_QUEUE, declare_topology

logger = logging.getLogger(__name__)
CONSUMER = "erase_worker"


def parse_message(body):
    """Decode one JSON envelope from RabbitMQ."""
    return json.loads(body.decode("utf-8"))


def should_erase(link, message_deleted_at):
    """Decide if this message still applies to the link.

    A link can be deleted, restored, then deleted again. Every delete sends
    its own message. If we only checked "is the link in Trash?", the FIRST
    message would erase the link early, during its second Trash visit.
    So we also require deleted_at to match the time stored in the message.
    """
    # Already erased by someone else.
    if link is None:
        return False
    # Restored: it is no longer in Trash.
    if link["deleted_at"] is None:
        return False
    # Deleted again later: this message belongs to an older Trash visit.
    return link["deleted_at"] == message_deleted_at


def erase_link(db, link_id, message_deleted_at):
    """Delete the link row (clicks and shares go with it) if it still matches."""
    # The same check in the WHERE clause protects against a restore that
    # happens between our SELECT and this DELETE.
    result = db.execute(
        "DELETE FROM links WHERE id = %s AND deleted_at = %s",
        (link_id, message_deleted_at),
    )
    return result.rowcount


def handle_message(channel, method, body):
    """Claim the event, then erase the link only if the message still applies."""
    envelope = parse_message(body)
    link_id = envelope["payload"]["link_id"]
    message_deleted_at = datetime.fromisoformat(envelope["payload"]["deleted_at"])

    with pool.connection() as db:
        with db.transaction():
            # Skip this message if we already handled it.
            if claim_event(db, CONSUMER, envelope["event_id"]):
                link = db.execute(
                    "SELECT id, deleted_at FROM links WHERE id = %s", (link_id,)
                ).fetchone()
                if should_erase(link, message_deleted_at):
                    erase_link(db, link_id, message_deleted_at)
                    logger.info("erased link %s", link_id)
                else:
                    logger.info("skipped link %s (restored or deleted again)", link_id)

    channel.basic_ack(delivery_tag=method.delivery_tag)


@rabbit_consumer
def on_message(channel, method, _properties, body):
    """Callback RabbitMQ calls for each delivery; errors are handled by the decorator."""
    handle_message(channel, method, body)


def main():
    """Start the erase worker."""
    logging.basicConfig(level=logging.INFO)
    channel = queue.connect()
    declare_topology()
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=TRASH_ERASE_QUEUE, on_message_callback=on_message)
    logger.info("erase_worker waiting on %s", TRASH_ERASE_QUEUE)
    channel.start_consuming()


if __name__ == "__main__":
    main()
