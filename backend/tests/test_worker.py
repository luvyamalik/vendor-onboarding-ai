"""Phase 7 worker, job reliability, and concurrency tests. Synthetic data only."""

from __future__ import annotations

import hashlib
import os
import sys
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.db import DatabaseUnavailable, get_connection  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.extraction import ExtractionResult, FieldEvidence, PageEvidence  # noqa: E402
from app.services.jobs import (  # noqa: E402
    LostOwnershipError,
    RetryableJobError,
    claim_job,
    complete_job,
    recover_stale_jobs,
    reprocess_submission,
    retry_or_fail_job,
    write_heartbeat,
)
from app.services.pipeline import persist_owned_extraction, persist_owned_ocr_audit, process_claimed_job  # noqa: E402
from app.services.storage import MemoryStorage, set_storage_override  # noqa: E402
from app.validation.formats import GSTIN_CHARS  # noqa: E402
from app.validation.persistence import persist_validation  # noqa: E402
from app.worker import Worker  # noqa: E402

NAME = "Northstar Components Private Limited"
IFSC = "HDFC0001234"
ADDRESS = "22 Industrial Estate, Pune, Maharashtra 411001"
DEMO_SUBMISSION_ID = "7c039864-246a-4e42-b2b4-4c564bd481fa"
APEX_PAN = "AABCA1234C"
PDF_BYTES = b"%PDF-1.4 phase7 synthetic document"


def _gstin_for(pan: str) -> str:
    body = f"27{pan}1Z"
    total = 0
    factor = 1
    for char in body:
        code = GSTIN_CHARS.index(char)
        product = code * factor
        total += product // 36 + product % 36
        factor = 2 if factor == 1 else 1
    return body + GSTIN_CHARS[(36 - (total % 36)) % 36]


def _identity() -> dict[str, str]:
    token = uuid.uuid4()
    number = token.int
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    pan_letters = "".join(letters[(number >> (index * 5)) % 26] for index in range(5))
    pan = f"{pan_letters[:3]}C{pan_letters[3]}{number % 10000:04d}{pan_letters[4]}"
    return {
        "legal_name": f"Phase Seven {token.hex} Private Limited",
        "pan": pan,
        "gstin": _gstin_for(pan),
        "cin": f"U25190MH2018PTC{number % 1000000:06d}",
        "account": f"{200000000000 + (number % 700000000000)}",
    }


def _form(ids: dict[str, str]) -> dict[str, str]:
    return {
        "legal_name": ids["legal_name"],
        "pan": ids["pan"],
        "gstin": ids["gstin"],
        "cin": ids["cin"],
        "registered_address": ADDRESS,
        "contact_name": "Priya Shah",
        "email": "phase7.vendor@test.local",
        "phone": "9876543210",
        "account_holder_name": ids["legal_name"],
        "account_number": ids["account"],
        "ifsc": IFSC,
    }


def _fields_for(doc_type: str, ids: dict[str, str], *, mismatch: bool = False) -> dict[str, str]:
    pan = "AAACT9999C" if mismatch and doc_type == "pan_card" else ids["pan"]
    mapping = {
        "pan_card": {"legal_name": ids["legal_name"], "pan": pan},
        "gst_certificate": {"legal_name": ids["legal_name"], "gstin": ids["gstin"], "pan": ids["pan"]},
        "incorporation_certificate": {"legal_name": ids["legal_name"], "cin": ids["cin"]},
        "bank_proof": {
            "account_holder": ids["legal_name"],
            "account_number": ids["account"],
            "ifsc": IFSC,
        },
    }
    return mapping[doc_type]


def _result(
    doc_type: str,
    ids: dict[str, str],
    *,
    status: str = "success",
    mismatch: bool = False,
    confidence: float = 0.92,
) -> ExtractionResult:
    fields = _fields_for(doc_type, ids, mismatch=mismatch)
    raw = f"{doc_type} {ids['legal_name']} {ADDRESS} {' '.join(fields.values())}"
    evidence = [
        FieldEvidence(
            field_name=name,
            raw_value=value,
            normalized_value=value,
            page_number=1,
            evidence_snippet=value,
            ocr_supported=True,
            vision_supported=True,
            format_valid=True,
            groq_confidence=confidence,
            combined_confidence=confidence if status == "success" else min(confidence, 0.4),
            source="native_text",
        )
        for name, value in fields.items()
    ]
    return ExtractionResult(
        extraction_mode="fixture",
        extraction_method="native_pdf" if status != "failed" else "failed",
        status=status,
        pages=[
            PageEvidence(
                page_number=1,
                extraction_method="native_pdf",
                raw_text=raw if status != "failed" else "",
                ocr_mean_confidence=None,
                rotation_applied=0,
                render_dpi=None,
                char_count=len(raw) if status != "failed" else 0,
                status="success" if status == "success" else status,
            )
        ],
        fields=evidence if status != "failed" else [],
        raw_text=raw if status != "failed" else "",
        ocr_mean_confidence=None,
        used_vision_verification=False,
        detected_doc_type=doc_type,
        doc_type_confidence=0.95,
        overall_confidence=confidence if status == "success" else 0.3,
        groq_response={"extraction_mode": "fixture"},
        model_name="fixture",
        error_message="Document unreadable." if status == "failed" else None,
        pages_processed=1,
        text_char_count=len(raw) if status != "failed" else 0,
    )


class WorkerJobTests(unittest.TestCase):
    storage: MemoryStorage

    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for worker tests")
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('public.worker_heartbeats')")
                if cur.fetchone()[0] is None:
                    raise unittest.SkipTest("worker_heartbeats migration is not applied")
            conn.commit()

    def setUp(self) -> None:
        self.storage = MemoryStorage()
        set_storage_override(self.storage)
        self.ids = _identity()
        self.created_submission_ids: list[uuid.UUID] = []
        self.vendor_id, self.user_id, self.submission_id, self.job_id = self._queued_packet()

    def tearDown(self) -> None:
        set_storage_override(None)
        self._release_test_jobs()

    def _release_test_jobs(self) -> None:
        ids = [str(item) for item in self.created_submission_ids]
        if not ids:
            return
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET status = 'cancelled',
                        locked_by = NULL,
                        locked_at = NULL,
                        timeout_at = NULL,
                        updated_at = now(),
                        last_error = 'Phase 7 test cleanup.'
                    WHERE submission_id::text = ANY(%s)
                      AND status IN ('queued', 'running')
                    """,
                    (ids,),
                )
            conn.commit()

    def _queued_packet(
        self,
        *,
        ids: dict[str, str] | None = None,
        doc_types: tuple[str, ...] | None = None,
        status: str = "queued",
        decision: str | None = None,
        store_files: bool = True,
    ) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
        ids = ids or self.ids
        vendor_id = uuid.uuid4()
        user_id = uuid.uuid4()
        submission_id = uuid.uuid4()
        job_id = uuid.uuid4()
        form = _form(ids)
        types = doc_types or (
            "pan_card",
            "gst_certificate",
            "incorporation_certificate",
            "bank_proof",
        )
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO vendors (id, current_status) VALUES (%s, %s)", (vendor_id, status))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    """,
                    (user_id, f"phase7.{user_id.hex}@test.local", hash_password("Phase7Test#2026"), vendor_id),
                )
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by
                    )
                    VALUES (%s, %s, 1, %s, 'queued', %s::jsonb, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        submission_id,
                        vendor_id,
                        status,
                        __import__("json").dumps(form),
                        ids["legal_name"],
                        ids["pan"],
                        ids["gstin"],
                        ids["cin"],
                        ids["account"],
                        user_id,
                    ),
                )
                for doc_type in types:
                    document_id = uuid.uuid4()
                    object_path = f"{vendor_id}/{submission_id}/{doc_type}.pdf"
                    storage_path = f"vendor-docs/{object_path}"
                    digest = hashlib.sha256(PDF_BYTES).hexdigest()
                    cur.execute(
                        """
                        INSERT INTO documents (
                            id, submission_id, doc_type, storage_path, original_filename, mime_type,
                            detected_signature, file_size_bytes, page_count, sha256
                        )
                        VALUES (%s, %s, %s, %s, %s, 'application/pdf', 'pdf', %s, 1, %s)
                        """,
                        (
                            document_id,
                            submission_id,
                            doc_type,
                            storage_path,
                            f"{doc_type}.pdf",
                            len(PDF_BYTES),
                            digest,
                        ),
                    )
                    if store_files:
                        self.storage.upload(object_path, PDF_BYTES, "application/pdf")
                cur.execute(
                    """
                    INSERT INTO processing_jobs (
                        id, submission_id, attempt, status, stage, idempotency_key
                    )
                    VALUES (%s, %s, 1, 'queued', 'queued', %s)
                    """,
                    (job_id, submission_id, f"{submission_id}:1"),
                )
                cur.execute(
                    """
                    UPDATE vendors
                    SET current_submission_id = %s, current_status = %s, updated_at = now()
                    WHERE id = %s
                    """,
                    (submission_id, status if decision is None else decision, vendor_id),
                )
            conn.commit()
        self.created_submission_ids.append(submission_id)
        return vendor_id, user_id, submission_id, job_id

    def _extractor(
        self,
        *,
        status: str = "success",
        mismatch: bool = False,
        fail_times: int = 0,
        error: Exception | None = None,
        confidence: float = 0.92,
        hold: threading.Event | None = None,
        started: threading.Event | None = None,
    ):
        state = {"fails": 0}

        def extract(*, content, doc_type, submission_id, document_id, attempt, persist=False, groq_client=None):
            if started:
                started.set()
            if hold:
                hold.wait(5)
            if error and state["fails"] < fail_times:
                state["fails"] += 1
                raise error
            return _result(doc_type, self.ids, status=status, mismatch=mismatch, confidence=confidence)

        return extract

    def _worker(self, extractor=None, submission_id=None) -> Worker:
        return Worker(
            worker_id=f"test-{uuid.uuid4().hex[:8]}",
            poll_seconds=0.05,
            submission_ids=[submission_id or self.submission_id],
            extractor=extractor or self._extractor(),
            timeout_seconds=30,
        )

    def _job(self, job_id=None) -> dict:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT * FROM processing_jobs WHERE id = %s", (job_id or self.job_id,))
                row = cur.fetchone()
            conn.commit()
        return dict(row)

    def _submission(self, submission_id=None) -> dict:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT * FROM submissions WHERE id = %s", (submission_id or self.submission_id,))
                row = cur.fetchone()
            conn.commit()
        return dict(row)

    def _count(self, sql: str, params: tuple) -> int:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                value = cur.fetchone()[0]
            conn.commit()
        return int(value)

    def test_01_successful_end_to_end_processing(self) -> None:
        result = self._worker().run_once()
        self.assertEqual(result["outcome"], "succeeded")
        self.assertEqual(result["decision"], "approved")
        self.assertEqual(self._job()["status"], "succeeded")
        submission = self._submission()
        self.assertEqual(submission["status"], "approved")
        self.assertEqual(submission["decision"], "approved")
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s", (self.submission_id,)),
            1,
        )

    def test_02_multiple_queued_jobs(self) -> None:
        other_ids = _identity()
        _, _, other_submission, other_job = self._queued_packet(ids=other_ids)
        worker = Worker(
            worker_id=f"test-{uuid.uuid4().hex[:8]}",
            submission_ids=[self.submission_id, other_submission],
            extractor=lambda **kwargs: self._extract_for(
                other_ids if kwargs["submission_id"] == other_submission else self.ids,
                **kwargs,
            ),
            timeout_seconds=30,
        )
        first = worker.run_once()
        second = worker.run_once()
        self.assertEqual(first["outcome"], "succeeded")
        self.assertEqual(second["outcome"], "succeeded")
        self.assertEqual(self._job()["status"], "succeeded")
        self.assertEqual(self._job(other_job)["status"], "succeeded")

    def _extract_for(self, ids, **kwargs):
        return _result(kwargs["doc_type"], ids)

    def _documents(self, submission_id=None) -> list[dict]:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, doc_type, storage_path
                    FROM documents
                    WHERE submission_id = %s
                    ORDER BY doc_type
                    """,
                    (submission_id or self.submission_id,),
                )
                rows = [dict(row) for row in cur.fetchall()]
            conn.commit()
        return rows

    def _expire_lease(self, job_id=None) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET locked_at = now() - interval '10 seconds',
                        timeout_at = now() - interval '1 second'
                    WHERE id = %s
                    """,
                    (job_id or self.job_id,),
                )
            conn.commit()

    def test_03_two_workers_competing_for_the_same_job(self) -> None:
        claimed: list[dict | None] = []

        def claim(worker_id: str) -> None:
            claimed.append(claim_job(worker_id, submission_ids=[self.submission_id], timeout_seconds=30))

        threads = [threading.Thread(target=claim, args=(f"worker-{index}",)) for index in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        winners = [item for item in claimed if item is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self._job()["status"], "running")
        self.assertEqual(self._job()["locked_by"], winners[0]["locked_by"])

    def test_04_worker_crash_after_job_claim(self) -> None:
        claimed = claim_job("crash-worker", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed)
        self.assertEqual(self._job()["status"], "running")
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE processing_jobs SET locked_at = now() - interval '10 seconds' WHERE id = %s",
                    (self.job_id,),
                )
            conn.commit()
        recovered = recover_stale_jobs(timeout_seconds=2, submission_ids=[self.submission_id])
        self.assertGreaterEqual(recovered, 1)
        self.assertEqual(self._job()["status"], "queued")
        self.assertIsNone(self._job()["locked_by"])

    def test_05_stale_job_recovery(self) -> None:
        claimed = claim_job("stale-worker", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed)
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET locked_at = now() - interval '10 seconds', attempts = max_attempts
                    WHERE id = %s
                    """,
                    (self.job_id,),
                )
            conn.commit()
        recover_stale_jobs(timeout_seconds=2, submission_ids=[self.submission_id])
        self.assertEqual(self._job()["status"], "failed")
        self.assertEqual(self._submission()["status"], "failed")
        self.assertIsNone(self._submission()["decision"])

    def test_06_database_connection_interruption(self) -> None:
        worker = self._worker()
        with patch("app.services.pipeline._load_context", side_effect=DatabaseUnavailable("Database connection failed")):
            result = worker.run_once()
        self.assertEqual(result["outcome"], "queued")
        job = self._job()
        self.assertEqual(job["status"], "queued")
        self.assertGreaterEqual(job["attempts"], 1)
        self.assertIsNone(self._submission()["decision"])

    def test_07_storage_download_failure(self) -> None:
        self.storage.fail_on_path_contains = str(self.submission_id)
        result = self._worker().run_once()
        self.assertEqual(result["outcome"], "queued")
        self.assertEqual(self._job()["status"], "queued")
        self.assertIsNone(self._submission()["decision"])

    def test_08_groq_temporary_failure_and_retry(self) -> None:
        extractor = self._extractor(fail_times=1, error=RetryableJobError("Groq temporary failure"))
        first = self._worker(extractor).run_once()
        self.assertEqual(first["outcome"], "queued")
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE processing_jobs SET available_at = now() WHERE id = %s", (self.job_id,))
            conn.commit()
        second = self._worker(extractor).run_once()
        self.assertEqual(second["outcome"], "succeeded")
        self.assertEqual(self._submission()["decision"], "approved")

    def test_09_groq_permanent_failure(self) -> None:
        result = self._worker(self._extractor(status="failed")).run_once()
        self.assertEqual(result["outcome"], "succeeded")
        submission = self._submission()
        self.assertEqual(submission["decision"], "pending")
        self.assertEqual(self._job()["status"], "succeeded")

    def test_10_unreadable_document(self) -> None:
        result = self._worker(self._extractor(status="failed")).run_once()
        self.assertEqual(result["decision"], "pending")
        self.assertNotEqual(self._submission()["status"], "failed")
        self.assertEqual(self._job()["status"], "succeeded")

    def test_11_low_confidence_extraction(self) -> None:
        result = self._worker(self._extractor(status="low_confidence", confidence=0.4)).run_once()
        self.assertEqual(result["decision"], "pending")
        self.assertEqual(self._submission()["status"], "pending")

    def test_12_validation_rejection(self) -> None:
        result = self._worker(self._extractor(mismatch=True)).run_once()
        self.assertEqual(result["decision"], "rejected")
        self.assertEqual(self._submission()["status"], "rejected")
        self.assertEqual(self._job()["status"], "succeeded")
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s", (self.submission_id,)),
            0,
        )

    def test_13_validation_pending(self) -> None:
        result = self._worker(self._extractor(status="low_confidence")).run_once()
        self.assertEqual(result["decision"], "pending")
        self.assertEqual(self._job()["status"], "succeeded")

    def test_14_validation_approval(self) -> None:
        result = self._worker().run_once()
        self.assertEqual(result["decision"], "approved")
        self.assertEqual(self._submission()["status"], "approved")

    def test_15_duplicate_processing_prevention(self) -> None:
        first = claim_job("owner-a", submission_ids=[self.submission_id], timeout_seconds=30)
        second = claim_job("owner-b", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(self._job()["locked_by"], "owner-a")

    def test_16_idempotent_repeated_execution(self) -> None:
        worker = self._worker()
        claimed = claim_job(worker.worker_id, submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed)
        first = process_claimed_job(claimed, worker.worker_id, extractor=self._extractor())
        self.assertEqual(first, "approved")
        runs = self._count(
            "SELECT COUNT(*) FROM extraction_runs WHERE submission_id = %s AND attempt = 1",
            (self.submission_id,),
        )
        checks = self._count(
            "SELECT COUNT(*) FROM validation_checks WHERE submission_id = %s AND attempt = 1",
            (self.submission_id,),
        )
        masters = self._count(
            "SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s",
            (self.submission_id,),
        )
        audits = self._count(
            "SELECT COUNT(*) FROM audit_events WHERE submission_id = %s AND event_type = 'decision_made'",
            (self.submission_id,),
        )
        second = process_claimed_job(claimed, worker.worker_id, extractor=self._extractor())
        self.assertEqual(second, "approved")
        self.assertEqual(
            self._count(
                "SELECT COUNT(*) FROM extraction_runs WHERE submission_id = %s AND attempt = 1",
                (self.submission_id,),
            ),
            runs,
        )
        self.assertEqual(
            self._count(
                "SELECT COUNT(*) FROM validation_checks WHERE submission_id = %s AND attempt = 1",
                (self.submission_id,),
            ),
            checks,
        )
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s", (self.submission_id,)),
            masters,
        )
        self.assertEqual(
            self._count(
                "SELECT COUNT(*) FROM audit_events WHERE submission_id = %s AND event_type = 'decision_made'",
                (self.submission_id,),
            ),
            audits,
        )
        self.assertEqual(self._submission()["decision"], "approved")

    def test_17_worker_shutdown_during_idle_polling(self) -> None:
        worker = Worker(
            worker_id=f"test-{uuid.uuid4().hex[:8]}",
            poll_seconds=0.05,
            submission_ids=[uuid.uuid4()],
            extractor=self._extractor(),
            timeout_seconds=30,
        )
        thread = threading.Thread(target=worker.run_forever)
        thread.start()
        time.sleep(0.2)
        worker.request_stop()
        thread.join(3)
        self.assertFalse(thread.is_alive())
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT state FROM worker_heartbeats WHERE worker_id = %s", (worker.worker_id,))
                row = cur.fetchone()
            conn.commit()
        self.assertIsNotNone(row)
        self.assertEqual(row["state"], "stopped")

    def test_18_worker_shutdown_during_processing(self) -> None:
        started = threading.Event()
        hold = threading.Event()
        worker = self._worker(self._extractor(hold=hold, started=started))
        thread = threading.Thread(target=worker.run_forever)
        thread.start()
        self.assertTrue(started.wait(5))
        worker.request_stop()
        hold.set()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        job = self._job()
        self.assertIn(job["status"], {"queued", "succeeded"})
        if job["status"] == "queued":
            self.assertIsNone(self._submission()["decision"])

    def test_19_already_decided_submission(self) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE submissions
                    SET status = 'pending', decision = 'pending', decision_source = 'engine',
                        processing_stage = 'completed', decided_at = now()
                    WHERE id = %s
                    """,
                    (self.submission_id,),
                )
            conn.commit()
        result = self._worker().run_once()
        self.assertEqual(result["outcome"], "succeeded")
        self.assertEqual(self._submission()["decision"], "pending")
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s", (self.submission_id,)),
            0,
        )
        self.assertEqual(
            self._count(
                "SELECT COUNT(*) FROM extraction_runs WHERE submission_id = %s",
                (self.submission_id,),
            ),
            0,
        )

    def test_20_missing_document_or_invalid_job(self) -> None:
        ids = _identity()
        _, _, submission_id, job_id = self._queued_packet(
            ids=ids,
            doc_types=("pan_card", "gst_certificate", "incorporation_certificate"),
        )
        worker = Worker(
            worker_id=f"test-{uuid.uuid4().hex[:8]}",
            submission_ids=[submission_id],
            extractor=self._extractor(),
            timeout_seconds=30,
        )
        result = worker.run_once()
        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(self._job(job_id)["status"], "failed")
        self.assertEqual(self._submission(submission_id)["status"], "failed")
        self.assertIsNone(self._submission(submission_id)["decision"])

    def test_worker_health_endpoint_and_demo_submission_untouched(self) -> None:
        write_heartbeat("phase7-health", "idle")
        client = TestClient(create_app())
        response = client.get("/api/health/worker")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn(body["status"], {"ok", "stale", "absent", "stopped"})
        self.assertIn("jobs", body)
        self.assertNotIn("postgresql://", response.text)
        demo = self._submission(DEMO_SUBMISSION_ID)
        self.assertEqual(demo["status"], "queued")
        self.assertIsNone(demo["decision"])
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pan FROM vendor_master WHERE pan = %s", (APEX_PAN,))
                self.assertIsNotNone(cur.fetchone())
            conn.commit()

    def test_reprocess_failed_submission_creates_new_attempt(self) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE processing_jobs SET status = 'failed', stage = 'completed' WHERE id = %s",
                    (self.job_id,),
                )
                cur.execute(
                    "UPDATE submissions SET status = 'failed', processing_stage = 'completed' WHERE id = %s",
                    (self.submission_id,),
                )
            conn.commit()
        admin_id = uuid.uuid4()
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role)
                    VALUES (%s, %s, %s, 'admin')
                    """,
                    (admin_id, f"phase7.admin.{admin_id.hex}@test.local", hash_password("Phase7Admin#2026")),
                )
            conn.commit()
        payload = reprocess_submission(self.submission_id, admin_id)
        self.assertEqual(payload["attempt"], 2)
        self.assertEqual(self._submission()["status"], "queued")
        self.assertEqual(self._submission()["current_attempt"], 2)
        again = reprocess_submission(self.submission_id, admin_id)
        self.assertTrue(again["idempotent"])

    def test_stale_worker_cannot_write_after_reclaim(self) -> None:
        claimed_a = claim_job("fence-worker-a", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed_a)
        documents = self._documents()
        extracted = [(document, _result(document["doc_type"], self.ids)) for document in documents]
        self._expire_lease()
        recovered = recover_stale_jobs(timeout_seconds=2, submission_ids=[self.submission_id])
        self.assertGreaterEqual(recovered, 1)
        claimed_b = claim_job("fence-worker-b", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed_b)
        self.assertEqual(self._job()["locked_by"], "fence-worker-b")
        submission = self._submission()
        document, result = extracted[0]
        with self.assertRaises(LostOwnershipError):
            persist_owned_extraction(
                job=claimed_a,
                worker_id="fence-worker-a",
                submission=submission,
                document=document,
                result=result,
            )
        with self.assertRaises(LostOwnershipError):
            persist_owned_ocr_audit(
                job=claimed_a,
                worker_id="fence-worker-a",
                submission=submission,
                document_id=document["id"],
                doc_type=document["doc_type"],
                status=result.status,
            )
        with self.assertRaises(LostOwnershipError):
            persist_validation(
                self.submission_id,
                1,
                job_id=claimed_a["id"],
                worker_id="fence-worker-a",
            )
        with self.assertRaises(LostOwnershipError):
            complete_job(claimed_a["id"], "fence-worker-a")
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM extraction_runs WHERE submission_id = %s", (self.submission_id,)),
            0,
        )
        self.assertEqual(
            self._count(
                """
                SELECT COUNT(*) FROM extraction_pages p
                JOIN extraction_runs r ON r.id = p.extraction_run_id
                WHERE r.submission_id = %s
                """,
                (self.submission_id,),
            ),
            0,
        )
        self.assertEqual(
            self._count(
                """
                SELECT COUNT(*) FROM extraction_fields f
                JOIN extraction_runs r ON r.id = f.extraction_run_id
                WHERE r.submission_id = %s
                """,
                (self.submission_id,),
            ),
            0,
        )
        self.assertEqual(
            self._count(
                "SELECT COUNT(*) FROM audit_events WHERE submission_id = %s AND event_type = 'ocr_completed'",
                (self.submission_id,),
            ),
            0,
        )
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM validation_checks WHERE submission_id = %s", (self.submission_id,)),
            0,
        )
        self.assertIsNone(self._submission()["decision"])
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s", (self.submission_id,)),
            0,
        )
        self.assertEqual(
            self._count(
                "SELECT COUNT(*) FROM audit_events WHERE submission_id = %s AND event_type = 'decision_made'",
                (self.submission_id,),
            ),
            0,
        )
        self.assertEqual(self._job()["status"], "running")
        self.assertEqual(self._job()["locked_by"], "fence-worker-b")
        decision = process_claimed_job(claimed_b, "fence-worker-b", extractor=self._extractor())
        self.assertEqual(decision, "approved")
        complete_job(claimed_b["id"], "fence-worker-b")
        self.assertEqual(self._job()["status"], "succeeded")
        self.assertEqual(self._submission()["decision"], "approved")
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM vendor_master WHERE source_submission_id = %s", (self.submission_id,)),
            1,
        )

    def test_expired_lease_blocks_writes_before_reclaim(self) -> None:
        claimed = claim_job("fence-expired", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed)
        document = self._documents()[0]
        result = _result(document["doc_type"], self.ids)
        self._expire_lease()
        submission = self._submission()
        with self.assertRaises(LostOwnershipError):
            persist_owned_extraction(
                job=claimed,
                worker_id="fence-expired",
                submission=submission,
                document=document,
                result=result,
            )
        with self.assertRaises(LostOwnershipError):
            persist_validation(
                self.submission_id,
                1,
                job_id=claimed["id"],
                worker_id="fence-expired",
            )
        with self.assertRaises(LostOwnershipError):
            complete_job(claimed["id"], "fence-expired")
        job = self._job()
        self.assertEqual(job["status"], "running")
        self.assertEqual(job["locked_by"], "fence-expired")
        self.assertIsNone(self._submission()["decision"])
        self.assertEqual(
            self._count("SELECT COUNT(*) FROM extraction_runs WHERE submission_id = %s", (self.submission_id,)),
            0,
        )

    def test_stale_worker_does_not_requeue_or_increment_attempts(self) -> None:
        claimed = claim_job("fence-retry", submission_ids=[self.submission_id], timeout_seconds=30)
        self.assertIsNotNone(claimed)
        before = self._job()
        self._expire_lease()
        outcome = retry_or_fail_job(claimed, "fence-retry", "Temporary processing failure.", retryable=True)
        self.assertEqual(outcome, "lost")
        after = self._job()
        self.assertEqual(after["status"], "running")
        self.assertEqual(after["locked_by"], "fence-retry")
        self.assertEqual(after["attempts"], before["attempts"])
        self.assertIsNone(self._submission()["decision"])

    def test_migration_runner_recognises_applied_016(self) -> None:
        import importlib.util

        runner_path = (
            Path(__file__).resolve().parents[2]
            / "phases"
            / "Phase_01_Database_and_Data_Architecture"
            / "apply_migrations.py"
        )
        spec = importlib.util.spec_from_file_location("apply_migrations", runner_path)
        runner = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(runner)
        names = [path.name for path in runner.migration_files()]
        self.assertEqual(names[0], "001_extensions.sql")
        self.assertIn("016_worker_heartbeats.sql", names)
        status = runner.migration_status(os.environ["DATABASE_URL"])
        self.assertIn("016_worker_heartbeats.sql", status["applied"])
        self.assertEqual(status["pending"], [])
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('public.worker_heartbeats')")
                self.assertEqual(cur.fetchone()[0], "worker_heartbeats")
            conn.commit()


if __name__ == "__main__":
    unittest.main()
