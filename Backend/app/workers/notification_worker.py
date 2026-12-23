"""Create in-app notification rows from events."""

import json
import logging

from app.core import queue
from app.core.database import pool
from app.core.idempotency import process_once
from app.core.queue import rabbit_consumer, NOTIFY_QUEUE, declare_topology

logger = logging.getLogger(__name__)
CONSUMER = "notification_worker"


def parse_message(body):
    """Decode one JSON envelope from RabbitMQ."""
    return json.loads(body.decode("utf-8"))


def wants_in_app(db, user_id, event_type):
    """Check the user's preference; the default is on."""
    row = db.execute(
        "SELECT in_app FROM notification_prefs "
        "WHERE user_id = %s AND event_type = %s",
        (user_id, event_type),
    ).fetchone()
    # No saved preference means the user wants it.
    return True if row is None else bool(row["in_app"])


def notification_for(envelope):
    """Turn an event into one notification row, or None if not supported."""
    event_type = envelope["type"]
    payload = envelope["payload"]
    if event_type == "link.shared":
        return {
            "user_id": payload["shared_with_user_id"],
            "event_id": envelope["event_id"],
            "type": event_type,
            "body": f"{payload.get('shared_by_name', 'Someone')} shared "
            f"\"{payload.get('link_title', 'a link')}\" with you.",
            "link": "/home",
        }
    if event_type == "report.ready":
        return {
            "user_id": payload["requested_by"],
            "event_id": envelope["event_id"],
            "type": event_type,
            "body": "Your click report finished building.",
            "link": payload.get("download_url", "/home"),
        }
    return None


def handle_message(channel, method, _properties, body):
    """Insert one notification unless it was already processed."""
    envelope = parse_message(body)
    notification = notification_for(envelope)
    # Event types we do not turn into notifications are simply acknowledged.
    if notification is None:
        channel.basic_ack(delivery_tag=method.delivery_tag)
        return

    # Claim the event first, so a redelivery does not create a second notification.
    with pool.connection() as db:
        with process_once(db, CONSUMER, envelope["event_id"]) as is_new:
            if is_new and wants_in_app(db, notification["user_id"], notification["type"]):
                db.execute(
                    "INSERT INTO notifications "
                    "(user_id, event_id, type, body, link) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON CONFLICT (event_id) DO NOTHING",
                    (
                        notification["user_id"],
                        notification["event_id"],
                        notification["type"],
                        notification["body"],
                        notification["link"],
                    ),
                )
            db.execute("COMMIT")

    channel.basic_ack(delivery_tag=method.delivery_tag)


@rabbit_consumer
def on_message(channel, method, properties, body):
    """Callback RabbitMQ calls for each delivery; errors are handled by the decorator."""
    handle_message(channel, method, properties, body)


def main():
    """Start the notification worker."""
    logging.basicConfig(level=logging.INFO)
    channel = queue.connect()
    declare_topology()
    # Notifications are light, so a bigger prefetch is fine.
    channel.basic_qos(prefetch_count=50)
    channel.basic_consume(queue=NOTIFY_QUEUE, on_message_callback=on_message)
    logger.info("notification_worker waiting on %s", NOTIFY_QUEUE)
    channel.start_consuming()


if __name__ == "__main__":
    main()
