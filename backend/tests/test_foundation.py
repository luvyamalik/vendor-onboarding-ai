"""Phase 2 foundation tests for config, health, errors, logging, and OpenAPI."""

from __future__ import annotations

import io
import logging
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.config import get_settings  # noqa: E402
from app.logging_setup import RedactingFilter, configure_logging, redact_text  # noqa: E402
from app.main import create_app  # noqa: E402


def _client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


class FoundationTests(unittest.TestCase):
    def test_app_starts_and_openapi_is_available(self) -> None:
        client = _client()
        docs = client.get("/docs")
        openapi = client.get("/openapi.json")
        self.assertEqual(docs.status_code, 200)
        self.assertEqual(openapi.status_code, 200)
        payload = openapi.json()
        self.assertEqual(payload["info"]["title"], "Vendor Onboarding AI")
        self.assertIn("/api/health", payload["paths"])

    def test_health_reports_real_database_status(self) -> None:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        self.assertTrue(database_url, "DATABASE_URL must be set for the live health check")
        client = _client()
        response = client.get("/api/health")
        body = response.json()
        self.assertEqual(body["database"], "ok")
        self.assertIn(body["tesseract"], {"ok", "error"})
        self.assertIn(body["tesseract_eng"], {"ok", "error"})
        self.assertIn(body["storage"], {"ok", "not_configured", "error"})
        if body["storage"] == "error":
            self.fail("storage ping failed")
        if (
            body["tesseract"] == "ok"
            and body["tesseract_eng"] == "ok"
            and body["storage"] == "ok"
        ):
            self.assertEqual(response.status_code, 200)
            self.assertEqual(body["status"], "ok")
        else:
            self.assertEqual(response.status_code, 503)
            self.assertEqual(body["status"], "error")
        self.assertNotIn("postgresql://", response.text)
        self.assertNotIn(database_url, response.text)

    def test_health_is_not_ok_when_database_ping_fails(self) -> None:
        client = _client()
        with patch("app.api.health.ping_database", return_value=False):
            response = client.get("/api/health")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["database"], "error")
        self.assertNotEqual(body["status"], "ok")

    def test_unknown_route_returns_structured_error(self) -> None:
        client = _client()
        response = client.get("/api/does-not-exist")
        self.assertEqual(response.status_code, 404)
        body = response.json()
        self.assertIn("error", body)
        self.assertEqual(body["error"]["code"], "NOT_FOUND")
        self.assertIn("message", body["error"])
        self.assertIn("details", body["error"])

    def test_redacts_secrets_and_account_numbers(self) -> None:
        sample = (
            "Authorization Bearer abc.def.ghi "
            "postgresql://postgres:secret@db.example.supabase.co:5432/postgres "
            "account 123456789012 PAN AABCT1234C"
        )
        redacted = redact_text(sample)
        self.assertNotIn("secret", redacted)
        self.assertNotIn("123456789012", redacted)
        self.assertNotIn("AABCT1234C", redacted)
        self.assertNotIn("postgresql://postgres:secret@", redacted)
        self.assertIn("[REDACTED_DATABASE_URL]", redacted)
        self.assertIn("[REDACTED_ACCOUNT]", redacted)
        self.assertIn("[REDACTED_PAN]", redacted)

    def test_logs_do_not_print_database_url(self) -> None:
        configure_logging("INFO")
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.addFilter(RedactingFilter())
        logger = logging.getLogger("phase2.redaction")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        database_url = os.environ.get("DATABASE_URL", "postgresql://postgres:secret@localhost/postgres")
        logger.info("connecting with %s", database_url)
        output = stream.getvalue()
        logger.removeHandler(handler)
        self.assertNotIn(database_url, output)
        self.assertIn("[REDACTED_DATABASE_URL]", output)

    def test_cors_allows_configured_origin(self) -> None:
        os.environ["CORS_ORIGINS"] = "http://localhost:5173"
        client = _client()
        response = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_settings_safe_dict_omits_secret_values(self) -> None:
        get_settings.cache_clear()
        settings = get_settings()
        safe = settings.safe_dict()
        dumped = str(safe)
        if settings.database_url:
            self.assertNotIn(settings.database_url, dumped)
        self.assertNotIn("database_url", safe)
        self.assertIn("database_url_set", safe)


if __name__ == "__main__":
    unittest.main()
