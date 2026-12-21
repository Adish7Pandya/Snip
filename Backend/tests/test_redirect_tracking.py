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
    def test_trusted_proxy_ip_is_used_for_limiter(self):
        request = make_request(
            "10.0.0.2",
            [(b"x-forwarded-for", b"203.0.113.10, 10.0.0.1")],
        )
        with patch.object(rate_limit, "TRUSTED_PROXY_IPS", ["10.0.0.0/8"]):
            self.assertEqual(rate_limit.request_ip(request), "203.0.113.10")

    def test_click_stores_hash_of_resolved_client_ip(self):
        request = make_request(
            "10.0.0.2",
            [
                (b"user-agent", b"Mozilla/5.0"),
                (b"referer", b"https://example.com"),
            ],
        )
        db = MagicMock()
        with patch.object(clicks.pool, "connection") as connection:
            connection.return_value.__enter__.return_value = db
            clicks.record_click("link-id", request, "203.0.113.10")

        params = db.execute.call_args.args[1]
        self.assertEqual(params[0], "link-id")
        self.assertEqual(params[1], "https://example.com")
        self.assertEqual(params[3], hashlib.sha256(b"203.0.113.10").hexdigest())
        self.assertNotIn("203.0.113.10", params)
        db.execute.assert_called_once()

    def test_test_run_does_not_store_click(self):
        request = make_request(
            "203.0.113.10",
            [(b"x-snip-test-run", b"true")],
        )
        with patch.object(clicks.pool, "connection") as connection:
            clicks.record_click("link-id", request, "203.0.113.10")
        connection.assert_not_called()

    def test_bot_request_does_not_store_click(self):
        request = make_request(
            "203.0.113.10",
            [(b"user-agent", b"facebookexternalhit/1.1")],
        )
        with patch.object(clicks.pool, "connection") as connection:
            clicks.record_click("link-id", request, "203.0.113.10")
        connection.assert_not_called()

    def test_redis_decision_is_used_and_counters_are_audited(self):
        redis = MagicMock()
        redis.eval.return_value = [0, 0, 60, rate_limit.IP_LIMIT]
        with (
            patch.object(rate_limit, "redis", redis),
            patch.object(rate_limit, "store_counts") as store_counts,
        ):
            result = rate_limit.check_rate_limit("203.0.113.10", "abc", now=120)

        self.assertFalse(result["allowed"])
        self.assertEqual(result["retry_after"], 60)
        store_counts.assert_called_once()
        redis.eval.assert_called_once()


if __name__ == "__main__":
    unittest.main()
