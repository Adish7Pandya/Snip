import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID

from fastapi import HTTPException

from app.core import access
from app.core.queue import rabbit_consumer, safe_publish

USER = {"id": UUID(int=1), "company_id": UUID(int=2), "role": "member"}


@contextmanager
def fake_pool():
    yield MagicMock()


class CompanyRoleTests(unittest.TestCase):
    def test_allows_listed_role_and_blocks_others(self):
        @access.require_company_role("admin", "coordinator")
        def route(user=None):
            return "ok"

        self.assertEqual(route(user={"role": "admin"}), "ok")
        with self.assertRaises(HTTPException) as caught:
            route(user={"role": "viewer"})
        self.assertEqual(caught.exception.status_code, 403)


class WorkspaceRoleTests(unittest.TestCase):
    def call(self, role, *needed):
        @access.require_workspace_role(*needed)
        def route(workspace_id=None, user=None):
            return "ok"

        with patch.object(access.pool, "connection", side_effect=fake_pool), \
                patch.object(access, "workspace_role", return_value=role):
            return route(workspace_id=UUID(int=9), user=USER)

    def test_non_member_gets_404(self):
        with self.assertRaises(HTTPException) as caught:
            self.call(None, "coordinator")
        self.assertEqual(caught.exception.status_code, 404)

    def test_wrong_role_gets_403(self):
        with self.assertRaises(HTTPException) as caught:
            self.call("member", "coordinator")
        self.assertEqual(caught.exception.status_code, 403)

    def test_right_role_and_any_member_pass(self):
        self.assertEqual(self.call("coordinator", "coordinator"), "ok")
        self.assertEqual(self.call("viewer"), "ok")


class RabbitDecoratorTests(unittest.TestCase):
    def run_handler(self, error):
        @rabbit_consumer
        def handler(channel, method, properties, body):
            if error:
                raise error

        channel = MagicMock()
        handler(channel, SimpleNamespace(delivery_tag=7), None, b"{}")
        return channel

    def test_bad_message_goes_to_dead_letter_queue(self):
        channel = self.run_handler(KeyError("payload"))
        channel.basic_nack.assert_called_once_with(delivery_tag=7, requeue=False)

    def test_other_errors_are_requeued(self):
        channel = self.run_handler(RuntimeError("db down"))
        channel.basic_nack.assert_called_once_with(delivery_tag=7, requeue=True)

    def test_success_leaves_the_ack_to_the_handler(self):
        channel = self.run_handler(None)
        channel.basic_nack.assert_not_called()

    def test_safe_publish_returns_true_or_false(self):
        @safe_publish
        def good():
            return None

        @safe_publish
        def bad():
            raise OSError("broker down")

        self.assertTrue(good())
        self.assertFalse(bad())


if __name__ == "__main__":
    unittest.main()
