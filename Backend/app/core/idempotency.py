"""Idempotency helper for at-least-once RabbitMQ deliveries."""

from contextlib import contextmanager


def claim_event(db, consumer, event_id):
    """Claim an event and return True only for the first delivery."""
    # Try to insert; if the row exists, this event was already processed.
    row = db.execute(
        "INSERT INTO processed_events (consumer, event_id) VALUES (%s, %s) "
        "ON CONFLICT DO NOTHING RETURNING consumer",
        (consumer, event_id),
    ).fetchone()
    return row is not None


@contextmanager
def process_once(db, consumer, event_id):
    """Claim one event in a transaction; duplicates roll back and are skipped."""
    # One transaction, so the claim and the real work commit together or not at all.
    db.execute("BEGIN")
    # Duplicate delivery: undo and skip it.
    if not claim_event(db, consumer, event_id):
        db.execute("ROLLBACK")
        yield False
        return
    # Let the caller do the work; any error rolls the claim back so a retry is not seen as a duplicate.
    try:
        yield True
    except Exception:
        db.execute("ROLLBACK")
        raise
