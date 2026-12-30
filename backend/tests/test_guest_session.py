"""Public reviewer demo guest-session tests."""

from __future__ import annotations

import io
import os
import secrets
import sys
import unittest
import uuid
from pathlib import Path

import jwt
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from PIL import Image
from psycopg.rows import dict_row

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

if len(os.environ.get("JWT_SECRET", "").strip()) < 32:
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

from app.config import get_settings  # noqa: E402
from app.db import get_connection  # noqa: E402
from app.guest import SEEDED_VENDOR_IDS, is_guest_email  # noqa: E402
from app.main import create_app  # noqa: E402
from app.rate_limit import limiter  # noqa: E402
from app.security import JWT_ALGORITHM  # noqa: E402
from app.services.storage import MemoryStorage, set_storage_override  # noqa: E402

SEEDED_EMAILS = {"vendor@demo.local", "vendor2@demo.local", "admin@demo.local"}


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


def _files() -> dict[str, tuple[str, bytes, str]]:
    return {
        "pan_card": ("pan.pdf", _pdf_bytes(), "application/pdf"),
        "gst_certificate": ("gst.jpg", _image_bytes("JPEG"), "image/jpeg"),
        "incorporation_certificate": ("cin.png", _image_bytes("PNG"), "image/png"),
        "bank_proof": ("bank.pdf", _pdf_bytes(), "application/pdf"),
    }


def _unique_form() -> dict[str, str]:
    letters = "".join(chr(65 + (int(char, 16) % 26)) for char in uuid.uuid4().hex[:4])
    digits = f"{int(uuid.uuid4().hex[:4], 16) % 10000:04d}"
    pan = f"G{letters}{digits}C"
    token = letters
    gstin = f"27{pan}1Z5"
    cin = f"U25190MH2018PTC{digits}{int(uuid.uuid4().hex[:2], 16) % 100:02d}"
    return {
        "legal_name": f"Guest Demo {token} Private Limited",
        "cin": cin,
        "pan": pan,
        "gstin": gstin,
        "registered_address": "12 Sample Street, Mumbai",
        "contact_name": "Demo Reviewer",
        "email": f"guest.contact.{uuid.uuid4().hex[:8]}@test.local",
        "phone": "9876543210",
        "account_holder_name": f"Guest Demo {token} Private Limited",
        "account_number": f"12345678{digits}",
        "ifsc": "HDFC0001234",
    }


def _assert_no_secrets(test: unittest.TestCase, response_text: str) -> None:
    lowered = response_text.lower()
    test.assertNotIn("password_hash", lowered)
    test.assertNotIn("$2a$", response_text)
    test.assertNotIn("$2b$", response_text)
    test.assertNotIn("$2y$", response_text)
    test.assertNotIn("jwt_secret", lowered)
    test.assertNotIn("database_url", lowered)


class GuestSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for guest session tests")
        cls.storage = MemoryStorage()
        cls.guest_user_ids: list[uuid.UUID] = []
        cls.guest_vendor_ids: list[uuid.UUID] = []

    @classmethod
    def tearDownClass(cls) -> None:
        set_storage_override(None)
        if not cls.guest_user_ids:
            return
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM idempotency_keys WHERE user_id = ANY(%s)",
                    (cls.guest_user_ids,),
                )
                cur.execute(
                    """
                    SELECT u.id
                    FROM users u
                    WHERE u.id = ANY(%s)
                      AND NOT EXISTS (
                          SELECT 1 FROM submissions s WHERE s.submitted_by = u.id
                      )
                      AND NOT EXISTS (
                          SELECT 1 FROM audit_events a WHERE a.vendor_id = u.vendor_id
                      )
                    """,
                    (cls.guest_user_ids,),
                )
                unused_ids = [row[0] for row in cur.fetchall()]
                if unused_ids:
                    cur.execute(
                        "SELECT vendor_id FROM users WHERE id = ANY(%s)",
                        (unused_ids,),
                    )
                    unused_vendors = [row[0] for row in cur.fetchall() if row[0] is not None]
                    cur.execute("DELETE FROM users WHERE id = ANY(%s)", (unused_ids,))
                    if unused_vendors:
                        cur.execute("DELETE FROM vendors WHERE id = ANY(%s)", (unused_vendors,))
            conn.commit()

    def setUp(self) -> None:
        get_settings.cache_clear()
        limiter.reset()
        self.storage = self.__class__.storage
        set_storage_override(self.storage)
        self.client = TestClient(create_app())

    def tearDown(self) -> None:
        set_storage_override(None)

    def _auth(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _create_guest(self) -> dict:
        response = self.client.post("/api/auth/demo-session")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.guest_user_ids.append(uuid.UUID(body["user"]["id"]))
        self.guest_vendor_ids.append(uuid.UUID(body["user"]["vendor_id"]))
        return body

    def _submit(self, token: str, form: dict[str, str] | None = None):
        return self.client.post(
            "/api/vendor/submissions",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())},
            data=form or _unique_form(),
            files=_files(),
        )

    def test_demo_session_creates_unique_guest_vendor_jwt(self) -> None:
        first = self._create_guest()
        second = self._create_guest()
        for body in (first, second):
            self.assertEqual(body["token_type"], "bearer")
            self.assertEqual(body["user"]["role"], "vendor")
            self.assertTrue(is_guest_email(body["user"]["email"]))
            self.assertNotIn(body["user"]["email"], SEEDED_EMAILS)
            self.assertNotIn(uuid.UUID(body["user"]["vendor_id"]), SEEDED_VENDOR_IDS)
            self.assertTrue(body["access_token"])
            claims = jwt.decode(
                body["access_token"],
                get_settings().jwt_secret,
                algorithms=[JWT_ALGORITHM],
            )
            self.assertEqual(claims["role"], "vendor")
            self.assertEqual(claims["sub"], body["user"]["id"])
            self.assertEqual(claims["vendor_id"], body["user"]["vendor_id"])
            _assert_no_secrets(self, str(body))
        self.assertNotEqual(first["user"]["id"], second["user"]["id"])
        self.assertNotEqual(first["user"]["vendor_id"], second["user"]["vendor_id"])
        self.assertNotEqual(first["user"]["email"], second["user"]["email"])

        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT email, role, vendor_id FROM users WHERE id = %s",
                    (first["user"]["id"],),
                )
                row = cur.fetchone()
        self.assertEqual(row["role"], "vendor")
        self.assertTrue(is_guest_email(row["email"]))
        self.assertEqual(str(row["vendor_id"]), first["user"]["vendor_id"])

    def test_demo_session_token_restores_current_guest(self) -> None:
        created = self._create_guest()
        me = self.client.get("/api/auth/me", headers=self._auth(created["access_token"]))
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["id"], created["user"]["id"])
        self.assertEqual(me.json()["role"], "vendor")
        self.assertEqual(me.json()["vendor_id"], created["user"]["vendor_id"])
        _assert_no_secrets(self, me.text)

    def test_guest_cannot_log_in_with_a_password(self) -> None:
        created = self._create_guest()
        response = self.client.post(
            "/api/auth/login",
            json={"email": created["user"]["email"], "password": "not-the-guest-password"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "INVALID_CREDENTIALS")

    def test_guest_sessions_cannot_access_each_others_submissions_or_documents(self) -> None:
        guest_a = self._create_guest()
        guest_b = self._create_guest()
        token_a = guest_a["access_token"]
        token_b = guest_b["access_token"]
        self.assertEqual(self._submit(token_a).status_code, 202)
        self.assertEqual(self._submit(token_b).status_code, 202)

        current_a = self.client.get("/api/vendor/submissions/current", headers=self._auth(token_a))
        current_b = self.client.get("/api/vendor/submissions/current", headers=self._auth(token_b))
        self.assertEqual(current_a.status_code, 200, current_a.text)
        self.assertEqual(current_b.status_code, 200, current_b.text)
        self.assertNotEqual(current_a.json()["id"], current_b.json()["id"])
        self.assertEqual(current_a.json()["vendor_id"], guest_a["user"]["vendor_id"])
        self.assertEqual(current_b.json()["vendor_id"], guest_b["user"]["vendor_id"])

        stolen_submission = self.client.get(
            f"/api/vendor/submissions/{current_b.json()['id']}",
            headers=self._auth(token_a),
        )
        stolen_document = self.client.get(
            f"/api/vendor/documents/{current_b.json()['documents'][0]['id']}/url",
            headers=self._auth(token_a),
        )
        own_document = self.client.get(
            f"/api/vendor/documents/{current_a.json()['documents'][0]['id']}/url",
            headers=self._auth(token_a),
        )
        self.assertEqual(stolen_submission.status_code, 403)
        self.assertEqual(stolen_document.status_code, 403)
        self.assertEqual(own_document.status_code, 200)
        self.assertIn("url", own_document.json())

    def test_guest_cannot_access_admin_apis(self) -> None:
        guest = self._create_guest()
        token = guest["access_token"]
        created = self._submit(token)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get("/api/vendor/submissions/current", headers=self._auth(token))
        document_id = current.json()["documents"][0]["id"]
        submission_id = current.json()["id"]
        paths = [
            "/api/admin/dashboard",
            "/api/admin/submissions",
            f"/api/admin/submissions/{submission_id}",
            "/api/admin/audit",
            "/api/admin/vendors",
            f"/api/admin/documents/{document_id}/url",
        ]
        for path in paths:
            with self.subTest(path=path):
                response = self.client.get(path, headers=self._auth(token))
                self.assertEqual(response.status_code, 403, response.text)
                self.assertEqual(response.json()["error"]["code"], "FORBIDDEN")

    def test_guest_can_upload_check_status_and_resubmit(self) -> None:
        guest = self._create_guest()
        token = guest["access_token"]
        form = _unique_form()
        created = self._submit(token, form)
        self.assertEqual(created.status_code, 202, created.text)
        current = self.client.get("/api/vendor/submissions/current", headers=self._auth(token))
        self.assertEqual(current.status_code, 200, current.text)
        self.assertEqual(current.json()["status"], "queued")
        self.assertEqual(len(current.json()["documents"]), 4)
        self.assertNotIn("password_hash", current.text.lower())

        submission_id = current.json()["id"]
        version = current.json()["version"]
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE submissions SET status = 'pending' WHERE id = %s",
                    (submission_id,),
                )
                cur.execute(
                    "UPDATE vendors SET current_status = 'pending' WHERE id = %s",
                    (guest["user"]["vendor_id"],),
                )
            conn.commit()

        retry = self.client.post(
            f"/api/vendor/submissions/{submission_id}/resubmit",
            headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())},
            data=form,
            files=_files(),
        )
        self.assertEqual(retry.status_code, 202, retry.text)
        self.assertEqual(retry.json()["version"], version + 1)
        latest = self.client.get("/api/vendor/submissions/current", headers=self._auth(token))
        self.assertEqual(latest.status_code, 200, latest.text)
        self.assertEqual(latest.json()["status"], "queued")
        self.assertEqual(latest.json()["version"], version + 1)

        history = self.client.get("/api/vendor/submissions", headers=self._auth(token))
        self.assertEqual(history.status_code, 200, history.text)
        self.assertGreaterEqual(history.json()["total"], 2)

    def test_protected_vendor_apis_still_require_authentication(self) -> None:
        missing = self.client.get("/api/vendor/submissions/current")
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(missing.json()["error"]["code"], "UNAUTHORIZED")
        admin_missing = self.client.get("/api/admin/dashboard")
        self.assertEqual(admin_missing.status_code, 401)

    def test_demo_session_rate_limit_returns_structured_error(self) -> None:
        previous = os.environ.get("DEMO_SESSION_RATE_LIMIT")
        os.environ["DEMO_SESSION_RATE_LIMIT"] = "2/minute"
        try:
            get_settings.cache_clear()
            limiter.reset()
            client = TestClient(create_app())
            first = client.post("/api/auth/demo-session")
            second = client.post("/api/auth/demo-session")
            third = client.post("/api/auth/demo-session")
            for response in (first, second):
                self.assertEqual(response.status_code, 200, response.text)
                body = response.json()
                self.guest_user_ids.append(uuid.UUID(body["user"]["id"]))
                self.guest_vendor_ids.append(uuid.UUID(body["user"]["vendor_id"]))
            self.assertEqual(third.status_code, 429, third.text)
            self.assertEqual(third.json()["error"]["code"], "RATE_LIMITED")
        finally:
            if previous is None:
                os.environ.pop("DEMO_SESSION_RATE_LIMIT", None)
            else:
                os.environ["DEMO_SESSION_RATE_LIMIT"] = previous
            get_settings.cache_clear()
            limiter.reset()

    def test_openapi_lists_demo_session(self) -> None:
        payload = self.client.get("/openapi.json").json()
        self.assertIn("/api/auth/demo-session", payload["paths"])
        self.assertIn("post", payload["paths"]["/api/auth/demo-session"])
        self.assertNotIn("get", payload["paths"]["/api/auth/demo-session"])


if __name__ == "__main__":
    unittest.main()
