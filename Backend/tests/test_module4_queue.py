import json
import unittest
from unittest.mock import MagicMock, patch

from app.core import queue as queue_module
from app.core.idempotency import process_once


class QueueFoundationTests(unittest.TestCase):
    def test_publish_builds_a_durable_envelope(self):
        channel = MagicMock()
        with patch.object(queue_module, "connect", return_value=channel):
            envelope = queue_module.publish(
                "",
                "reports.build",
                "report.requested",
                {"company_id": "company-id", "format": "pdf"},
                priority=5,
            )

        self.assertEqual(len(envelope["event_id"]), 26)
        self.assertEqual(envelope["type"], "report.requested")
        self.assertEqual(envelope["company_id"], "company-id")
        self.assertIn("occurred_at", envelope)
        self.assertEqual(
            json.loads(channel.basic_publish.call_args.kwargs["body"]), envelope
        )
        properties = channel.basic_publish.call_args.kwargs["properties"]
        self.assertEqual(properties.delivery_mode, 2)
        self.assertEqual(properties.priority, 5)
        self.assertTrue(channel.basic_publish.call_args.kwargs["mandatory"])

    def test_declare_topology_sets_priority_and_dead_letters(self):
        channel = MagicMock()
        with patch.object(queue_module, "connect", return_value=channel):
            queue_module.declare_topology()

        declared = {
            call.kwargs["queue"]: call.kwargs
            for call in channel.queue_declare.call_args_list
        }
        self.assertEqual(
            declared["email.send"]["arguments"]["x-max-priority"], 10
        )
        self.assertEqual(
            declared["clicks.write"]["arguments"]["x-dead-letter-exchange"],
            "clicks.write.dlq",
        )
        self.assertEqual(
            declared["email.retry.10s"]["arguments"]["x-message-ttl"], 10_000
        )
        self.assertEqual(
            declared["email.retry.10s"]["arguments"]["x-dead-letter-routing-key"],
            "email.send",
        )

    def test_duplicate_event_is_rolled_back_and_skipped(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = None

        with process_once(db, "email_worker", "event-1") as is_new:
            self.assertFalse(is_new)

        statements = [call.args[0] for call in db.execute.call_args_list]
        self.assertEqual(statements[0], "BEGIN")
        self.assertIn("ON CONFLICT DO NOTHING", statements[1])
        self.assertEqual(statements[-1], "ROLLBACK")

    def test_first_event_is_claimed_for_the_caller_to_commit(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = MagicMock()

        with process_once(db, "email_worker", "event-2") as is_new:
            self.assertTrue(is_new)
            db.execute("COMMIT")

        statements = [call.args[0] for call in db.execute.call_args_list]
        self.assertEqual(statements[0], "BEGIN")
        self.assertEqual(statements[-1], "COMMIT")


if __name__ == "__main__":
    unittest.main()
