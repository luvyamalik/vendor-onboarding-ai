"""Phase 9 admin APIs. Isolated synthetic rows only. Does not process queued jobs."""

from __future__ import annotations

import json
import os
import secrets
import sys
import unittest
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient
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
from app.validation.formats import GSTIN_CHARS  # noqa: E402

TEST_PASSWORD = "Phase9Test#2026"
DEMO_SUBMISSION_ID = "7c039864-246a-4e42-b2b4-4c564bd481fa"
APEX_PAN = "AABCA1234C"
IFSC = "HDFC0001234"
ADDRESS = "22 Industrial Estate, Pune, Maharashtra 411001"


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
        "legal_name": f"Phase Nine {token.hex[:8]} Private Limited",
        "pan": pan,
        "gstin": _gstin_for(pan),
        "cin": f"U25190MH2018PTC{number % 1000000:06d}",
        "account": f"{200000000000 + (number % 700000000000)}",
    }


class AdminApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for Phase 9 tests")

    def setUp(self) -> None:
        get_settings.cache_clear()
        limiter.reset()
        self.client = TestClient(create_app())
        self.admin_email = self._create_admin()
        self.vendor_email, self.vendor_id, self.vendor_user_id = self._create_vendor()
        self.ids = _identity()

    def _create_admin(self) -> str:
        user_id = uuid.uuid4()
        email = f"phase9.admin.{user_id.hex}@test.local"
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
        return email

    def _create_vendor(self) -> tuple[str, uuid.UUID, uuid.UUID]:
        vendor_id = uuid.uuid4()
        user_id = uuid.uuid4()
        email = f"phase9.vendor.{user_id.hex}@test.local"
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO vendors (id, current_status) VALUES (%s, 'pending')", (vendor_id,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    """,
                    (user_id, email, hash_password(TEST_PASSWORD), vendor_id),
                )
            conn.commit()
        return email, vendor_id, user_id

    def _login(self, email: str) -> str:
        response = self.client.post("/api/auth/login", json={"email": email, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["access_token"]

    def _auth(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _insert_submission(
        self,
        *,
        status: str = "pending",
        decision: str | None = "pending",
        needs_human_review: bool = True,
        ids: dict[str, str] | None = None,
        vendor_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        ids = ids or self.ids
        vendor_id = vendor_id or self.vendor_id
        user_id = user_id or self.vendor_user_id
        submission_id = uuid.uuid4()
        form = {
            "legal_name": ids["legal_name"],
            "pan": ids["pan"],
            "gstin": ids["gstin"],
            "cin": ids["cin"],
            "registered_address": ADDRESS,
            "contact_name": "Phase Nine Contact",
            "email": "phase9.contact@test.local",
            "phone": "9876543210",
            "account_holder_name": ids["legal_name"],
            "account_number": ids["account"],
            "ifsc": IFSC,
        }
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, decision, decision_source, needs_human_review,
                        explanation, vendor_message, submitted_by, decided_at
                    )
                    VALUES (
                        %s, %s, 1, %s, 'completed', %s, %s, %s, %s, %s, %s, %s, 'engine', %s,
                        %s, %s, %s, now()
                    )
                    """,
                    (
                        submission_id,
                        vendor_id,
                        status,
                        Jsonb(form),
                        ids["legal_name"],
                        ids["pan"],
                        ids["gstin"],
                        ids["cin"],
                        ids["account"],
                        decision,
                        needs_human_review,
                        "Pending review or correction: near-match legal name.",
                        "Please correct the following items and resubmit.",
                        user_id,
                    ),
                )
                cur.execute(
                    """
                    UPDATE vendors
                    SET current_status = %s, current_submission_id = %s, updated_at = now()
                    WHERE id = %s
                    """,
                    (status, submission_id, vendor_id),
                )
            conn.commit()
        return submission_id

    def _insert_check(
        self,
        submission_id: uuid.UUID,
        check_code: str,
        *,
        status: str,
        severity: str,
        message: str,
        field_name: str | None = None,
        value_a: str | None = None,
        category: str = "cross_check",
    ) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO validation_checks (
                        submission_id, attempt, check_code, category, status, severity,
                        field_name, value_a, message
                    )
                    VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (submission_id, check_code, category, status, severity, field_name, value_a, message),
                )
            conn.commit()

    def test_vendor_cannot_access_admin_apis(self) -> None:
        token = self._login(self.vendor_email)
        headers = self._auth(token)
        paths = [
            "/api/admin/dashboard",
            "/api/admin/submissions",
            "/api/admin/audit",
            "/api/admin/vendors",
        ]
        for path in paths:
            response = self.client.get(path, headers=headers)
            self.assertEqual(response.status_code, 403, path)
        submission_id = self._insert_submission()
        detail = self.client.get(f"/api/admin/submissions/{submission_id}", headers=headers)
        self.assertEqual(detail.status_code, 403)
        review = self.client.post(
            f"/api/admin/submissions/{submission_id}/review",
            headers=headers,
            json={"action": "pending", "note": "Vendor should not review."},
        )
        self.assertEqual(review.status_code, 403)
        reveal = self.client.post(
            f"/api/admin/submissions/{submission_id}/reveal",
            headers=headers,
            json={"reason": "Vendor should not reveal."},
        )
        self.assertEqual(reveal.status_code, 403)

    def test_unauthenticated_admin_routes_are_rejected(self) -> None:
        response = self.client.get("/api/admin/dashboard")
        self.assertEqual(response.status_code, 401)

    def test_queue_masks_pan_and_supports_search_filter_pagination(self) -> None:
        submission_id = self._insert_submission()
        token = self._login(self.admin_email)
        headers = self._auth(token)
        response = self.client.get(
            "/api/admin/submissions",
            headers=headers,
            params={"search": self.ids["legal_name"], "status": "pending", "page": 1, "page_size": 6},
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertGreaterEqual(payload["total"], 1)
        match = next(item for item in payload["items"] if item["id"] == str(submission_id))
        self.assertNotEqual(match["submitted_pan"], self.ids["pan"])
        self.assertTrue(match["submitted_pan"].endswith(self.ids["pan"][-5:]))
        self.assertNotIn(self.ids["account"], json.dumps(payload))
        self.assertEqual(payload["page_size"], 6)
        display = f"SUB-{str(submission_id).replace('-', '')[:8].upper()}"
        by_display = self.client.get("/api/admin/submissions", headers=headers, params={"search": display})
        self.assertEqual(by_display.status_code, 200, by_display.text)
        self.assertTrue(any(item["id"] == str(submission_id) for item in by_display.json()["items"]))

    def test_detail_masks_sensitive_fields_by_default(self) -> None:
        submission_id = self._insert_submission()
        self._insert_check(
            submission_id,
            "PAN_FORM_VS_CARD",
            status="pass",
            severity="reject",
            message=f"Form PAN {self.ids['pan']} matches card.",
            field_name="pan",
            value_a=self.ids["pan"],
        )
        token = self._login(self.admin_email)
        response = self.client.get(f"/api/admin/submissions/{submission_id}", headers=self._auth(token))
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        dumped = json.dumps(payload)
        self.assertNotIn(self.ids["account"], dumped)
        self.assertNotIn(self.ids["pan"], dumped)
        self.assertTrue(payload["masked"])
        self.assertEqual(payload["submitted_account_number"][-4:], self.ids["account"][-4:])
        self.assertNotEqual(payload["form_snapshot"]["account_number"], self.ids["account"])

    def test_reveal_requires_reason_and_audits_without_storing_secret(self) -> None:
        submission_id = self._insert_submission()
        token = self._login(self.admin_email)
        headers = self._auth(token)
        missing = self.client.post(
            f"/api/admin/submissions/{submission_id}/reveal",
            headers=headers,
            json={"reason": ""},
        )
        self.assertEqual(missing.status_code, 422)
        revealed = self.client.post(
            f"/api/admin/submissions/{submission_id}/reveal",
            headers=headers,
            json={"reason": "Verify beneficiary name and account continuity", "fields": ["account_number", "pan"]},
        )
        self.assertEqual(revealed.status_code, 200, revealed.text)
        body = revealed.json()
        self.assertEqual(body["fields"]["account_number"], self.ids["account"])
        self.assertEqual(body["fields"]["pan"], self.ids["pan"])
        self.assertEqual(body["expires_in"], 60)
        audit = self.client.get(f"/api/admin/submissions/{submission_id}/audit", headers=headers)
        self.assertEqual(audit.status_code, 200, audit.text)
        events = [item for item in audit.json()["items"] if item["event_type"] == "sensitive_unmasked"]
        self.assertEqual(len(events), 1)
        dumped = json.dumps(events[0]["payload"])
        self.assertNotIn(self.ids["account"], dumped)
        self.assertNotIn(self.ids["pan"], dumped)
        self.assertIn("account_last4", events[0]["payload"])

    def test_review_requires_note(self) -> None:
        submission_id = self._insert_submission()
        token = self._login(self.admin_email)
        response = self.client.post(
            f"/api/admin/submissions/{submission_id}/review",
            headers=self._auth(token),
            json={"action": "pending", "note": "   "},
        )
        self.assertEqual(response.status_code, 422)

    def test_near_match_name_can_be_approved_with_note(self) -> None:
        submission_id = self._insert_submission()
        self._insert_check(
            submission_id,
            "NAME_FORM_VS_PAN",
            status="needs_review",
            severity="pending",
            message="Legal name is a near match.",
            field_name="legal_name",
        )
        token = self._login(self.admin_email)
        response = self.client.post(
            f"/api/admin/submissions/{submission_id}/review",
            headers=self._auth(token),
            json={"action": "approve", "note": "Near-match spelling accepted after document inspection."},
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["status"], "approved")
        self.assertEqual(payload["decision_source"], "admin")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT approved_by, pan FROM vendor_master WHERE vendor_id = %s", (self.vendor_id,))
                master = cur.fetchone()
                cur.execute("SELECT pan FROM vendor_master WHERE pan = %s", (APEX_PAN,))
                apex = cur.fetchone()
        self.assertIsNotNone(master)
        self.assertEqual(master["approved_by"], "admin")
        self.assertEqual(master["pan"], self.ids["pan"])
        self.assertIsNotNone(apex)

    def test_confirmed_duplicate_cannot_be_approved(self) -> None:
        submission_id = self._insert_submission(status="rejected", decision="rejected")
        self._insert_check(
            submission_id,
            "DUPLICATE_CONFIRMED",
            status="fail",
            severity="reject",
            message="Confirmed duplicate PAN against an approved vendor.",
            field_name="pan",
            category="duplicate",
        )
        token = self._login(self.admin_email)
        response = self.client.post(
            f"/api/admin/submissions/{submission_id}/review",
            headers=self._auth(token),
            json={"action": "approve", "note": "Trying to override a confirmed duplicate."},
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["error"]["code"], "OVERRIDE_BLOCKED")
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT vendor_id FROM vendor_master WHERE vendor_id = %s", (self.vendor_id,))
                self.assertIsNone(cur.fetchone())

    def test_unreadable_document_cannot_be_approved(self) -> None:
        submission_id = self._insert_submission()
        self._insert_check(
            submission_id,
            "DOCUMENT_UNREADABLE",
            status="fail",
            severity="pending",
            message="Unreadable documents: gst_certificate.",
            field_name="gst_certificate",
            category="extraction",
        )
        token = self._login(self.admin_email)
        response = self.client.post(
            f"/api/admin/submissions/{submission_id}/review",
            headers=self._auth(token),
            json={"action": "approve", "note": "Trying to override an unreadable document."},
        )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json()["error"]["code"], "OVERRIDE_BLOCKED")

    def test_keep_pending_and_reject_with_note(self) -> None:
        pending_id = self._insert_submission()
        token = self._login(self.admin_email)
        headers = self._auth(token)
        pending = self.client.post(
            f"/api/admin/submissions/{pending_id}/review",
            headers=headers,
            json={"action": "pending", "note": "Need a clearer bank proof before approval."},
        )
        self.assertEqual(pending.status_code, 200, pending.text)
        self.assertEqual(pending.json()["status"], "pending")
        self.assertEqual(pending.json()["decision_source"], "admin")

        reject_vendor_email, reject_vendor_id, reject_user_id = self._create_vendor()
        reject_ids = _identity()
        reject_id = self._insert_submission(
            ids=reject_ids,
            vendor_id=reject_vendor_id,
            user_id=reject_user_id,
        )
        rejected = self.client.post(
            f"/api/admin/submissions/{reject_id}/review",
            headers=headers,
            json={"action": "reject", "note": "Shared account remains unresolved after review."},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")
        self.assertTrue(reject_vendor_email)

    def test_dashboard_and_audit_use_live_counts(self) -> None:
        submission_id = self._insert_submission()
        token = self._login(self.admin_email)
        headers = self._auth(token)
        dashboard = self.client.get("/api/admin/dashboard", headers=headers)
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        payload = dashboard.json()
        self.assertGreaterEqual(payload["total_submissions"], 1)
        self.assertIn("volume_last_7_days", payload)
        self.assertEqual(len(payload["volume_last_7_days"]), 7)
        audit = self.client.get("/api/admin/audit", headers=headers, params={"page_size": 5})
        self.assertEqual(audit.status_code, 200, audit.text)
        self.assertIn("items", audit.json())
        review = self.client.post(
            f"/api/admin/submissions/{submission_id}/review",
            headers=headers,
            json={"action": "pending", "note": "Keep pending so the audit search has an isolated event."},
        )
        self.assertEqual(review.status_code, 200, review.text)
        display = f"SUB-{str(submission_id).replace('-', '')[:8].upper()}"
        filtered = self.client.get("/api/admin/audit", headers=headers, params={"search": display, "page_size": 20})
        self.assertEqual(filtered.status_code, 200, filtered.text)
        self.assertGreaterEqual(filtered.json()["total"], 1)
        self.assertTrue(all(item.get("display_id") == display for item in filtered.json()["items"]))

    def test_protected_demo_submission_is_unchanged(self) -> None:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT status, decision FROM submissions WHERE id = %s", (DEMO_SUBMISSION_ID,))
                row = cur.fetchone()
        if row is None:
            self.skipTest("Protected demo submission is not present")
        self.assertEqual(row["status"], "queued")
        self.assertIsNone(row["decision"])
