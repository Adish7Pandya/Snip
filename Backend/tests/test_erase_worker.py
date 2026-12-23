import json
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.core import queue as queue_module
from app.services import trash
from app.workers import erase_worker

FIRST = datetime(2026, 12, 1, 10, 0, 0, 123456, tzinfo=timezone.utc)
SECOND = FIRST + timedelta(days=2)


@contextmanager
def open_fake(db):
    yield db


def make_db(link, claimed=True):
    """A fake database: first call claims the event, second loads the link."""
    db = MagicMock()
    db.transaction.return_value.__exit__.return_value = False
    claim = MagicMock()
    claim.fetchone.return_value = {"consumer": "x"} if claimed else None
    load = MagicMock()
    load.fetchone.return_value = link
    db.execute.side_effect = [claim, load, MagicMock(rowcount=1)]
    return db


def run(db, deleted_at):
    body = json.dumps({
        "event_id": "E1",
        "payload": {"link_id": "L1", "deleted_at": deleted_at.isoformat()},
    }).encode()
    channel = MagicMock()
    with patch.object(erase_worker.pool, "connection", side_effect=lambda: open_fake(db)):
        erase_worker.handle_message(channel, SimpleNamespace(delivery_tag=1), body)
    channel.basic_ack.assert_called_once()
    return [call.args[0] for call in db.execute.call_args_list]


class ShouldEraseTests(unittest.TestCase):
    def test_erases_when_still_in_trash_with_same_time(self):
        self.assertTrue(erase_worker.should_erase({"deleted_at": FIRST}, FIRST))

    def test_skips_a_restored_link(self):
        self.assertFalse(erase_worker.should_erase({"deleted_at": None}, FIRST))

    def test_skips_a_missing_link(self):
        self.assertFalse(erase_worker.should_erase(None, FIRST))

    def test_first_message_skips_a_link_deleted_again(self):
        self.assertFalse(erase_worker.should_erase({"deleted_at": SECOND}, FIRST))
        self.assertTrue(erase_worker.should_erase({"deleted_at": SECOND}, SECOND))


class HandleMessageTests(unittest.TestCase):
    def test_matching_link_is_deleted(self):
        sql = run(make_db({"id": "L1", "deleted_at": FIRST}), FIRST)
        self.assertTrue(sql[-1].startswith("DELETE FROM links"))

    def test_restored_link_is_not_deleted(self):
        sql = run(make_db({"id": "L1", "deleted_at": None}), FIRST)
        self.assertFalse(any(s.startswith("DELETE") for s in sql))

    def test_duplicate_message_does_nothing(self):
        db = make_db(None, claimed=False)
        sql = run(db, FIRST)
        self.assertEqual(len(sql), 1)  # only the claim


class TopologyAndPublishTests(unittest.TestCase):
    def test_delay_queue_dead_letters_into_trash_erase(self):
        channel = MagicMock()
        with patch.object(queue_module, "connect", return_value=channel):
            queue_module.declare_topology()
        declared = {c.kwargs["queue"]: c.kwargs.get("arguments", {}) for c in channel.queue_declare.call_args_list}
        self.assertIn("x-message-ttl", declared["trash.delay"])
        self.assertEqual(declared["trash.delay"]["x-dead-letter-routing-key"], "trash.erase")
        self.assertEqual(declared["trash.erase"]["x-dead-letter-exchange"], "trash.erase.dlq")

    def test_publish_sends_link_id_and_deleted_at_to_snip_delay(self):
        with patch.object(trash.queue, "publish") as publish:
            trash.publish_trash_message("c1", "L1", FIRST)
        self.assertEqual(publish.call_args.args[0], "snip.delay")
        payload = publish.call_args.args[3]
        self.assertEqual(payload["link_id"], "L1")
        self.assertEqual(payload["deleted_at"], FIRST.isoformat())

    def test_publish_failure_does_not_raise(self):
        with patch.object(trash.queue, "publish", side_effect=OSError("down")):
            self.assertFalse(trash.publish_trash_message("c1", "L1", FIRST))


if __name__ == "__main__":
    unittest.main()
