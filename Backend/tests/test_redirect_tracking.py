import hashlib
import unittest
from unittest.mock import MagicMock, patch

from starlette.requests import Request

from app.core import rate_limit
from app.services import clicks


def make_request(client_ip, headers=None):
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": headers or [],
            "client": (client_ip, 12345),
            "server": ("testserver", 80),
            "scheme": "http",
            "http_version": "1.1",
            "query_string": b"",
        }
    )


class RedirectTrackingTests(unittest.TestCase):
    def setUp(self):
        clicks.reset_buffer()

    def test_forwarded_header_is_ignored_for_limiter(self):
        request = make_request(
            "10.0.0.2",
            [(b"x-forwarded-for", b"203.0.113.10, 10.0.0.1")],
        )
        self.assertEqual(rate_limit.request_ip(request), "10.0.0.2")

    def test_click_payload_uses_hash_of_resolved_client_ip(self):
        request = make_request(
            "10.0.0.2",
            [
                (b"user-agent", b"Mozilla/5.0"),
                (b"referer", b"https://example.com"),
            ],
        )
        payload = clicks.build_click_payload(
            "link-id", "company-id", request, "203.0.113.10"
        )

        self.assertEqual(payload["link_id"], "link-id")
        self.assertEqual(payload["company_id"], "company-id")
        self.assertEqual(payload["referrer"], "https://example.com")
        self.assertEqual(payload["ip_hash"], hashlib.sha256(b"203.0.113.10").hexdigest())
        self.assertNotIn("203.0.113.10", str(payload))

    def test_test_run_does_not_build_click_payload(self):
        request = make_request(
            "203.0.113.10",
            [(b"x-snip-test-run", b"true")],
        )
        self.assertIsNone(
            clicks.build_click_payload("link-id", "company-id", request, "203.0.113.10")
        )

    def test_bot_request_does_not_build_click_payload(self):
        request = make_request(
            "203.0.113.10",
            [(b"user-agent", b"facebookexternalhit/1.1")],
        )
        self.assertIsNone(
            clicks.build_click_payload("link-id", "company-id", request, "203.0.113.10")
        )

    def test_publish_buffers_click_when_rabbitmq_is_down(self):
        payload = {"company_id": "company-id", "link_id": "link-id"}
        with patch.object(clicks.queue, "publish", side_effect=OSError("down")):
            clicks.publish_click(payload)
            self.assertEqual(clicks.buffer_stats()["buffered"], 1)

        with patch.object(clicks.queue, "publish", return_value={"event_id": "1"}) as publish:
            clicks.flush_click_buffer()
            publish.assert_called_once()
            self.assertEqual(publish.call_args.args[2], "click.recorded")
        self.assertEqual(clicks.buffer_stats()["buffered"], 0)

    def test_buffer_stops_at_1000_and_counts_drops(self):
        payload = {"company_id": "company-id", "link_id": "link-id"}
        for _ in range(1001):
            clicks.buffer_click(payload)

        stats = clicks.buffer_stats()
        self.assertEqual(stats["buffered"], 1000)
        self.assertEqual(stats["dropped"], 1)

    def test_redis_decision_is_used(self):
        redis = MagicMock()
        redis.eval.return_value = [0, 0, 60, rate_limit.IP_LIMIT]
        with patch.object(rate_limit, "redis", redis):
            result = rate_limit.check_rate_limit("203.0.113.10", "abc", now=120)

        self.assertFalse(result["allowed"])
        self.assertEqual(result["retry_after"], 60)
        redis.eval.assert_called_once()


if __name__ == "__main__":
    unittest.main()
