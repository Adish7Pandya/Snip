import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import queue
from app.routers import reports as reports_router
from app.schemas.models import ReportCreate
from app.services import report_files
from app.workers import report_worker
from types import SimpleNamespace

USER = {
    "id": UUID("11111111-1111-1111-1111-111111111111"),
    "company_id": UUID("22222222-2222-2222-2222-222222222222"),
}
WORKSPACE_ID = UUID("33333333-3333-3333-3333-333333333333")
REPORT_ID = UUID("44444444-4444-4444-4444-444444444444")
ROW = {
    "id": REPORT_ID,
    "company_id": USER["company_id"],
    "workspace_id": WORKSPACE_ID,
    "requested_by": USER["id"],
    "file_format": "csv",
    "date_from": "2026-12-01",
    "date_to": "2026-12-22",
    "status": "queued",
    "progress": 0,
    "file_key": None,
    "expires_at": datetime.now(timezone.utc) + timedelta(days=7),
}
CLICK_ROWS = [
    {
        "clicked_at": datetime(2026, 12, 22, 10, 30, tzinfo=timezone.utc),
        "title": "Spring sale",
        "code": "sale123",
        "referrer": "https://example.com",
        "device": "mobile",
    }
]


class FakeDb:
    def __init__(self):
        self.inserted = None
        self.recent = None
        self.download_row = None
        self.calls = []
        self.processed = set()

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        if sql.startswith("SELECT wm.role"):
            return FakeResult({"role": "member"})
        if sql.startswith("SELECT id, status, progress"):
            return FakeResult(self.recent)
        if sql.startswith("SELECT r.id, r.workspace_id"):
            return FakeRows([])
        if sql.startswith("INSERT INTO reports"):
            self.inserted = dict(ROW)
            return FakeResult(self.inserted)
        if sql.startswith("UPDATE reports"):
            return FakeResult(None)
        if sql.startswith("SELECT r."):
            return FakeResult(self.download_row)
        if sql.startswith("SELECT 1 FROM processed_events"):
            return FakeResult({"one": 1} if params[1] in self.processed else None)
        if sql.startswith("INSERT INTO processed_events"):
            if params[1] in self.processed:
                return FakeResult(None)
            self.processed.add(params[1])
            return FakeResult({"consumer": params[0]})
        if sql.startswith("SELECT c.clicked_at"):
            return FakeRows(CLICK_ROWS)
        if sql in {"BEGIN", "COMMIT", "ROLLBACK"}:
            return FakeResult(None)
        raise AssertionError(f"unexpected SQL: {sql}")


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeRows(FakeResult):
    def fetchall(self):
        return self.row


@contextmanager
def open_fake(db):
    yield db


def make_client():
    app = FastAPI()
    app.include_router(reports_router.router)
    app.dependency_overrides[reports_router.current_user] = lambda: USER
    return TestClient(app)


class ReportRouteTests(unittest.TestCase):
    def test_create_report_returns_202_and_queues_one_event(self):
        db = FakeDb()
        client = make_client()
        body = {
            "workspace_id": str(WORKSPACE_ID),
            "date_from": "2026-12-01",
            "date_to": "2026-12-22",
            "file_format": "csv",
        }

        with (
            patch.object(reports_router.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(reports_router.queue, "publish") as publish,
        ):
            response = client.post("/reports", json=body)

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "queued")
        self.assertFalse(response.json()["reused"])
        publish.assert_called_once()
        self.assertEqual(publish.call_args.args[1], queue.REPORTS_QUEUE)
        self.assertEqual(publish.call_args.args[2], "report.requested")
        self.assertEqual(publish.call_args.args[3]["report_id"], str(REPORT_ID))

    def test_create_report_stays_under_200_ms(self):
        db = FakeDb()
        client = make_client()
        body = {
            "workspace_id": str(WORKSPACE_ID),
            "date_from": "2026-12-01",
            "date_to": "2026-12-22",
            "file_format": "pdf",
        }

        started = time.perf_counter()
        with (
            patch.object(reports_router.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(reports_router.queue, "publish"),
        ):
            response = client.post("/reports", json=body)
        elapsed_ms = (time.perf_counter() - started) * 1000

        self.assertEqual(response.status_code, 202)
        self.assertLess(elapsed_ms, 200)

    def test_list_reports_returns_only_the_current_user_rows(self):
        db = FakeDb()
        db.calls = []
        client = make_client()

        with patch.object(
            reports_router.pool, "connection", side_effect=lambda: open_fake(db)
        ):
            response = client.get("/reports")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_same_idempotency_key_reuses_the_existing_request(self):
        db = FakeDb()
        db.recent = {"id": REPORT_ID, "status": "ready", "progress": 100,
                     "file_format": "csv", "created_at": "2026-12-22T00:00:00Z"}
        client = make_client()
        body = {
            "workspace_id": str(WORKSPACE_ID),
            "date_from": "2026-12-01",
            "date_to": "2026-12-22",
            "file_format": "csv",
        }

        with (
            patch.object(reports_router.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(reports_router.queue, "publish") as publish,
        ):
            response = client.post(
                "/reports", json=body, headers={"Idempotency-Key": "same-key"}
            )

        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.json()["reused"])
        self.assertEqual(response.json()["id"], str(REPORT_ID))
        publish.assert_not_called()

    def test_bad_date_range_is_rejected(self):
        client = make_client()
        body = {
            "workspace_id": str(WORKSPACE_ID),
            "date_from": "2026-12-22",
            "date_to": "2026-12-01",
            "file_format": "pdf",
        }
        response = client.post("/reports", json=body)
        self.assertEqual(response.status_code, 422)

    def test_expired_download_returns_410(self):
        db = FakeDb()
        db.download_row = dict(ROW, status="ready", file_key="reports/file.csv",
                               expires_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
        client = make_client()

        class FrozenDateTime:
            @staticmethod
            def now(tz=None):
                return datetime(2026, 12, 22, tzinfo=timezone.utc)

        with (
            patch.object(reports_router.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(reports_router, "datetime", FrozenDateTime),
        ):
            response = client.get(f"/reports/{REPORT_ID}/download")
        self.assertEqual(response.status_code, 410)

    def test_ready_download_returns_the_stored_file(self):
        db = FakeDb()
        db.download_row = dict(ROW, status="ready", file_key="reports/file.csv")
        client = make_client()

        with (
            patch.object(reports_router.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(
                reports_router.storage,
                "read_report_file",
                return_value=(b"col\nvalue\n", "text/csv"),
            ),
        ):
            response = client.get(f"/reports/{REPORT_ID}/download")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"col\nvalue\n")
        self.assertIn("attachment", response.headers["content-disposition"])


class ReportWorkerTests(unittest.TestCase):
    def setUp(self):
        self.report = dict(ROW)
        self.db = FakeDb()
        self.db.download_row = self.report
        self.envelope = {
            "event_id": "event-1",
            "type": "report.requested",
            "company_id": str(USER["company_id"]),
            "payload": {"report_id": str(REPORT_ID)},
        }

    def test_worker_marks_ready_acknowledges_and_publishes(self):
        db = self.db
        channel = MagicMock()
        method = MagicMock(delivery_tag=12)

        with (
            patch.object(report_worker.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(report_worker.storage, "save_report_file",
                         return_value="reports/file.csv"),
            patch.object(report_worker, "build_file",
                         return_value=(b"csv", "text/csv", "csv")),
            patch.object(report_worker, "publish_ready") as publish_ready,
        ):
            report_worker.handle_report(channel, method, self.envelope)

        statuses = [
            (params[0], params[1])
            for sql, params in db.calls
            if sql.startswith("UPDATE reports SET status = %s, progress = %s")
        ]
        self.assertIn(("running", 10), statuses)
        self.assertIn(("running", 60), statuses)
        ready_rows = [
            params
            for sql, params in db.calls
            if sql.startswith("UPDATE reports SET status = 'ready'")
        ]
        self.assertEqual(len(ready_rows), 1)
        self.assertEqual(ready_rows[0][0], "reports/file.csv")
        channel.basic_ack.assert_called_once_with(delivery_tag=12)
        channel.basic_nack.assert_not_called()
        publish_ready.assert_called_once()

    def test_duplicate_delivery_is_acknowledged_without_new_work(self):
        db = self.db
        db.processed.add("event-1")
        channel = MagicMock()
        method = MagicMock(delivery_tag=13)

        with (
            patch.object(report_worker.pool, "connection", side_effect=lambda: open_fake(db)),
            patch.object(report_worker, "build_file") as build_file,
        ):
            report_worker.handle_report(channel, method, self.envelope)

        build_file.assert_not_called()
        channel.basic_ack.assert_called_once_with(delivery_tag=13)

    def test_forced_failure_retries_then_marks_failed(self):
        channel = MagicMock()
        method = MagicMock(delivery_tag=20)
        properties = SimpleNamespace(headers={})

        with (
            patch.object(report_worker.pool, "connection", side_effect=lambda: open_fake(self.db)),
            patch.object(report_worker, "build_file", side_effect=RuntimeError("forced report failure")),
            patch.object(report_worker.queue, "publish") as publish,
        ):
            # First failure schedules the 30-second retry queue.
            report_worker.handle_report(channel, method, self.envelope, properties)
            self.assertEqual(publish.call_args.args[1], report_worker.REPORT_RETRY_QUEUES[0])

            # After three retries, the worker marks the report failed and dead-letters it.
            properties.headers = {
                "x-death": [
                    {"queue": report_worker.REPORT_RETRY_QUEUES[0], "count": 1},
                    {"queue": report_worker.REPORT_RETRY_QUEUES[1], "count": 1},
                    {"queue": report_worker.REPORT_RETRY_QUEUES[2], "count": 1},
                ]
            }
            report_worker.handle_report(channel, method, self.envelope, properties)

        statuses = [
            (params[0], params[2])
            for sql, params in self.db.calls
            if sql.startswith("UPDATE reports SET status = %s, progress = %s")
        ]
        self.assertIn(("failed", "forced report failure"), statuses)
        channel.basic_nack.assert_called_once_with(delivery_tag=20, requeue=False)


class ReportFileTests(unittest.TestCase):
    def test_csv_contains_one_line_per_click(self):
        content = report_files.build_csv(CLICK_ROWS).decode("utf-8")
        self.assertIn("Spring sale", content)
        self.assertIn("2026-12-22 10:30", content)

    def test_pdf_starts_with_a_pdf_header(self):
        content = report_files.build_pdf(CLICK_ROWS, ROW)
        self.assertTrue(content.startswith(b"%PDF"))

    def test_pdf_handles_an_empty_report(self):
        content = report_files.build_pdf([], ROW)
        self.assertTrue(content.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
