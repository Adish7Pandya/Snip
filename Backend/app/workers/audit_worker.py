"""Write one audit row per event, even when RabbitMQ redelivers it."""

import json
import logging

from app.core import queue
from app.core.database import pool
from app.core.idempotency import process_once
from app.core.queue import rabbit_consumer, AUDIT_QUEUE, declare_topology

logger = logging.getLogger(__name__)
CONSUMER = "audit_worker"


def parse_message(body):
    """Decode one JSON envelope from RabbitMQ."""
    return json.loads(body.decode("utf-8"))


def handle_message(channel, method, _properties, body):
    """Claim the event and insert an audit row in the same transaction."""
    envelope = parse_message(body)
    # The payload holds who did what; the envelope holds the event id.
    payload = envelope.get("payload", {})
    # Claim the event and write the audit row in one transaction, so a redelivery adds nothing.
    with pool.connection() as db:
        with process_once(db, CONSUMER, envelope["event_id"]) as is_new:
            if is_new:
                db.execute(
                    "INSERT INTO audit_log (company_id, event_id, actor_id, action, details) "
                    "VALUES (%s, %s, %s, %s, %s::jsonb) "
                    "ON CONFLICT (event_id) DO NOTHING",
                    (
                        payload.get("company_id"),
                        envelope["event_id"],
                        payload.get("actor_id") or payload.get("shared_by_user_id"),
                        envelope["type"],
                        json.dumps(payload),
                    ),
                )
            db.execute("COMMIT")
    channel.basic_ack(delivery_tag=method.delivery_tag)


@rabbit_consumer
def on_message(channel, method, properties, body):
    """Callback RabbitMQ calls for each delivery; errors are handled by the decorator."""
    handle_message(channel, method, properties, body)


def main():
    """Start the audit worker."""
    logging.basicConfig(level=logging.INFO)
    channel = queue.connect()
    declare_topology()
    channel.basic_qos(prefetch_count=50)
    channel.basic_consume(queue=AUDIT_QUEUE, on_message_callback=on_message)
    logger.info("audit_worker waiting on %s", AUDIT_QUEUE)
    channel.start_consuming()


if __name__ == "__main__":
    main()
