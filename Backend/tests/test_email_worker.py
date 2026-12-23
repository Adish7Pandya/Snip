import smtplib
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import admin as admin_router
from app.workers import email_worker

ENVELOPE = {
    "event_id": "EVENT1",
    "type": "invite",
    "payload": {"company_id": "c1", "email": "new@acme.in", "token": "abc"},
}


def make_db():
    """A fake database whose transaction does not hide exceptions."""
    db = MagicMock()
    db.transaction.return_value.__exit__.return_value = False
    return db


@contextmanager
def open_fake(db):
    yield db


class ErrorTypeTests(unittest.TestCase):
    def test_5xx_is_permanent(self):
        error = smtplib.SMTPResponseException(550, b"no such mailbox")
        self.assertTrue(email_worker.is_permanent_error(error))

    def test_4xx_timeout_and_refused_are_temporary(self):
        self.assertFalse(
            email_worker.is_permanent_error(smtplib.SMTPResponseException(421, b"busy"))
        )
        self.assertFalse(email_worker.is_permanent_error(TimeoutError()))
        self.assertFalse(email_worker.is_permanent_error(ConnectionRefusedError()))

    def test_retry_queue_per_attempt(self):
        self.assertEqual(email_worker.next_retry_queue(1), "email.retry.10s")
        self.assertEqual(email_worker.next_retry_queue(2), "email.retry.1m")
        self.assertEqual(email_worker.next_retry_queue(3), "email.retry.10m")
        self.assertIsNone(email_worker.next_retry_queue(4))


class FailureHandlingTests(unittest.TestCase):
    def run_failure(self, attempt, error, priority=9):
        channel = MagicMock()
        method = SimpleNamespace(delivery_tag=1)
        db = make_db()
        with patch.object(email_worker.pool, "connection", side_effect=lambda: open_fake(db)), \
                patch.object(email_worker.queue, "publish") as publish:
            email_worker.handle_failure(
                channel, method, ENVELOPE, "new@acme.in", attempt, priority, error
            )
        return channel, publish, db

    def test_temporary_failure_goes_to_retry_queue_with_same_priority(self):
        channel, publish, db = self.run_failure(1, smtplib.SMTPResponseException(421, b"x"))
        args = publish.call_args
        self.assertEqual(args.args[1], "email.retry.10s")
        self.assertEqual(args.kwargs["priority"], 9)
        self.assertEqual(args.kwargs["event_id"], "EVENT1")
        self.assertEqual(args.kwargs["headers"], {"attempt": 2})
        channel.basic_ack.assert_called_once()
        self.assertEqual(db.execute.call_args.args[1][2], "retrying")

    def test_fourth_failure_goes_to_dead_letter_queue(self):
        channel, publish, db = self.run_failure(4, smtplib.SMTPResponseException(421, b"x"))
        publish.assert_not_called()
        channel.basic_nack.assert_called_once_with(delivery_tag=1, requeue=False)
        self.assertEqual(db.execute.call_args.args[1][2], "failed")

    def test_permanent_failure_skips_retries(self):
        channel, publish, db = self.run_failure(1, smtplib.SMTPResponseException(550, b"x"))
        publish.assert_not_called()
        channel.basic_nack.assert_called_once_with(delivery_tag=1, requeue=False)


class SendOnceTests(unittest.TestCase):
    def test_duplicate_event_is_not_sent(self):
        db = make_db()
        db.execute.return_value.fetchone.return_value = None  # claim fails
        with patch.object(email_worker.mailer, "send_mail_strict") as send:
            sent = email_worker.send_once(db, ENVELOPE, "a@b.c", "s", "t", 1)
        self.assertFalse(sent)
        send.assert_not_called()

    def test_smtp_failure_raises_inside_the_transaction(self):
        # Raising inside db.transaction() is what rolls the claim back.
        db = make_db()
        db.execute.return_value.fetchone.return_value = {"consumer": "email_worker"}
        error = smtplib.SMTPResponseException(421, b"busy")
        with patch.object(email_worker.mailer, "send_mail_strict", side_effect=error):
            with self.assertRaises(smtplib.SMTPResponseException):
                email_worker.send_once(db, ENVELOPE, "a@b.c", "s", "t", 1)
        statements = [call.args[0] for call in db.execute.call_args_list]
        self.assertFalse(any("'sent'" in s or "email_attempts" in s for s in statements))

    def test_codes_and_tokens_are_never_saved(self):
        for template in ("otp", "magic_link", "password.reset", "invite"):
            db = make_db()
            email_worker.write_log(db, dict(ENVELOPE, type=template), "a@b.c", 1, "failed", "550")
            saved_email = db.execute.call_args_list[0].args[1]
            self.assertIsNone(saved_email[-1], template)

    def test_success_writes_sent_log(self):
        db = make_db()
        db.execute.return_value.fetchone.return_value = {"consumer": "email_worker"}
        with patch.object(email_worker.mailer, "send_mail_strict"):
            sent = email_worker.send_once(db, ENVELOPE, "a@b.c", "s", "t", 1)
        self.assertTrue(sent)
        self.assertEqual(db.execute.call_args.args[1][2], "sent")


class AdminRouteTests(unittest.TestCase):
    def client_for(self, role):
        app = FastAPI()
        app.include_router(admin_router.router)
        user = {"id": UUID(int=1), "company_id": UUID(int=2), "role": role}
        app.dependency_overrides[admin_router.current_user] = lambda: user
        return TestClient(app)

    def test_non_admin_gets_403_everywhere(self):
        client = self.client_for("member")
        self.assertEqual(client.get("/admin/emails").status_code, 403)
        self.assertEqual(client.post("/admin/emails/retry-failed").status_code, 403)
        self.assertEqual(client.post(f"/admin/emails/{UUID(int=5)}/retry").status_code, 403)

    def test_retry_republishes_failed_email_with_same_event_id(self):
        db = MagicMock()
        row = {"event_id": "EVENT1", "template": "invite", "priority": 1,
               "status": "failed", "payload": ENVELOPE["payload"]}
        db.execute.return_value.fetchone.side_effect = [{"event_id": "EVENT1"}, row]
        client = self.client_for("admin")
        with patch.object(admin_router.pool, "connection", side_effect=lambda: open_fake(db)), \
                patch.object(admin_router.queue, "publish") as publish:
            response = client.post(f"/admin/emails/{UUID(int=5)}/retry")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(publish.call_args.kwargs["event_id"], "EVENT1")

    def test_retry_refuses_an_email_that_is_not_failed(self):
        db = MagicMock()
        row = {"event_id": "EVENT1", "template": "invite", "priority": 1,
               "status": "sent", "payload": {}}
        db.execute.return_value.fetchone.side_effect = [{"event_id": "EVENT1"}, row]
        client = self.client_for("admin")
        with patch.object(admin_router.pool, "connection", side_effect=lambda: open_fake(db)):
            response = client.post(f"/admin/emails/{UUID(int=5)}/retry")
        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()
