"""Cache behaviour for storage health checks and Tesseract availability."""

from __future__ import annotations

import io
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.ocr import (  # noqa: E402
    clear_tesseract_availability_cache,
    ocr_image,
    tesseract_available,
)
from app.services.storage import (  # noqa: E402
    STORAGE_HEALTH_TTL_SECONDS,
    MemoryStorage,
    clear_storage_health_cache,
    ping_storage,
    set_storage_override,
)
from app.ttl_cache import TtlCache  # noqa: E402


def _client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (80, 40), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _ocr_data(text: str = "", conf: float = 10.0) -> dict[str, list[object]]:
    words = text.split()
    return {
        "text": words,
        "conf": [conf] * len(words),
        "block_num": [1] * len(words),
        "par_num": [1] * len(words),
        "line_num": [1] * len(words),
    }


class TtlCacheTests(unittest.TestCase):
    def test_expired_entry_is_a_miss(self) -> None:
        cache: TtlCache[str] = TtlCache()
        cache.set("error", 0.01)
        self.assertEqual(cache.get(), "error")
        time.sleep(0.02)
        self.assertIsNone(cache.get())

    def test_clear_drops_cached_value(self) -> None:
        cache: TtlCache[str] = TtlCache()
        cache.set("ok", 20)
        cache.clear()
        self.assertIsNone(cache.get())


class StorageHealthCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        set_storage_override(None)
        clear_storage_health_cache()

    def tearDown(self) -> None:
        set_storage_override(None)
        clear_storage_health_cache()

    def test_cache_hit_skips_repeat_storage_ping(self) -> None:
        with patch("app.services.storage._ping_storage_uncached", return_value="ok") as ping:
            self.assertEqual(ping_storage(), "ok")
            self.assertEqual(ping_storage(), "ok")
        self.assertEqual(ping.call_count, 1)

    def test_cached_failure_expires_and_retries(self) -> None:
        with patch("app.services.storage._ping_storage_uncached", side_effect=["error", "ok"]) as ping:
            self.assertEqual(ping_storage(), "error")
            self.assertEqual(ping_storage(), "error")
            self.assertEqual(ping.call_count, 1)
            with patch("app.ttl_cache.time.monotonic", return_value=time.monotonic() + STORAGE_HEALTH_TTL_SECONDS + 1):
                self.assertEqual(ping_storage(), "ok")
        self.assertEqual(ping.call_count, 2)

    def test_success_also_expires_after_ttl(self) -> None:
        with patch("app.services.storage._ping_storage_uncached", side_effect=["ok", "error"]) as ping:
            self.assertEqual(ping_storage(), "ok")
            with patch("app.ttl_cache.time.monotonic", return_value=time.monotonic() + STORAGE_HEALTH_TTL_SECONDS + 1):
                self.assertEqual(ping_storage(), "error")
        self.assertEqual(ping.call_count, 2)

    def test_override_bypasses_live_cache(self) -> None:
        with patch("app.services.storage._ping_storage_uncached", return_value="error") as ping:
            self.assertEqual(ping_storage(), "error")
            set_storage_override(MemoryStorage())
            self.assertEqual(ping_storage(), "ok")
            set_storage_override(None)
            self.assertEqual(ping_storage(), "error")
        self.assertEqual(ping.call_count, 2)

    def test_concurrent_hits_return_cached_status(self) -> None:
        with patch("app.services.storage._ping_storage_uncached", return_value="ok") as ping:
            self.assertEqual(ping_storage(), "ok")
            results: list[str] = []

            def worker() -> None:
                results.append(ping_storage())

            threads = [threading.Thread(target=worker) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(results, ["ok"] * 8)
        self.assertEqual(ping.call_count, 1)


class TesseractAvailabilityCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_tesseract_availability_cache()

    def tearDown(self) -> None:
        clear_tesseract_availability_cache()

    def test_cache_hit_skips_repeat_list_langs(self) -> None:
        completed = SimpleNamespace(returncode=0, stdout="List of available languages (1):\neng\n")
        with patch("app.services.ocr.configure_tesseract", return_value="tesseract"):
            with patch("app.services.ocr.subprocess.run", return_value=completed) as run:
                self.assertEqual(tesseract_available(), (True, True))
                self.assertEqual(tesseract_available(), (True, True))
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][1], "--list-langs")

    def test_cached_failure_expires_and_retries(self) -> None:
        failed = SimpleNamespace(returncode=1, stdout="")
        recovered = SimpleNamespace(returncode=0, stdout="eng\n")
        with patch("app.services.ocr.configure_tesseract", return_value="tesseract"):
            with patch("app.services.ocr.subprocess.run", side_effect=[failed, recovered]) as run:
                self.assertEqual(tesseract_available(), (True, False))
                self.assertEqual(tesseract_available(), (True, False))
                self.assertEqual(run.call_count, 1)
                with patch("app.ttl_cache.time.monotonic", return_value=time.monotonic() + 21):
                    self.assertEqual(tesseract_available(), (True, True))
        self.assertEqual(run.call_count, 2)

    def test_ocr_attempts_reuse_cached_availability(self) -> None:
        completed = SimpleNamespace(returncode=0, stdout="eng\n")
        with patch("app.services.ocr.configure_tesseract", return_value="tesseract"):
            with patch("app.services.ocr.subprocess.run", return_value=completed) as run:
                with patch("app.services.ocr.pytesseract.image_to_data", return_value=_ocr_data()):
                    result = ocr_image(_png_bytes())
        self.assertEqual(result.char_count, 0)
        self.assertEqual(run.call_count, 1)

    def test_timeout_failure_is_cached_then_retried(self) -> None:
        recovered = SimpleNamespace(returncode=0, stdout="eng\n")
        with patch("app.services.ocr.configure_tesseract", return_value="tesseract"):
            with patch(
                "app.services.ocr.subprocess.run",
                side_effect=[subprocess.TimeoutExpired(cmd="tesseract", timeout=10), recovered],
            ) as run:
                self.assertEqual(tesseract_available(), (False, False))
                self.assertEqual(tesseract_available(), (False, False))
                self.assertEqual(run.call_count, 1)
                with patch("app.ttl_cache.time.monotonic", return_value=time.monotonic() + 21):
                    self.assertEqual(tesseract_available(), (True, True))
        self.assertEqual(run.call_count, 2)


class HealthEndpointCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        set_storage_override(None)
        clear_storage_health_cache()
        clear_tesseract_availability_cache()

    def tearDown(self) -> None:
        set_storage_override(None)
        clear_storage_health_cache()
        clear_tesseract_availability_cache()

    def test_health_invokes_tesseract_detection_once_per_request(self) -> None:
        client = _client()
        with patch("app.api.health.ping_database", return_value=True):
            with patch("app.api.health.ping_storage", return_value="ok"):
                with patch("app.api.health.tesseract_available", return_value=(True, True)) as detect:
                    response = client.get("/api/health")
        self.assertEqual(detect.call_count, 1)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(
            set(body),
            {"status", "database", "tesseract", "tesseract_eng", "storage"},
        )
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["tesseract"], "ok")
        self.assertEqual(body["tesseract_eng"], "ok")
        self.assertEqual(body["storage"], "ok")

    def test_health_preserves_partial_tesseract_failure_semantics(self) -> None:
        client = _client()
        with patch("app.api.health.ping_database", return_value=True):
            with patch("app.api.health.ping_storage", return_value="ok"):
                with patch("app.api.health.tesseract_available", return_value=(True, False)):
                    response = client.get("/api/health")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["tesseract"], "error")
        self.assertEqual(body["tesseract_eng"], "error")
        self.assertEqual(body["storage"], "ok")
        self.assertEqual(body["database"], "ok")

    def test_health_retries_storage_after_cached_failure_expires(self) -> None:
        client = _client()
        with patch("app.api.health.ping_database", return_value=True):
            with patch("app.api.health.tesseract_available", return_value=(True, True)):
                with patch("app.services.storage._ping_storage_uncached", side_effect=["error", "ok"]) as ping:
                    first = client.get("/api/health")
                    second = client.get("/api/health")
                    self.assertEqual(first.status_code, 503)
                    self.assertEqual(first.json()["storage"], "error")
                    self.assertEqual(second.status_code, 503)
                    self.assertEqual(second.json()["storage"], "error")
                    self.assertEqual(ping.call_count, 1)
                    with patch(
                        "app.ttl_cache.time.monotonic",
                        return_value=time.monotonic() + STORAGE_HEALTH_TTL_SECONDS + 1,
                    ):
                        third = client.get("/api/health")
        self.assertEqual(third.status_code, 200)
        self.assertEqual(third.json()["storage"], "ok")
        self.assertEqual(third.json()["status"], "ok")
        self.assertEqual(ping.call_count, 2)
