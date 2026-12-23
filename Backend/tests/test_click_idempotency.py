from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from app.workers import click_writer

EVENT = {
    "event_id": "01JAC15TESTEVENT00000000000",
    "type": "click.recorded",
    "company_id": "company-id",
    "occurred_at": "2026-12-22T00:00:00+00:00",
    "payload": {
        "company_id": "company-id",
        "link_id": "link-id",
        "referrer": None,
        "device": "desktop",
        "ip_hash": "hashed-ip",
        "is_bot": False,
    },
}


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeDb:
    def __init__(self):
        self.claimed = set()
        self.click_rows = 0
        self.committed = 0
        self.timeline = []

    def execute(self, sql, params=None):
        if sql == "BEGIN":
            self.timeline.append("begin")
            return self
        if sql == "COMMIT":
            self.committed += 1
            self.timeline.append("commit")
            return self
        if sql.startswith("INSERT INTO processed_events"):
            key = (params[0], params[1])
            if key in self.claimed:
                return FakeResult(None)
            self.claimed.add(key)
            return FakeResult(params[0])
        if sql.startswith("INSERT INTO clicks"):
            self.click_rows += len(params) // 7
            return self
        raise AssertionError(f"unexpected SQL: {sql}")


class FailingDb(FakeDb):
    def execute(self, sql, params=None):
        if sql.startswith("INSERT INTO clicks"):
            raise RuntimeError("database down")
        return super().execute(sql, params)


def connection_context(db):
    context = MagicMock()
    context.__enter__.return_value = db
    context.__exit__.return_value = False
    return context


class ClickIdempotencyTests(TestCase):
    def test_schema_has_unique_click_event_id(self):
        schema = (
            Path(__file__).resolve().parents[1] / "schema.sql"
        ).read_text(encoding="utf-8")

        self.assertIn("UNIQUE INDEX clicks_event_id_key", schema)

    def test_redelivered_event_is_not_inserted_twice(self):
        db = FakeDb()
        channel = MagicMock()
        channel.basic_ack.side_effect = lambda **_kwargs: db.timeline.append("ack")

        with patch.object(click_writer.pool, "connection", return_value=connection_context(db)):
            click_writer.flush_batch(channel, [(1, EVENT)])
            click_writer.flush_batch(channel, [(2, EVENT)])

        self.assertEqual(db.click_rows, 1)
        self.assertEqual(db.committed, 2)
        self.assertEqual(
            db.timeline,
            ["begin", "commit", "ack", "begin", "commit", "ack"],
        )
        self.assertEqual(channel.basic_ack.call_count, 2)

    def test_failed_insert_nacks_instead_of_acking(self):
        db = FailingDb()
        channel = MagicMock()

        with patch.object(click_writer.pool, "connection", return_value=connection_context(db)):
            click_writer.flush_batch(channel, [(7, EVENT)])

        channel.basic_nack.assert_called_once_with(delivery_tag=7, requeue=True)
        channel.basic_ack.assert_not_called()


if __name__ == "__main__":
    import unittest

    unittest.main()
