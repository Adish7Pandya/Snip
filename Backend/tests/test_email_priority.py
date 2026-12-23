import unittest
from unittest.mock import MagicMock, patch
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import notifications as notifications_router
from app.services import email_queue
from app.services.email_templates import render_email


class SecurityEmailTests(unittest.TestCase):
    def test_security_email_is_published_with_priority_9(self):
        with patch.object(email_queue.queue, "publish") as publish:
            email_queue.queue_or_send("otp", {"email": "a@b.c", "code": "123456"}, print, ())
        self.assertEqual(publish.call_args.args[1], "email.send")
        self.assertEqual(publish.call_args.kwargs["priority"], 9)

    def test_falls_back_to_inline_send_when_rabbitmq_is_down(self):
        fallback = MagicMock()
        with patch.object(email_queue.queue, "publish", side_effect=OSError("down")):
            email_queue.queue_or_send("otp", {}, fallback, ("a@b.c", "123456"))
        fallback.assert_called_once_with("a@b.c", "123456")

    def test_helper_defers_the_work_to_a_background_task(self):
        tasks = MagicMock()
        email_queue.queue_security_email("otp", {}, tasks, print, "x")
        tasks.add_task.assert_called_once()

    def test_templates_render(self):
        to, subject, body = render_email("otp", {"email": "a@b.c", "code": "042913"})
        self.assertEqual(to, "a@b.c")
        self.assertIn("042913", subject)
        self.assertIsNotNone(render_email("password.reset", {"email": "a@b.c", "token": "t"}))
        self.assertIsNotNone(render_email("digest", {"email": "a@b.c"}))


class PreferenceTests(unittest.TestCase):
    def put(self, event_type, email):
        app = FastAPI()
        app.include_router(notifications_router.router)
        app.dependency_overrides[notifications_router.current_user] = lambda: {"id": UUID(int=1)}
        with patch.object(notifications_router, "pool"):
            return TestClient(app).put(
                "/notifications/prefs",
                json={"event_type": event_type, "in_app": True, "email": email},
            )

    def test_cannot_turn_off_security_emails(self):
        self.assertEqual(self.put("otp", False).status_code, 422)
        self.assertEqual(self.put("password.reset", False).status_code, 422)

    def test_other_emails_can_be_turned_off(self):
        self.assertEqual(self.put("link.shared", False).status_code, 200)


if __name__ == "__main__":
    unittest.main()
