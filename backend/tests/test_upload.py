"""Phase 4 upload and storage tests. Uses isolated DB rows and in-memory storage."""

from __future__ import annotations

import io
import json
import os
import secrets
import sys
import unittest
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from PIL import Image
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

if len(os.environ.get("JWT_SECRET", "").strip()) < 32:
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

from app.config import get_settings  # noqa: E402
from app.db import get_connection  # noqa: E402
from app.main import create_app  # noqa: E402
from app.rate_limit import limiter  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.storage import MemoryStorage, set_storage_override  # noqa: E402

TEST_PASSWORD = "Phase4Test#2026"
FORM = {
    "legal_name": "Phase Four Testing Private Limited",
    "cin": "U25190MH2018PTC654321",
    "pan": "AABCT1234C",
    "gstin": "27AABCT1234C1Z5",
    "registered_address": "12 Test Street, Mumbai",
    "contact_name": "Test Contact",
    "email": "phase4.contact@test.local",
    "phone": "9876543210",
    "account_holder_name": "Phase Four Testing Private Limited",
    "account_number": "123456789012",
    "ifsc": "HDFC0001234",
}


def _pdf_bytes() -> bytes:
    return b"""%PDF-1.1
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj
trailer << /Root 1 0 R >>
%%EOF
"""


def _image_bytes(fmt: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color=(20, 80, 140)).save(buffer, format=fmt)
    return buffer.getvalue()


def _files(
    pan: tuple[str, bytes, str] | None = None,
    gst: tuple[str, bytes, str] | None = None,
    cin: tuple[str, bytes, str] | None = None,
    bank: tuple[str, bytes, str] | None = None,
) -> dict[str, tuple[str, bytes, str]]:
    return {
        "pan_card": pan or ("pan.pdf", _pdf_bytes(), "application/pdf"),
        "gst_certificate": gst or ("gst.jpg", _image_bytes("JPEG"), "image/jpeg"),
        "incorporation_certificate": cin or ("cin.png", _image_bytes("PNG"), "image/png"),
        "bank_proof": bank or ("bank.pdf", _pdf_bytes(), "application/pdf"),
    }


class UploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for Phase 4 tests")
        cls.storage = MemoryStorage()
        cls.user_ids: list[uuid.UUID] = []

    @classmethod
    def tearDownClass(cls) -> None:
        set_storage_override(None)
        if cls.user_ids:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM idempotency_keys WHERE user_id = ANY(%s)",
                        (cls.user_ids,),
                    )
                conn.commit()

    def _create_vendor_user(self, prefix: str) -> tuple[uuid.UUID, str]:
        vendor_id = uuid.uuid4()
        user_id = uuid.uuid4()
        email = f"phase4.{prefix}.{user_id.hex}@test.local"
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO vendors (id) VALUES (%s)", (vendor_id,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    """,
                    (user_id, email, hash_password(TEST_PASSWORD), vendor_id),
                )
            conn.commit()
        self.user_ids.append(user_id)
        return vendor_id, email

    def _create_admin_user(self) -> str:
        user_id = uuid.uuid4()
        email = f"phase4.admin.{user_id.hex}@test.local"
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'admin', NULL)
                    """,
                    (user_id, email, hash_password(TEST_PASSWORD)),
                )
            conn.commit()
        self.user_ids.append(user_id)
        return email

    def setUp(self) -> None:
        get_settings.cache_clear()
        limiter.reset()
        self.storage = self.__class__.storage
        self.storage.fail_on_path_contains = None
        set_storage_override(self.storage)
        self.client = TestClient(create_app())
        self.vendor_a_id, self.vendor_a_email = self._create_vendor_user("a")
        self.vendor_b_id, self.vendor_b_email = self._create_vendor_user("b")
        self.admin_email = self._create_admin_user()

    def tearDown(self) -> None:
        set_storage_override(None)

    def _login(self, email: str) -> str:
        response = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": TEST_PASSWORD},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["access_token"]

    def _auth(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())}

    def _submit(self, token: str, files: dict | None = None, form: dict | None = None, key: str | None = None):
        headers = {"Authorization": f"Bearer {token}"}
        if key is not None:
            headers["Idempotency-Key"] = key
        else:
            headers["Idempotency-Key"] = str(uuid.uuid4())
        payload_files = files or _files()
        return self.client.post(
            "/api/vendor/submissions",
            headers=headers,
            data=form or FORM,
            files=payload_files,
        )

    def test_successful_upload_for_each_document_type(self) -> None:
        token = self._login(self.vendor_a_email)
        response = self._submit(token)
        self.assertEqual(response.status_code, 202, response.text)
        body = response.json()
        self.assertEqual(body["status"], "queued")
        stored = [key for key in self.storage.objects if key.startswith(f"{self.vendor_a_id}/")]
        self.assertEqual(len(stored), 4)
        self.assertTrue(all(key.startswith(f"{self.vendor_a_id}/{body['submission_id']}/") for key in stored))
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(current.status_code, 200, current.text)
        docs = {item["doc_type"]: item for item in current.json()["documents"]}
        self.assertEqual(set(docs), {"pan_card", "gst_certificate", "incorporation_certificate", "bank_proof"})
        self.assertEqual(docs["pan_card"]["detected_signature"], "pdf")
        self.assertEqual(docs["gst_certificate"]["detected_signature"], "jpeg")
        self.assertEqual(docs["incorporation_certificate"]["detected_signature"], "png")
        self.assertNotIn("storage_path", current.text)
        self.assertNotIn("123456789012", current.text)
        self.assertNotIn("raw_text", current.text)
        self.assertNotIn("groq_response", current.text)
        self.assertNotIn("evidence_snippet", current.text)
        for item in current.json()["documents"]:
            self.assertEqual(item["extraction_status"], "unavailable")
            self.assertEqual(item["extracted_fields"], [])
            self.assertIsNone(item["detected_doc_type"])

    def test_document_metadata_is_persisted(self) -> None:
        token = self._login(self.vendor_b_email)
        response = self._submit(token)
        self.assertEqual(response.status_code, 202, response.text)
        submission_id = response.json()["submission_id"]
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT doc_type, mime_type, sha256, file_size_bytes FROM documents WHERE submission_id = %s",
                    (submission_id,),
                )
                rows = cur.fetchall()
                cur.execute("SELECT status FROM processing_jobs WHERE submission_id = %s", (submission_id,))
                job = cur.fetchone()
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(len(row["sha256"]) == 64 for row in rows))
        self.assertEqual(job["status"], "queued")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT storage_path FROM documents WHERE submission_id = %s ORDER BY doc_type",
                    (submission_id,),
                )
                paths = [row["storage_path"] for row in cur.fetchall()]
        self.assertTrue(all(path.startswith(f"vendor-docs/{self.vendor_b_id}/{submission_id}/") for path in paths))
        self.assertTrue(all(".." not in path for path in paths))

    def test_unsupported_and_malformed_files_are_rejected(self) -> None:
        token = self._login(self.vendor_a_email)
        unsupported = self._submit(
            token,
            files=_files(pan=("pan.txt", b"not-a-document", "text/plain")),
        )
        self.assertEqual(unsupported.status_code, 400)
        self.assertEqual(unsupported.json()["error"]["code"], "UNSUPPORTED_FILE")

        malformed = self._submit(
            token,
            files=_files(pan=("pan.pdf", b"%PDF-1.1\ntruncated", "application/pdf")),
        )
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(malformed.json()["error"]["code"], "MALFORMED_FILE")

        mime = self._submit(
            token,
            files=_files(pan=("pan.pdf", _pdf_bytes(), "image/png")),
        )
        self.assertEqual(mime.status_code, 400)
        self.assertEqual(mime.json()["error"]["code"], "INVALID_MIME")

    def test_oversize_file_is_rejected(self) -> None:
        token = self._login(self.vendor_a_email)
        huge = b"%PDF" + (b"a" * (5 * 1024 * 1024))
        response = self._submit(token, files=_files(pan=("pan.pdf", huge, "application/pdf")))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "FILE_TOO_LARGE")

    def test_missing_authentication_is_rejected(self) -> None:
        response = self.client.post("/api/vendor/submissions", data=FORM, files=_files())
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "UNAUTHORIZED")

    def test_admin_cannot_submit_and_vendor_cannot_use_admin_url(self) -> None:
        vendor_token = self._login(self.vendor_a_email)
        admin_token = self._login(self.admin_email)
        admin_submit = self._submit(admin_token)
        self.assertEqual(admin_submit.status_code, 403)

        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {vendor_token}"},
        )
        if current.status_code == 404:
            created = self._submit(vendor_token)
            self.assertEqual(created.status_code, 202, created.text)
            current = self.client.get(
                "/api/vendor/submissions/current",
                headers={"Authorization": f"Bearer {vendor_token}"},
            )
        document_id = current.json()["documents"][0]["id"]
        vendor_admin_url = self.client.get(
            f"/api/admin/documents/{document_id}/url",
            headers={"Authorization": f"Bearer {vendor_token}"},
        )
        admin_url = self.client.get(
            f"/api/admin/documents/{document_id}/url",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(vendor_admin_url.status_code, 403)
        self.assertEqual(admin_url.status_code, 200)
        self.assertIn("expires_in", admin_url.json())
        self.assertNotIn("vendor-docs/", admin_url.json()["url"].split("?")[0][-12:])

    def test_vendor_cannot_access_another_vendors_document(self) -> None:
        token_a = self._login(self.vendor_a_email)
        token_b = self._login(self.vendor_b_email)
        self.assertEqual(self._submit(token_a).status_code, 202)
        self.assertEqual(self._submit(token_b).status_code, 202)
        current_a = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        current_b = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        self.assertEqual(current_a.status_code, 200, current_a.text)
        self.assertEqual(current_b.status_code, 200, current_b.text)
        document_b = current_b.json()["documents"][0]["id"]
        stolen = self.client.get(
            f"/api/vendor/documents/{document_b}/url",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        own = self.client.get(
            f"/api/vendor/documents/{current_a.json()['documents'][0]['id']}/url",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        self.assertEqual(stolen.status_code, 403)
        self.assertEqual(own.status_code, 200)
        self.assertTrue(own.json()["url"].startswith("https://storage.test.local/signed/"))

    def test_duplicate_submit_while_queued_is_rejected(self) -> None:
        token = self._login(self.vendor_a_email)
        first = self._submit(token)
        self.assertEqual(first.status_code, 202, first.text)
        duplicate = self._submit(token)
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["error"]["code"], "CONFLICT")

    def test_vendor_cannot_resubmit_another_vendors_submission(self) -> None:
        token_a = self._login(self.vendor_a_email)
        token_b = self._login(self.vendor_b_email)
        created_b = self._submit(token_b)
        self.assertEqual(created_b.status_code, 202, created_b.text)
        stolen = self.client.post(
            f"/api/vendor/submissions/{created_b.json()['submission_id']}/resubmit",
            headers={"Authorization": f"Bearer {token_a}", "Idempotency-Key": str(uuid.uuid4())},
            data=FORM,
            files=_files(),
        )
        self.assertEqual(stolen.status_code, 403)
        self.assertEqual(stolen.json()["error"]["code"], "FORBIDDEN")

    def test_path_traversal_filename_is_sanitized(self) -> None:
        token = self._login(self.vendor_a_email)
        response = self._submit(
            token,
            files=_files(pan=("../../etc/passwd.pdf", _pdf_bytes(), "application/pdf")),
        )
        self.assertEqual(response.status_code, 202, response.text)
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        pan = next(item for item in current.json()["documents"] if item["doc_type"] == "pan_card")
        self.assertEqual(pan["original_filename"], "passwd.pdf")
        stored = [key for key in self.storage.objects if key.startswith(f"{self.vendor_a_id}/")]
        self.assertTrue(all(".." not in key and "etc" not in key for key in stored))

    def test_idempotent_replay_and_conflict(self) -> None:
        token = self._login(self.vendor_a_email)
        key = str(uuid.uuid4())
        # Vendor A may already have a queued submission from earlier tests.
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE submissions SET status = 'pending' WHERE vendor_id = %s AND status = 'queued'",
                    (self.vendor_a_id,),
                )
            conn.commit()
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        if current.status_code == 200 and current.json()["status"] in {"pending", "upload_failed"}:
            path = f"/api/vendor/submissions/{current.json()['id']}/resubmit"
        else:
            path = "/api/vendor/submissions"
        first = self.client.post(path, headers={"Authorization": f"Bearer {token}", "Idempotency-Key": key}, data=FORM, files=_files())
        self.assertEqual(first.status_code, 202, first.text)
        replay = self.client.post(path, headers={"Authorization": f"Bearer {token}", "Idempotency-Key": key}, data=FORM, files=_files())
        self.assertEqual(replay.status_code, 202)
        self.assertEqual(replay.json()["submission_id"], first.json()["submission_id"])
        changed = dict(FORM)
        changed["legal_name"] = "Different Legal Name Private Limited"
        conflict = self.client.post(
            path,
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": key},
            data=changed,
            files=_files(),
        )
        self.assertEqual(conflict.status_code, 409)

    def test_failed_upload_retry_creates_new_version_without_duplicate_jobs(self) -> None:
        token = self._login(self.vendor_b_email)
        self.storage.fail_on_path_contains = "gst_certificate"
        failed = self._submit(token)
        self.assertEqual(failed.status_code, 500, failed.text)
        self.assertEqual(failed.json()["error"]["code"], "UPLOAD_INCOMPLETE")
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(current.json()["status"], "upload_failed")
        failed_id = current.json()["id"]
        failed_version = current.json()["version"]
        self.storage.fail_on_path_contains = None
        retry = self.client.post(
            f"/api/vendor/submissions/{failed_id}/resubmit",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())},
            data=FORM,
            files=_files(),
        )
        self.assertEqual(retry.status_code, 202, retry.text)
        self.assertEqual(retry.json()["version"], failed_version + 1)
        latest = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(latest.json()["status"], "queued")
        self.assertEqual(len(latest.json()["documents"]), 4)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT status, version FROM submissions WHERE id = %s",
                    (failed_id,),
                )
                failed_row = cur.fetchone()
                cur.execute(
                    "SELECT COUNT(*) AS n FROM documents WHERE submission_id = %s",
                    (failed_id,),
                )
                failed_docs = cur.fetchone()["n"]
                cur.execute(
                    "SELECT COUNT(*) AS n FROM processing_jobs WHERE submission_id = %s",
                    (failed_id,),
                )
                failed_jobs = cur.fetchone()["n"]
                cur.execute(
                    "SELECT COUNT(*) AS n FROM documents WHERE submission_id = %s",
                    (latest.json()["id"],),
                )
                retry_docs = cur.fetchone()["n"]
                cur.execute(
                    "SELECT COUNT(*) AS n FROM processing_jobs WHERE submission_id = %s",
                    (latest.json()["id"],),
                )
                retry_jobs = cur.fetchone()["n"]
        self.assertEqual(failed_row["status"], "upload_failed")
        self.assertEqual(failed_docs, 0)
        self.assertEqual(failed_jobs, 0)
        self.assertEqual(retry_docs, 4)
        self.assertEqual(retry_jobs, 1)
        stored = [key for key in self.storage.objects if key.startswith(f"{self.vendor_b_id}/{latest.json()['id']}/")]
        self.assertEqual(len(stored), 4)

    def test_storage_failure_marks_upload_failed_and_cleans_prefix(self) -> None:
        token = self._login(self.vendor_b_email)
        created = self._submit(token)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(current.status_code, 200, current.text)
        previous_keys = set(self.storage.objects)
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE submissions SET status = 'pending' WHERE id = %s",
                    (current.json()["id"],),
                )
            conn.commit()
        self.storage.fail_on_path_contains = "gst_certificate"
        failed = self.client.post(
            f"/api/vendor/submissions/{current.json()['id']}/resubmit",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())},
            data=FORM,
            files=_files(),
        )
        self.assertEqual(failed.status_code, 500)
        self.assertEqual(failed.json()["error"]["code"], "UPLOAD_INCOMPLETE")
        self.assertEqual(set(self.storage.objects), previous_keys)
        latest = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(latest.json()["status"], "upload_failed")
        self.assertEqual(latest.json()["documents"], [])

    def test_vendor_extraction_read_masks_fields_and_hides_internal_payloads(self) -> None:
        token = self._login(self.vendor_a_email)
        created = self._submit(token)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(current.status_code, 200, current.text)
        pan_doc = next(item for item in current.json()["documents"] if item["doc_type"] == "pan_card")
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO extraction_runs (
                        submission_id, document_id, attempt, extraction_method, text_char_count,
                        pages_processed, detected_doc_type, overall_confidence, raw_text,
                        groq_response, status
                    )
                    VALUES (%s, %s, 1, 'native_pdf', 40, 1, 'pan_card', 0.91, %s, %s, 'success')
                    RETURNING id
                    """,
                    (
                        current.json()["id"],
                        pan_doc["id"],
                        "RAW TEXT SHOULD NOT LEAK AABCT1234C",
                        Jsonb({"prompt": "secret"}),
                    ),
                )
                run_id = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO extraction_fields (
                        extraction_run_id, field_name, raw_value, normalized_value,
                        evidence_snippet, ocr_supported, format_valid, combined_confidence, source
                    )
                    VALUES
                        (%s, 'legal_name', %s, %s, 'snippet legal', true, true, 0.93, 'native_text'),
                        (%s, 'pan', %s, %s, 'snippet pan', true, true, 0.95, 'native_text')
                    """,
                    (
                        run_id,
                        FORM["legal_name"],
                        FORM["legal_name"],
                        run_id,
                        FORM["pan"],
                        FORM["pan"],
                    ),
                )
            conn.commit()
        detail = self.client.get(
            f"/api/vendor/submissions/{current.json()['id']}",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertNotIn("raw_text", detail.text)
        self.assertNotIn("groq_response", detail.text)
        self.assertNotIn("evidence_snippet", detail.text)
        self.assertNotIn("RAW TEXT SHOULD NOT LEAK", detail.text)
        pan_result = next(item for item in detail.json()["documents"] if item["doc_type"] == "pan_card")
        self.assertEqual(pan_result["extraction_status"], "success")
        self.assertEqual(pan_result["detected_doc_type"], "pan_card")
        self.assertEqual(pan_result["extraction_method"], "native_pdf")
        self.assertEqual(pan_result["overall_confidence"], 0.91)
        fields = {item["field_name"]: item for item in pan_result["extracted_fields"]}
        self.assertEqual(fields["legal_name"]["value"], FORM["legal_name"])
        self.assertEqual(fields["pan"]["value"], "AABC*****C")
        self.assertNotEqual(fields["pan"]["value"], FORM["pan"])
        self.assertEqual(fields["pan"]["confidence"], 0.95)
        self.assertTrue(fields["pan"]["format_valid"])
        self.assertEqual(detail.json()["submitted_pan"], "AABC*****C")
        gst_result = next(item for item in detail.json()["documents"] if item["doc_type"] == "gst_certificate")
        self.assertEqual(gst_result["extraction_status"], "unavailable")

        other = self._login(self.vendor_b_email)
        stolen = self.client.get(
            f"/api/vendor/submissions/{current.json()['id']}",
            headers={"Authorization": f"Bearer {other}"},
        )
        self.assertEqual(stolen.status_code, 403)

    def test_owner_prefill_is_omitted_from_history_and_keeps_account_masked(self) -> None:
        token = self._login(self.vendor_a_email)
        created = self._submit(token)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(current.status_code, 200, current.text)
        prefill = current.json()["form_prefill"]
        self.assertEqual(prefill["legal_name"], FORM["legal_name"])
        self.assertEqual(prefill["pan"], FORM["pan"])
        self.assertEqual(prefill["gstin"], FORM["gstin"])
        self.assertEqual(prefill["cin"], FORM["cin"])
        self.assertEqual(prefill["registered_address"], FORM["registered_address"])
        self.assertEqual(prefill["contact_name"], FORM["contact_name"])
        self.assertEqual(prefill["email"], FORM["email"])
        self.assertEqual(prefill["phone"], FORM["phone"])
        self.assertEqual(prefill["account_holder_name"], FORM["account_holder_name"])
        self.assertEqual(prefill["ifsc"], FORM["ifsc"])
        self.assertEqual(prefill["account_number"], "")
        self.assertNotEqual(current.json()["submitted_account_number"], FORM["account_number"])
        self.assertNotIn(FORM["account_number"], current.text)

        detail = self.client.get(
            f"/api/vendor/submissions/{current.json()['id']}",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(detail.json()["form_prefill"]["pan"], FORM["pan"])
        self.assertEqual(detail.json()["form_prefill"]["account_number"], "")

        history = self.client.get(
            "/api/vendor/submissions",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(history.status_code, 200, history.text)
        self.assertNotIn("form_prefill", history.text)
        self.assertNotIn("form_payload", history.text)
        self.assertNotIn(FORM["pan"], history.text)
        self.assertNotIn(FORM["account_number"], history.text)
        self.assertEqual(history.json()["items"][0]["submitted_pan"], current.json()["submitted_pan"])
        self.assertEqual(
            history.json()["items"][0]["submitted_account_number"],
            current.json()["submitted_account_number"],
        )

        other = self._login(self.vendor_b_email)
        stolen = self.client.get(
            f"/api/vendor/submissions/{current.json()['id']}",
            headers={"Authorization": f"Bearer {other}"},
        )
        self.assertEqual(stolen.status_code, 403)
        self.assertNotIn("form_prefill", stolen.text)

    def test_approved_vendor_cannot_submit_or_resubmit(self) -> None:
        token = self._login(self.vendor_a_email)
        created = self._submit(token)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        seed = uuid.uuid4()
        pan = f"AABCU{seed.int % 10000:04d}C"
        gstin = f"27{pan}1Z5"
        cin = f"U25190MH2018PTC{seed.int % 1000000:06d}"
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE submissions SET status = 'approved', decision = 'approved' WHERE id = %s",
                    (current.json()["id"],),
                )
                cur.execute(
                    """
                    INSERT INTO vendor_master (
                        vendor_id, legal_name, pan, gstin, cin, bank_account_number,
                        ifsc, registered_address, source_submission_id, approved_by
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'engine')
                    """,
                    (
                        self.vendor_a_id,
                        FORM["legal_name"],
                        pan,
                        gstin,
                        cin,
                        FORM["account_number"],
                        FORM["ifsc"],
                        FORM["registered_address"],
                        current.json()["id"],
                    ),
                )
            conn.commit()
        blocked = self._submit(token)
        self.assertEqual(blocked.status_code, 409, blocked.text)
        self.assertEqual(blocked.json()["error"]["code"], "VENDOR_ALREADY_APPROVED")
        self.assertIn("already approved", blocked.json()["error"]["message"].lower())
        resubmit = self.client.post(
            f"/api/vendor/submissions/{current.json()['id']}/resubmit",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())},
            data=FORM,
            files=_files(),
        )
        self.assertEqual(resubmit.status_code, 409, resubmit.text)
        self.assertEqual(resubmit.json()["error"]["code"], "VENDOR_ALREADY_APPROVED")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT COUNT(*) AS n FROM submissions WHERE vendor_id = %s", (self.vendor_a_id,))
                self.assertEqual(cur.fetchone()["n"], 1)
                cur.execute(
                    "SELECT pan, source_submission_id FROM vendor_master WHERE vendor_id = %s",
                    (self.vendor_a_id,),
                )
                master = cur.fetchone()
        self.assertEqual(master["pan"], pan)
        self.assertEqual(str(master["source_submission_id"]), current.json()["id"])

    def test_private_storage_signed_url_is_not_a_public_bucket_url(self) -> None:
        token = self._login(self.vendor_a_email)
        created = self._submit(token)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get(
            "/api/vendor/submissions/current",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(current.status_code, 200)
        document_id = current.json()["documents"][0]["id"]
        response = self.client.get(
            f"/api/vendor/documents/{document_id}/url",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)
        url = response.json()["url"]
        self.assertIn("/signed/", url)
        self.assertNotIn("/object/public/", url)
        self.assertFalse(self.storage.public)


if __name__ == "__main__":
    unittest.main()
