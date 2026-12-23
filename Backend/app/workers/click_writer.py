"""Write queued clicks to Postgres in batches of 200."""

import json
import logging

from app.core import queue
from app.core.database import pool
from app.core.idempotency import claim_event
from app.core.queue import CLICKS_QUEUE, declare_topology

logger = logging.getLogger(__name__)
BATCH_SIZE = 200
FLUSH_SECONDS = 1
CONSUMER = "click_writer"

# Clicks waiting for the next batch insert.
_pending = []


# ---------- batch work ----------
def parse_message(body):
    """Decode one JSON envelope from RabbitMQ."""
    return json.loads(body.decode("utf-8"))


def insert_batch(db, batch):
    """Insert every new click in one multi-row statement."""
    # One multi-row INSERT is much faster than 200 single ones.
    placeholders = ", ".join(["(%s, %s, %s, %s, %s, %s, %s)"] * len(batch))
    params = []
    for envelope in batch:
        payload = envelope["payload"]
        params.extend(
            [
                payload["link_id"],
                envelope["event_id"],
                envelope["occurred_at"],
                payload.get("referrer"),
                payload.get("device", "desktop"),
                payload.get("ip_hash", ""),
                payload.get("is_bot", False),
            ]
        )

    db.execute(
        "INSERT INTO clicks "
        "(link_id, event_id, clicked_at, referrer, device, ip_hash, is_bot) "
        f"VALUES {placeholders} ON CONFLICT (event_id) DO NOTHING",
        params,
    )


def flush_batch(channel, batch):
    """Claim, insert and commit a batch, then ack it only after the commit."""
    try:
        # Claim, insert and commit together; a crash before COMMIT leaves nothing half-done.
        with pool.connection() as db:
            db.execute("BEGIN")
            new_events = []
            for _delivery_tag, envelope in batch:
                if claim_event(db, CONSUMER, envelope["event_id"]):
                    new_events.append(envelope)
            if new_events:
                insert_batch(db, new_events)
            db.execute("COMMIT")
    except Exception:
        logger.exception("Click batch failed; putting it back on the queue")
        # On failure give every message back to the queue so no click is lost.
        for delivery_tag, _ in batch:
            channel.basic_nack(delivery_tag=delivery_tag, requeue=True)
        return

    # Ack the whole batch at once, but only after the database commit.
    channel.basic_ack(delivery_tag=batch[-1][0], multiple=True)


# ---------- RabbitMQ callbacks ----------
def on_message(channel, method, _properties, body):
    """Collect deliveries until a full 200-message batch is ready."""
    try:
        envelope = parse_message(body)
        event_id = envelope["event_id"]
    except Exception:
        logger.exception("Ignoring malformed click message")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        return

    # Hold the message (unacked) until its batch is committed.
    _pending.append((method.delivery_tag, envelope))
    # Flush as soon as the batch is full.
    if len(_pending) >= BATCH_SIZE:
        batch = list(_pending)
        _pending.clear()
        flush_batch(channel, batch)


def flush_partial_batch(channel):
    """Flush fewer than 200 clicks so a quiet queue still commits promptly."""
    if _pending:
        batch = list(_pending)
        _pending.clear()
        flush_batch(channel, batch)
    channel.connection.call_later(FLUSH_SECONDS, lambda: flush_partial_batch(channel))


def main():
    """Start the click writer and consume until it is stopped."""
    logging.basicConfig(level=logging.INFO)
    channel = queue.connect()
    declare_topology()
    # Allow a full batch of unacked messages so batching can happen.
    channel.basic_qos(prefetch_count=BATCH_SIZE)
    channel.basic_consume(queue=CLICKS_QUEUE, on_message_callback=on_message)
    channel.connection.call_later(FLUSH_SECONDS, lambda: flush_partial_batch(channel))
    logger.info("click_writer waiting on %s", CLICKS_QUEUE)
    channel.start_consuming()


if __name__ == "__main__":
    main()
