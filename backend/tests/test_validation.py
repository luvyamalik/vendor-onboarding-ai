"""Phase 6 validation and decision tests. Synthetic data only."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv
from psycopg.rows import dict_row

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.db import get_connection  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.submissions import RESUBMIT_STATUSES  # noqa: E402
from app.validation.duplicates import load_duplicate_context  # noqa: E402
from app.validation.engine import validate_packet  # noqa: E402
from app.validation.formats import GSTIN_CHARS, gstin_checksum_valid, pan_format_valid  # noqa: E402
from app.validation.models import (  # noqa: E402
    DocumentExtraction,
    DuplicateMatch,
    ExtractedField,
    ValidationPacket,
)
from app.validation.names import compare_names  # noqa: E402
from app.validation.persistence import (  # noqa: E402
    PersistenceConstraintError,
    persist_unique_conflict,
    persist_validation,
)

NAME = "Northstar Components Private Limited"
PAN = "AABCT1234C"
GSTIN = "27AABCT1234C1ZW"
CIN = "U25190MH2018PTC654321"
IFSC = "HDFC0001234"
ACCOUNT = "123456789012"
ADDRESS = "22 Industrial Estate, Pune, Maharashtra 411001"
APEX_PAN = "AABCA1234C"
APEX_GSTIN = "27AABCA1234C1ZF"
APEX_CIN = "U25190MH2018PTC123456"
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "validation"


def _field(
    value: str | None,
    confidence: float = 0.92,
    ocr_supported: bool | None = None,
    vision_supported: bool | None = None,
) -> ExtractedField:
    supported = bool(value) if ocr_supported is None else ocr_supported
    vision = (True if value else False) if vision_supported is None else vision_supported
    return ExtractedField(
        value=value,
        normalized_value=value,
        combined_confidence=confidence if value else 0.0,
        ocr_supported=supported,
        vision_supported=vision,
        format_valid=True if value else None,
    )


def _extraction(doc_type: str, fields: dict[str, str | None], status: str = "success", detected: str | None = None, raw_text: str = "") -> DocumentExtraction:
    return DocumentExtraction(
        doc_type=doc_type,
        status=status,
        detected_doc_type=detected or doc_type,
        overall_confidence=0.9 if status == "success" else 0.4,
        raw_text=raw_text or " ".join(str(value) for value in fields.values() if value),
        fields={name: _field(value) for name, value in fields.items()},
        error_message="Document unreadable." if status == "failed" else None,
    )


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


def _form(**overrides: str) -> dict[str, str]:
    payload = {
        "legal_name": NAME,
        "pan": PAN,
        "gstin": GSTIN,
        "cin": CIN,
        "registered_address": ADDRESS,
        "contact_name": "Priya Shah",
        "email": "phase6.vendor@test.local",
        "phone": "9876543210",
        "account_holder_name": NAME,
        "account_number": ACCOUNT,
        "ifsc": IFSC,
    }
    payload.update(overrides)
    return payload


def _packet(**overrides: object) -> ValidationPacket:
    gst_text = f"GST CERTIFICATE {NAME} GSTIN {GSTIN} PAN {PAN} {ADDRESS}"
    packet = ValidationPacket(
        vendor_id=uuid.uuid4(),
        submission_id=uuid.uuid4(),
        attempt=1,
        form=_form(),
        documents=["pan_card", "gst_certificate", "incorporation_certificate", "bank_proof"],
        extractions={
            "pan_card": _extraction("pan_card", {"legal_name": NAME, "pan": PAN}),
            "gst_certificate": _extraction(
                "gst_certificate",
                {"legal_name": NAME, "gstin": GSTIN, "pan": PAN},
                raw_text=gst_text,
            ),
            "incorporation_certificate": _extraction(
                "incorporation_certificate",
                {"legal_name": NAME, "cin": CIN},
            ),
            "bank_proof": _extraction(
                "bank_proof",
                {"account_holder": NAME, "account_number": ACCOUNT, "ifsc": IFSC},
            ),
        },
    )
    for key, value in overrides.items():
        setattr(packet, key, value)
    return packet


def _packet_from_fixture(name: str) -> tuple[ValidationPacket, str]:
    payload = json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))
    extractions = {}
    for doc_type, item in payload["extractions"].items():
        extractions[doc_type] = _extraction(
            doc_type,
            item.get("fields") or {},
            status=item.get("status", "success"),
            detected=item.get("detected_doc_type"),
            raw_text=item.get("raw_text") or "",
        )
        if item.get("error_message"):
            extractions[doc_type].error_message = item["error_message"]
    packet = ValidationPacket(
        vendor_id=uuid.uuid4(),
        submission_id=uuid.uuid4(),
        attempt=1,
        form=payload["form"],
        documents=payload["documents"],
        extractions=extractions,
        master_matches=[
            DuplicateMatch(
                match["kind"],
                match["vendor_id"],
                None,
                match["field_name"],
                match["value"],
            )
            for match in payload.get("master_matches") or []
        ],
    )
    return packet, payload["expected_decision"]


class ValidationUnitTests(unittest.TestCase):
    def test_valid_submission_is_approved(self) -> None:
        result = validate_packet(_packet())
        self.assertEqual(result.decision, "approved")
        self.assertTrue(gstin_checksum_valid(GSTIN))
        self.assertTrue(any(check.check_code == "PAN_FORM_VS_CARD" and check.status == "pass" for check in result.checks))

    def test_missing_document_is_pending(self) -> None:
        packet = _packet()
        packet.documents = ["pan_card", "gst_certificate", "incorporation_certificate"]
        packet.extractions.pop("bank_proof")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "approved")

    def test_missing_extracted_field_is_pending(self) -> None:
        packet = _packet()
        packet.extractions["pan_card"].fields["pan"] = _field(None)
        packet.extractions["pan_card"].status = "low_confidence"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")

    def test_invalid_pan_is_pending(self) -> None:
        packet = _packet()
        packet.form["pan"] = "BADPAN"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(any(check.check_code == "PAN_FORMAT" and check.status == "fail" for check in result.checks))

    def test_invalid_gstin_is_pending(self) -> None:
        packet = _packet()
        packet.form["gstin"] = "27AABCT1234C1Z5"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(any(check.check_code in {"GSTIN_FORMAT", "GSTIN_CHECKSUM"} and check.status == "fail" for check in result.checks))

    def test_gstin_pan_mismatch_rejected_when_confident(self) -> None:
        packet = _packet()
        packet.form["pan"] = "AAACT9999C"
        packet.extractions["pan_card"].fields["pan"] = _field("AAACT9999C")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")
        self.assertTrue(any(check.check_code == "GSTIN_EMBEDDED_PAN_MATCH" and check.status == "fail" for check in result.checks))
        self.assertEqual(packet.extractions["gst_certificate"].fields["gstin"].normalized_value, GSTIN)

    def test_legal_name_mismatch_rejected_when_confident(self) -> None:
        packet = _packet()
        packet.extractions["gst_certificate"].fields["legal_name"] = _field("Northstar Logistics Private Limited")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")

    def test_invalid_cin_is_pending(self) -> None:
        packet = _packet()
        packet.form["cin"] = "BADCIN"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")

    def test_invalid_ifsc_is_pending(self) -> None:
        packet = _packet()
        packet.form["ifsc"] = "BADIFSC"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")

    def test_bank_holder_mismatch_rejected_when_confident(self) -> None:
        packet = _packet()
        packet.extractions["bank_proof"].fields["account_holder"] = _field("Other Entity Private Limited")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")

    def test_duplicate_pan_against_master_is_rejected(self) -> None:
        packet = _packet()
        packet.master_matches = [DuplicateMatch("master", "apex", None, "pan", PAN)]
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")
        self.assertTrue(any(check.check_code == "DUPLICATE_CONFIRMED" and check.status == "fail" for check in result.checks))

    def test_duplicate_gstin_against_master_is_rejected(self) -> None:
        packet = _packet()
        packet.master_matches = [DuplicateMatch("master", "apex", None, "gstin", GSTIN)]
        self.assertEqual(validate_packet(packet).decision, "rejected")

    def test_duplicate_cin_against_master_is_rejected(self) -> None:
        packet = _packet()
        packet.master_matches = [DuplicateMatch("master", "apex", None, "cin", CIN)]
        self.assertEqual(validate_packet(packet).decision, "rejected")

    def test_shared_bank_account_is_pending_not_rejected(self) -> None:
        packet = _packet()
        packet.master_matches = [DuplicateMatch("master", "apex", None, "account_number", ACCOUNT)]
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(result.needs_human_review)
        self.assertTrue(any(check.check_code == "DUPLICATE_BANK_ACCOUNT_REVIEW" for check in result.checks))

    def test_low_confidence_extraction_cannot_approve(self) -> None:
        packet = _packet()
        packet.extractions["gst_certificate"].status = "low_confidence"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "approved")

    def test_masked_account_match_needs_review(self) -> None:
        packet = _packet()
        packet.extractions["bank_proof"].fields["account_number"] = _field("XXXXXXXX9012")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(any(check.check_code == "BANK_ACCOUNT_MASKED_MATCH" and check.status == "needs_review" for check in result.checks))

    def test_multiple_failures_keep_reject_priority(self) -> None:
        packet = _packet()
        packet.form["ifsc"] = "BADIFSC"
        packet.master_matches = [DuplicateMatch("master", "apex", None, "pan", PAN)]
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")

    def test_suffix_variation_is_accepted(self) -> None:
        match = compare_names("Northstar Components Private Limited", "Northstar Components Pvt Ltd")
        self.assertEqual(match.band, "accepted_suffix")
        packet = _packet()
        packet.extractions["bank_proof"].fields["account_holder"] = _field("Northstar Components Pvt Ltd")
        packet.form["account_holder_name"] = "Northstar Components Pvt Ltd"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "approved")
        self.assertTrue(any(check.check_code == "NAME_VARIATION_ACCEPTED" for check in result.checks))

    def test_weak_gstin_pan_mismatch_is_pending(self) -> None:
        packet = _packet()
        packet.form["pan"] = "AAACT9999C"
        packet.extractions["pan_card"].fields["pan"] = _field("AAACT9999C")
        packet.extractions["gst_certificate"].status = "low_confidence"
        packet.extractions["gst_certificate"].fields["gstin"].combined_confidence = 0.4
        packet.extractions["gst_certificate"].fields["gstin"].ocr_supported = False
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "rejected")

    def test_decision_does_not_require_groq(self) -> None:
        result = validate_packet(_packet())
        self.assertIn(result.decision, {"approved", "pending", "rejected"})
        self.assertTrue(result.vendor_message)

    def test_known_gstin_checksums(self) -> None:
        self.assertTrue(gstin_checksum_valid(GSTIN))
        self.assertTrue(gstin_checksum_valid(APEX_GSTIN))
        self.assertFalse(gstin_checksum_valid("27AABCT1234C1Z5"))
        self.assertTrue(pan_format_valid(PAN))
        self.assertFalse(pan_format_valid("AABPT1234C"))

    def test_masked_account_mismatch_is_pending(self) -> None:
        packet = _packet()
        packet.extractions["bank_proof"].fields["account_number"] = _field("XXXXXXXX0000")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "approved")

    def test_extraction_failure_cannot_approve(self) -> None:
        packet = _packet()
        packet.extractions["pan_card"].status = "failed"
        packet.extractions["pan_card"].error_message = "Extraction failed."
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(any(check.check_code == "EXTRACTION_FAILED" and check.status == "fail" for check in result.checks))

    def test_gst_without_visible_pan_can_approve(self) -> None:
        packet = _packet()
        packet.extractions["gst_certificate"].fields.pop("pan")
        packet.extractions["gst_certificate"].raw_text = f"GST CERTIFICATE {NAME} GSTIN {GSTIN} {ADDRESS}"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "approved")

    def test_edge_case_fixtures(self) -> None:
        for name in (
            "happy_path.json",
            "edge_bank_name_variation.json",
            "edge_duplicate_apex.json",
            "edge_gstin_pan_mismatch.json",
            "edge_unreadable_gst.json",
        ):
            packet, expected = _packet_from_fixture(name)
            result = validate_packet(packet)
            self.assertEqual(result.decision, expected, msg=name)
            if name == "edge_bank_name_variation.json":
                self.assertTrue(any(check.check_code == "NAME_VARIATION_ACCEPTED" for check in result.checks))
            if name == "edge_unreadable_gst.json":
                self.assertTrue(any(check.check_code == "DOCUMENT_UNREADABLE" and check.status == "fail" for check in result.checks))
                self.assertTrue(result.correction_fields)


class ValidationPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for persistence tests")

    def _ids(
        self,
        pan: str = PAN,
        gstin: str = GSTIN,
        cin: str = CIN,
        legal_name: str = NAME,
        account: str = ACCOUNT,
    ) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
        vendor_id = uuid.uuid4()
        user_id = uuid.uuid4()
        submission_id = uuid.uuid4()
        email = f"phase6.{user_id.hex}@test.local"
        form = _form(
            pan=pan,
            gstin=gstin,
            cin=cin,
            legal_name=legal_name,
            account_holder_name=legal_name,
            account_number=account,
        )
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO vendors (id) VALUES (%s)", (vendor_id,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    """,
                    (user_id, email, hash_password("Phase6Test#2026"), vendor_id),
                )
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by
                    )
                    VALUES (%s, %s, 1, 'processing', 'validating', %s::jsonb, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        submission_id,
                        vendor_id,
                        __import__("json").dumps(form),
                        legal_name,
                        pan,
                        gstin,
                        cin,
                        account,
                        user_id,
                    ),
                )
            conn.commit()
        return vendor_id, user_id, submission_id

    def _insert_docs_and_extraction(
        self,
        submission_id: uuid.UUID,
        pan: str,
        gstin: str,
        cin: str,
        legal_name: str = NAME,
        account: str = ACCOUNT,
    ) -> None:
        docs = {
            "pan_card": {"legal_name": legal_name, "pan": pan},
            "gst_certificate": {"legal_name": legal_name, "gstin": gstin, "pan": pan},
            "incorporation_certificate": {"legal_name": legal_name, "cin": cin},
            "bank_proof": {"account_holder": legal_name, "account_number": account, "ifsc": IFSC},
        }
        with get_connection() as conn:
            with conn.cursor() as cur:
                for doc_type, fields in docs.items():
                    document_id = uuid.uuid4()
                    cur.execute(
                        """
                        INSERT INTO documents (
                            id, submission_id, doc_type, storage_path, original_filename, mime_type,
                            detected_signature, file_size_bytes, page_count, sha256
                        )
                        VALUES (%s, %s, %s, %s, %s, 'application/pdf', 'pdf', 1200, 1, %s)
                        """,
                        (
                            document_id,
                            submission_id,
                            doc_type,
                            f"vendor-docs/{submission_id}/{doc_type}.pdf",
                            f"{doc_type}.pdf",
                            "b" * 64,
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO extraction_runs (
                            submission_id, document_id, attempt, extraction_method, text_char_count,
                            pages_processed, detected_doc_type, overall_confidence, raw_text, status, model_name
                        )
                        VALUES (%s, %s, 1, 'native_pdf', 80, 1, %s, 0.9, %s, 'success', 'fixture')
                        RETURNING id
                        """,
                        (
                            submission_id,
                            document_id,
                            doc_type,
                            f"{doc_type} {legal_name} {ADDRESS} {' '.join(fields.values())}",
                        ),
                    )
                    run_id = cur.fetchone()[0]
                    for field_name, value in fields.items():
                        cur.execute(
                            """
                            INSERT INTO extraction_fields (
                                extraction_run_id, field_name, raw_value, normalized_value,
                                ocr_supported, vision_supported, format_valid, combined_confidence, source
                            )
                            VALUES (%s, %s, %s, %s, true, true, true, 0.92, 'native_text')
                            """,
                            (run_id, field_name, value, value),
                        )
            conn.commit()

    def test_persistence_audit_and_repeat_are_idempotent(self) -> None:
        seed = uuid.uuid4()
        pan = f"AACCT{seed.int % 10000:04d}C"
        gstin = _gstin_for(pan)
        cin = f"U25190MH2018PTC{seed.int % 1000000:06d}"
        legal_name = f"Northstar {seed.hex[:8].upper()} Private Limited"
        account = f"{seed.int % 10**12:012d}"
        vendor_id, _user_id, submission_id = self._ids(
            pan=pan, gstin=gstin, cin=cin, legal_name=legal_name, account=account
        )
        self._insert_docs_and_extraction(
            submission_id, pan, gstin, cin, legal_name=legal_name, account=account
        )
        first = persist_validation(submission_id)
        second = persist_validation(submission_id)
        self.assertEqual(first.decision, second.decision)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT COUNT(*) AS n FROM validation_checks WHERE submission_id = %s AND attempt = 1",
                    (submission_id,),
                )
                count = cur.fetchone()["n"]
                cur.execute(
                    "SELECT decision, submitted_pan FROM submissions WHERE id = %s",
                    (submission_id,),
                )
                row = cur.fetchone()
                cur.execute(
                    "SELECT COUNT(*) AS n FROM audit_events WHERE submission_id = %s AND event_type = 'decision_made'",
                    (submission_id,),
                )
                audits = cur.fetchone()["n"]
                cur.execute("SELECT pan FROM vendor_master WHERE vendor_id = %s", (vendor_id,))
                master = cur.fetchone()
                cur.execute("SELECT pan FROM vendor_master WHERE pan = %s", (APEX_PAN,))
                apex = cur.fetchone()
        self.assertGreater(count, 10)
        self.assertEqual(row["submitted_pan"], pan)
        self.assertEqual(audits, 1)
        self.assertEqual(first.decision, "approved")
        self.assertIsNotNone(master)
        self.assertIsNotNone(apex)
        self.assertEqual(apex["pan"], APEX_PAN)

    def test_isolation_does_not_use_demo_vendor(self) -> None:
        seed = uuid.uuid4()
        pan = f"AACCU{seed.int % 10000:04d}C"
        gstin = _gstin_for(pan)
        cin = f"U25190MH2018PTC{seed.int % 1000000:06d}"
        legal_name = f"Isolate {seed.hex[:8].upper()} Private Limited"
        account = f"{(seed.int // 7) % 10**12:012d}"
        vendor_id, _user_id, submission_id = self._ids(
            pan=pan, gstin=gstin, cin=cin, legal_name=legal_name, account=account
        )
        self._insert_docs_and_extraction(
            submission_id, pan, gstin, cin, legal_name=legal_name, account=account
        )
        persist_validation(submission_id, apply_decision=False)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT vendor_id, decision FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
                cur.execute(
                    "SELECT status FROM submissions WHERE id = '7c039864-246a-4e42-b2b4-4c564bd481fa'"
                )
                demo = cur.fetchone()
        self.assertEqual(str(row["vendor_id"]), str(vendor_id))
        self.assertIsNone(row["decision"])
        if demo:
            self.assertEqual(demo["status"], "queued")

    def test_apex_duplicate_is_rejected_without_changing_master(self) -> None:
        vendor_id, user_id, submission_id = self._ids(pan=APEX_PAN, gstin=APEX_GSTIN, cin=APEX_CIN)
        self._insert_docs_and_extraction(submission_id, APEX_PAN, APEX_GSTIN, APEX_CIN)
        result = persist_validation(submission_id)
        self.assertEqual(result.decision, "rejected")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT pan, gstin, cin FROM vendor_master WHERE pan = %s", (APEX_PAN,))
                apex = cur.fetchone()
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (vendor_id,))
                created = cur.fetchone()["n"]
                cur.execute("SELECT submitted_pan, decision FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
        self.assertEqual(apex["pan"], APEX_PAN)
        self.assertEqual(apex["gstin"], APEX_GSTIN)
        self.assertEqual(apex["cin"], APEX_CIN)
        self.assertEqual(created, 0)
        self.assertEqual(row["submitted_pan"], APEX_PAN)
        self.assertEqual(row["decision"], "rejected")
        self.assertIsNotNone(user_id)


OTHER_HOLDER = "Other Entity Private Limited"


class ValidationRemediationTests(unittest.TestCase):
    def test_missing_bank_extraction_mismatching_holder_is_pending(self) -> None:
        packet = _packet()
        packet.form["account_holder_name"] = OTHER_HOLDER
        packet.extractions.pop("bank_proof")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "rejected")
        bank = next(check for check in result.checks if check.check_code == "NAME_BANK_VS_LEGAL")
        self.assertEqual(bank.status, "skipped")
        self.assertIn("pending", RESUBMIT_STATUSES)
        self.assertTrue(result.correction_fields)

    def test_failed_bank_extraction_mismatching_holder_is_pending(self) -> None:
        packet = _packet()
        packet.form["account_holder_name"] = OTHER_HOLDER
        packet.extractions["bank_proof"].status = "failed"
        packet.extractions["bank_proof"].error_message = "Extraction failed."
        packet.extractions["bank_proof"].fields["account_holder"] = _field(OTHER_HOLDER)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        bank = next(check for check in result.checks if check.check_code == "NAME_BANK_VS_LEGAL")
        self.assertEqual(bank.status, "skipped")
        self.assertIn(result.decision, RESUBMIT_STATUSES)

    def test_low_confidence_bank_extraction_mismatching_holder_is_pending(self) -> None:
        packet = _packet()
        packet.form["account_holder_name"] = OTHER_HOLDER
        packet.extractions["bank_proof"].status = "low_confidence"
        packet.extractions["bank_proof"].fields["account_holder"] = _field(OTHER_HOLDER)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        bank = next(check for check in result.checks if check.check_code == "NAME_BANK_VS_LEGAL")
        self.assertEqual(bank.status, "skipped")

    def test_successful_bank_mismatch_still_rejected(self) -> None:
        packet = _packet()
        packet.extractions["bank_proof"].fields["account_holder"] = _field(OTHER_HOLDER)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")
        self.assertEqual(result.correction_fields, [])
        self.assertFalse(result.needs_human_review)

    def test_successful_matching_bank_extraction_is_approved(self) -> None:
        result = validate_packet(_packet())
        self.assertEqual(result.decision, "approved")
        self.assertFalse(result.needs_human_review)
        self.assertEqual(result.correction_fields, [])

    def test_required_field_confidence_069_is_pending(self) -> None:
        packet = _packet()
        packet.extractions["pan_card"].fields["pan"] = _field(PAN, confidence=0.69)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "rejected")
        self.assertTrue(result.needs_human_review)

    def test_required_field_confidence_070_can_approve(self) -> None:
        packet = _packet()
        packet.extractions["pan_card"].fields["pan"] = _field(PAN, confidence=0.70)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "approved")

    def test_required_field_without_evidence_is_pending(self) -> None:
        packet = _packet()
        packet.extractions["pan_card"].fields["pan"] = _field(
            PAN, confidence=0.92, ocr_supported=False, vision_supported=False
        )
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "approved")

    def test_success_run_with_unsupported_required_field_is_pending(self) -> None:
        packet = _packet()
        packet.extractions["gst_certificate"].status = "success"
        packet.extractions["gst_certificate"].fields["gstin"] = _field(
            GSTIN, confidence=0.95, ocr_supported=False, vision_supported=False
        )
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "rejected")

    def test_optional_gst_pan_low_confidence_is_pending(self) -> None:
        packet = _packet()
        packet.extractions["gst_certificate"].raw_text = f"GST CERTIFICATE {NAME} GSTIN {GSTIN} {ADDRESS}"
        packet.extractions["gst_certificate"].fields["pan"] = _field(PAN, confidence=0.50)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertNotEqual(result.decision, "approved")

    def test_conditional_gst_pan_required_when_visible(self) -> None:
        packet = _packet()
        packet.extractions["gst_certificate"].fields.pop("pan")
        packet.extractions["gst_certificate"].raw_text = (
            f"GST CERTIFICATE {NAME} GSTIN {GSTIN} PAN {PAN} {ADDRESS}"
        )
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(
            any(
                check.check_code == "EXTRACTION_LOW_CONFIDENCE" and check.status == "fail"
                for check in result.checks
            )
        )

    def test_invalid_format_pending_does_not_require_human_review(self) -> None:
        packet = _packet()
        packet.form["pan"] = "BADPAN"
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertFalse(result.needs_human_review)
        self.assertTrue(result.correction_fields)

    def test_masked_account_pending_requires_human_review(self) -> None:
        packet = _packet()
        packet.extractions["bank_proof"].fields["account_number"] = _field("XXXXXXXX9012")
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(result.needs_human_review)

    def test_confirmed_duplicate_reject_has_no_correction_fields(self) -> None:
        packet = _packet()
        packet.master_matches = [DuplicateMatch("master", "apex", None, "pan", PAN)]
        result = validate_packet(packet)
        self.assertEqual(result.decision, "rejected")
        self.assertFalse(result.needs_human_review)
        self.assertEqual(result.correction_fields, [])


class _FakeCursor:
    def __init__(self, master_rows: list[dict], inflight_rows: list[dict]) -> None:
        self.master_rows = master_rows
        self.inflight_rows = inflight_rows
        self._rows: list[dict] = []

    def execute(self, sql: str, params: object = None) -> None:
        if "FROM users" in sql:
            self._rows = []
            return
        self._rows = self.master_rows if "vendor_master" in sql else self.inflight_rows

    def fetchone(self) -> dict | None:
        return None

    def fetchall(self) -> list[dict]:
        return self._rows


class DuplicateNormalizationTests(unittest.TestCase):
    def test_inflight_gstin_lowercase_is_detected_without_rewriting_source(self) -> None:
        packet = _packet()
        stored = "27aabct1234c1zw"
        cursor = _FakeCursor(
            [],
            [
                {
                    "vendor_id": uuid.uuid4(),
                    "id": uuid.uuid4(),
                    "submitted_legal_name": "Other Vendor Private Limited",
                    "submitted_pan": "ZZZZZ9999Z",
                    "submitted_gstin": stored,
                    "submitted_cin": "U25190MH2018PTC000001",
                    "submitted_account_number": "999999999999",
                }
            ],
        )
        load_duplicate_context(cursor, packet)
        self.assertTrue(any(match.field_name == "gstin" for match in packet.inflight_matches))
        self.assertEqual(cursor.inflight_rows[0]["submitted_gstin"], stored)
        result = validate_packet(packet)
        self.assertEqual(result.decision, "pending")
        self.assertTrue(
            any(check.check_code == "DUPLICATE_IN_PROGRESS" and check.status == "fail" for check in result.checks)
        )


class ValidationPersistenceRemediationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for persistence tests")

    _ids = ValidationPersistenceTests._ids
    _insert_docs_and_extraction = ValidationPersistenceTests._insert_docs_and_extraction

    def _unique_identity(self) -> tuple[str, str, str, str, str]:
        seed = uuid.uuid4()
        pan = f"AACCT{seed.int % 10000:04d}C"
        return (
            pan,
            _gstin_for(pan),
            f"U25190MH2018PTC{seed.int % 1000000:06d}",
            f"Remediate {seed.hex[:8].upper()} Private Limited",
            f"{seed.int % 10**12:012d}",
        )

    def _insert_inflight(
        self,
        pan: str,
        gstin: str,
        cin: str,
        legal_name: str,
        account: str,
        status: str = "queued",
    ) -> tuple[uuid.UUID, uuid.UUID]:
        vendor_id, _user_id, submission_id = self._ids(
            pan=pan, gstin=gstin, cin=cin, legal_name=legal_name, account=account
        )
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE submissions SET status = %s WHERE id = %s",
                    (status, submission_id),
                )
            conn.commit()
        return vendor_id, submission_id

    def test_inflight_pan_whitespace_duplicate_is_pending(self) -> None:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        spaced = f"{pan[:5]} {pan[5:]}"
        self._insert_inflight(spaced, gstin, cin, legal_name, account)
        packet = _packet()
        packet.form["pan"] = pan
        packet.form["gstin"] = gstin
        packet.form["cin"] = cin
        packet.form["account_number"] = account
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
                cur.execute("SELECT submitted_pan FROM submissions WHERE submitted_pan = %s", (spaced,))
                stored = cur.fetchone()
        self.assertTrue(any(match.field_name == "pan" for match in packet.inflight_matches))
        self.assertEqual(stored["submitted_pan"], spaced)
        self.assertTrue(
            any(
                check.check_code == "DUPLICATE_IN_PROGRESS" and check.status == "fail"
                for check in validate_packet(packet).checks
            )
        )

    def test_inflight_cin_whitespace_duplicate_is_pending(self) -> None:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        spaced = f"{cin[:10]} {cin[10:]}"
        self._insert_inflight(pan, gstin, spaced, legal_name, account)
        packet = _packet()
        packet.form["pan"] = pan
        packet.form["gstin"] = gstin
        packet.form["cin"] = cin
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
                cur.execute("SELECT submitted_cin FROM submissions WHERE submitted_cin = %s", (spaced,))
                stored = cur.fetchone()
        self.assertTrue(any(match.field_name == "cin" for match in packet.inflight_matches))
        self.assertEqual(stored["submitted_cin"], spaced)

    def test_same_vendor_resubmission_is_not_an_inflight_duplicate(self) -> None:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        vendor_id, first_id = self._insert_inflight(pan, gstin, cin, legal_name, account, status="pending")
        packet = _packet()
        packet.vendor_id = vendor_id
        packet.form["pan"] = pan
        packet.form["gstin"] = gstin
        packet.form["cin"] = cin
        packet.form["account_number"] = account
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
        own_matches = [
            match
            for match in packet.inflight_matches
            if match.vendor_id == str(vendor_id) or match.submission_id == str(first_id)
        ]
        self.assertEqual(own_matches, [])
        self.assertIsNotNone(first_id)

    def test_different_vendor_inflight_duplicate_is_detected(self) -> None:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        other_vendor, _submission = self._insert_inflight(pan, gstin, cin, legal_name, account)
        packet = _packet()
        packet.form["pan"] = pan
        packet.form["gstin"] = gstin
        packet.form["cin"] = cin
        packet.form["account_number"] = account
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
        self.assertTrue(any(match.vendor_id == str(other_vendor) for match in packet.inflight_matches))
        self.assertTrue(
            any(
                check.check_code == "DUPLICATE_IN_PROGRESS" and check.status == "fail"
                for check in validate_packet(packet).checks
            )
        )

    def _approve_ready(self) -> tuple[uuid.UUID, uuid.UUID, str, str, str]:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        vendor_id, _user_id, submission_id = self._ids(
            pan=pan, gstin=gstin, cin=cin, legal_name=legal_name, account=account
        )
        self._insert_docs_and_extraction(
            submission_id, pan, gstin, cin, legal_name=legal_name, account=account
        )
        return vendor_id, submission_id, pan, gstin, cin

    def _assert_conflict_outcome(self, submission_id: uuid.UUID, vendor_id: uuid.UUID, field_name: str) -> None:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT decision, submitted_pan, submitted_gstin, submitted_cin, correction_fields, needs_human_review FROM submissions WHERE id = %s",
                    (submission_id,),
                )
                row = cur.fetchone()
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (vendor_id,))
                created = cur.fetchone()["n"]
                cur.execute(
                    """
                    SELECT status, severity FROM validation_checks
                    WHERE submission_id = %s AND check_code = 'DUPLICATE_CONFIRMED'
                    """,
                    (submission_id,),
                )
                check = cur.fetchone()
                cur.execute(
                    """
                    SELECT payload FROM audit_events
                    WHERE submission_id = %s AND event_type = 'decision_made'
                    """,
                    (submission_id,),
                )
                audit = cur.fetchone()
        self.assertEqual(row["decision"], "rejected")
        self.assertEqual(created, 0)
        self.assertEqual(check["status"], "fail")
        self.assertEqual(check["severity"], "reject")
        self.assertEqual(row["correction_fields"], [])
        self.assertFalse(row["needs_human_review"])
        self.assertIsNotNone(audit["payload"].get("matched_vendor_id"))
        self.assertNotIn(row["submitted_pan"], json.dumps(audit["payload"]))
        self.assertEqual(field_name in {"pan", "gstin", "cin"}, True)

    def _run_concurrent_conflict(self, field_name: str) -> None:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        first_vendor, _u1, first_id = self._ids(
            pan=pan, gstin=gstin, cin=cin, legal_name=legal_name, account=account
        )
        second_vendor, _u2, second_id = self._ids(
            pan=pan, gstin=gstin, cin=cin, legal_name=f"{legal_name} B", account=f"{(int(account) + 1) % 10**12:012d}"
        )
        self._insert_docs_and_extraction(first_id, pan, gstin, cin, legal_name=legal_name, account=account)
        self._insert_docs_and_extraction(
            second_id,
            pan,
            gstin,
            cin,
            legal_name=f"{legal_name} B",
            account=f"{(int(account) + 1) % 10**12:012d}",
        )
        results: dict[str, str] = {}

        def _run(label: str, submission_id: uuid.UUID) -> None:
            results[label] = persist_validation(submission_id).decision

        def _master_only(cur, packet):
            load_duplicate_context(cur, packet)
            packet.inflight_matches = [
                match for match in packet.inflight_matches if match.field_name == "account_number"
            ]
            packet.inflight_names = []

        threads = [
            threading.Thread(target=_run, args=("first", first_id)),
            threading.Thread(target=_run, args=("second", second_id)),
        ]
        with patch("app.validation.engine.load_duplicate_context", side_effect=_master_only):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        decisions = sorted(results.values())
        self.assertEqual(decisions, ["approved", "rejected"])
        rejected_id = first_id if results["first"] == "rejected" else second_id
        rejected_vendor = first_vendor if results["first"] == "rejected" else second_vendor
        approved_vendor = second_vendor if results["first"] == "rejected" else first_vendor
        self._assert_conflict_outcome(rejected_id, rejected_vendor, field_name)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (approved_vendor,))
                self.assertEqual(cur.fetchone()["n"], 1)
                cur.execute("SELECT pan FROM vendor_master WHERE pan = %s", (APEX_PAN,))
                self.assertEqual(cur.fetchone()["pan"], APEX_PAN)

    def test_concurrent_duplicate_pan(self) -> None:
        self._run_concurrent_conflict("pan")

    def test_concurrent_duplicate_gstin(self) -> None:
        pan, gstin, cin_a, legal_a, account_a = self._unique_identity()
        _pan_b, _gstin_b, cin_b, legal_b, account_b = self._unique_identity()
        first_vendor, _u1, first_id = self._ids(
            pan=pan, gstin=gstin, cin=cin_a, legal_name=legal_a, account=account_a
        )
        second_vendor, _u2, second_id = self._ids(
            pan=pan, gstin=gstin, cin=cin_b, legal_name=legal_b, account=account_b
        )
        self._insert_docs_and_extraction(first_id, pan, gstin, cin_a, legal_name=legal_a, account=account_a)
        self._insert_docs_and_extraction(second_id, pan, gstin, cin_b, legal_name=legal_b, account=account_b)
        results: dict[str, str] = {}

        def _run(label: str, submission_id: uuid.UUID) -> None:
            results[label] = persist_validation(submission_id).decision

        def _master_only(cur, packet):
            load_duplicate_context(cur, packet)
            packet.inflight_matches = [
                match for match in packet.inflight_matches if match.field_name == "account_number"
            ]
            packet.inflight_names = []

        threads = [
            threading.Thread(target=_run, args=("first", first_id)),
            threading.Thread(target=_run, args=("second", second_id)),
        ]
        with patch("app.validation.engine.load_duplicate_context", side_effect=_master_only):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(sorted(results.values()), ["approved", "rejected"])
        rejected_id = first_id if results["first"] == "rejected" else second_id
        rejected_vendor = first_vendor if results["first"] == "rejected" else second_vendor
        self._assert_conflict_outcome(rejected_id, rejected_vendor, "gstin")

    def test_concurrent_duplicate_cin(self) -> None:
        pan_a, gstin_a, cin, legal_a, account_a = self._unique_identity()
        pan_b, gstin_b, _cin_b, legal_b, account_b = self._unique_identity()
        first_vendor, _u1, first_id = self._ids(
            pan=pan_a, gstin=gstin_a, cin=cin, legal_name=legal_a, account=account_a
        )
        second_vendor, _u2, second_id = self._ids(
            pan=pan_b, gstin=gstin_b, cin=cin, legal_name=legal_b, account=account_b
        )
        self._insert_docs_and_extraction(first_id, pan_a, gstin_a, cin, legal_name=legal_a, account=account_a)
        self._insert_docs_and_extraction(second_id, pan_b, gstin_b, cin, legal_name=legal_b, account=account_b)
        results: dict[str, str] = {}

        def _run(label: str, submission_id: uuid.UUID) -> None:
            results[label] = persist_validation(submission_id).decision

        def _master_only(cur, packet):
            load_duplicate_context(cur, packet)
            packet.inflight_matches = [
                match for match in packet.inflight_matches if match.field_name == "account_number"
            ]
            packet.inflight_names = []

        threads = [
            threading.Thread(target=_run, args=("first", first_id)),
            threading.Thread(target=_run, args=("second", second_id)),
        ]
        with patch("app.validation.engine.load_duplicate_context", side_effect=_master_only):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(sorted(results.values()), ["approved", "rejected"])
        rejected_id = first_id if results["first"] == "rejected" else second_id
        rejected_vendor = first_vendor if results["first"] == "rejected" else second_vendor
        self._assert_conflict_outcome(rejected_id, rejected_vendor, "cin")

    def test_spaced_snapshot_persists_canonical_master_without_rewriting_snapshot(self) -> None:
        pan, gstin, cin, legal_name, account = self._unique_identity()
        spaced_pan = f"{pan[:5]} {pan[5:]}"
        vendor_id, _user_id, submission_id = self._ids(
            pan=spaced_pan, gstin=gstin, cin=cin, legal_name=legal_name, account=account
        )
        self._insert_docs_and_extraction(
            submission_id, pan, gstin, cin, legal_name=legal_name, account=account
        )
        result = persist_validation(submission_id)
        self.assertEqual(result.decision, "approved")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT submitted_pan FROM submissions WHERE id = %s", (submission_id,))
                snapshot = cur.fetchone()
                cur.execute("SELECT pan FROM vendor_master WHERE vendor_id = %s", (vendor_id,))
                master = cur.fetchone()
        self.assertEqual(snapshot["submitted_pan"], spaced_pan)
        self.assertEqual(master["pan"], pan)

    def test_format_constraint_failure_leaves_no_master_or_decision(self) -> None:
        vendor_id, submission_id, pan, _gstin, _cin = self._approve_ready()
        with patch(
            "app.validation.persistence.canonical_master_values",
            return_value={
                "legal_name": NAME,
                "pan": "BADPAN",
                "gstin": "BADGSTIN",
                "cin": "BADCIN",
                "bank_account_number": ACCOUNT,
                "ifsc": IFSC,
                "registered_address": ADDRESS,
            },
        ):
            with self.assertRaises(PersistenceConstraintError):
                persist_validation(submission_id)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT decision, submitted_pan FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (vendor_id,))
                created = cur.fetchone()["n"]
        self.assertIsNone(row["decision"])
        self.assertEqual(row["submitted_pan"], pan)
        self.assertEqual(created, 0)

    def test_same_vendor_unique_conflict_is_not_recorded_as_pan_duplicate(self) -> None:
        vendor_id, first_id, pan, gstin, cin = self._approve_ready()
        first = persist_validation(first_id)
        self.assertEqual(first.decision, "approved")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT pan, gstin, cin, source_submission_id FROM vendor_master WHERE vendor_id = %s",
                    (vendor_id,),
                )
                master_before = cur.fetchone()
                cur.execute("SELECT submitted_by FROM submissions WHERE id = %s", (first_id,))
                user_id = cur.fetchone()["submitted_by"]
        second_id = uuid.uuid4()
        legal_name = f"Same Vendor {uuid.uuid4().hex[:8].upper()} Private Limited"
        form = _form(pan=pan, gstin=gstin, cin=cin, legal_name=legal_name, account_holder_name=legal_name)
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, previous_submission_id, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by
                    )
                    VALUES (%s, %s, 2, %s, 'processing', 'validating', %s::jsonb, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        second_id,
                        vendor_id,
                        first_id,
                        json.dumps(form),
                        legal_name,
                        pan,
                        gstin,
                        cin,
                        ACCOUNT,
                        user_id,
                    ),
                )
            conn.commit()
        self._insert_docs_and_extraction(second_id, pan, gstin, cin, legal_name=legal_name, account=ACCOUNT)
        result = persist_unique_conflict(second_id, 1)
        self.assertEqual(result.decision, "rejected")
        self.assertTrue(any(check.check_code == "VENDOR_ALREADY_APPROVED" and check.status == "fail" for check in result.checks))
        self.assertFalse(any(check.check_code == "DUPLICATE_CONFIRMED" and check.status == "fail" for check in result.checks))
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT decision, vendor_message FROM submissions WHERE id = %s", (second_id,))
                row = cur.fetchone()
                cur.execute(
                    "SELECT pan, gstin, cin, source_submission_id FROM vendor_master WHERE vendor_id = %s",
                    (vendor_id,),
                )
                master_after = cur.fetchone()
                cur.execute(
                    """
                    SELECT status FROM validation_checks
                    WHERE submission_id = %s AND check_code = 'DUPLICATE_CONFIRMED'
                    """,
                    (second_id,),
                )
                duplicate = cur.fetchone()
                cur.execute("SELECT status FROM submissions WHERE id = %s", (first_id,))
                first_status = cur.fetchone()["status"]
        self.assertEqual(row["decision"], "rejected")
        self.assertIn("already approved", row["vendor_message"].lower())
        self.assertEqual(master_after, master_before)
        self.assertEqual(str(master_after["source_submission_id"]), str(first_id))
        self.assertNotEqual(duplicate["status"], "fail")
        self.assertEqual(first_status, "approved")

    def test_other_vendor_unique_conflict_still_records_duplicate(self) -> None:
        first_vendor, first_id, pan, gstin, cin = self._approve_ready()
        self.assertEqual(persist_validation(first_id).decision, "approved")
        second_vendor, _user_id, second_id = self._ids(
            pan=pan,
            gstin=gstin,
            cin=cin,
            legal_name=f"{NAME} Other",
            account="123456789099",
        )
        self._insert_docs_and_extraction(
            second_id, pan, gstin, cin, legal_name=f"{NAME} Other", account="123456789099"
        )
        result = persist_unique_conflict(second_id, 1)
        self.assertEqual(result.decision, "rejected")
        self._assert_conflict_outcome(second_id, second_vendor, "pan")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (first_vendor,))
                self.assertEqual(cur.fetchone()["n"], 1)
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (second_vendor,))
                self.assertEqual(cur.fetchone()["n"], 0)

    def test_apex_duplicate_audit_includes_matched_vendor(self) -> None:
        seed = uuid.uuid4()
        account = f"{seed.int % 10**12:012d}"
        legal_name = f"Apex Audit {seed.hex[:8].upper()} Private Limited"
        vendor_id, _user_id, submission_id = self._ids(
            pan=APEX_PAN,
            gstin=APEX_GSTIN,
            cin=APEX_CIN,
            legal_name=legal_name,
            account=account,
        )
        self._insert_docs_and_extraction(
            submission_id,
            APEX_PAN,
            APEX_GSTIN,
            APEX_CIN,
            legal_name=legal_name,
            account=account,
        )
        persist_validation(submission_id)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT vendor_id FROM vendor_master WHERE pan = %s", (APEX_PAN,))
                apex_vendor = str(cur.fetchone()["vendor_id"])
                cur.execute(
                    "SELECT payload FROM audit_events WHERE submission_id = %s AND event_type = 'decision_made'",
                    (submission_id,),
                )
                payload = cur.fetchone()["payload"]
                cur.execute("SELECT correction_fields, needs_human_review FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
        self.assertEqual(payload["matched_vendor_id"], apex_vendor)
        self.assertNotEqual(payload["matched_vendor_id"], str(vendor_id))
        self.assertNotIn(APEX_PAN, json.dumps(payload))
        self.assertEqual(row["correction_fields"], [])
        self.assertFalse(row["needs_human_review"])


class GuestDuplicateIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for guest duplicate tests")

    def _identity(self) -> tuple[str, str, str, str, str]:
        seed = uuid.uuid4()
        pan = f"GACCT{seed.int % 10000:04d}C"
        return (
            pan,
            _gstin_for(pan),
            f"U25190MH2018PTC{seed.int % 1000000:06d}",
            f"Guest Demo {seed.hex[:8].upper()} Private Limited",
            f"{seed.int % 10**12:012d}",
        )

    def _insert_vendor_user(self, *, guest: bool) -> tuple[uuid.UUID, uuid.UUID]:
        vendor_id = uuid.uuid4()
        user_id = uuid.uuid4()
        email = f"guest.{user_id.hex}@demo.guest" if guest else f"real.{user_id.hex}@test.local"
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO vendors (id) VALUES (%s)", (vendor_id,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    """,
                    (user_id, email, hash_password("GuestDupTest#2026"), vendor_id),
                )
            conn.commit()
        return vendor_id, user_id

    def _insert_submission(
        self,
        vendor_id: uuid.UUID,
        user_id: uuid.UUID,
        pan: str,
        gstin: str,
        cin: str,
        legal_name: str,
        account: str,
        status: str = "processing",
    ) -> uuid.UUID:
        submission_id = uuid.uuid4()
        form = _form(
            pan=pan,
            gstin=gstin,
            cin=cin,
            legal_name=legal_name,
            account_holder_name=legal_name,
            account_number=account,
        )
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by
                    )
                    VALUES (%s, %s, 1, %s, 'validating', %s::jsonb, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        submission_id,
                        vendor_id,
                        status,
                        json.dumps(form),
                        legal_name,
                        pan,
                        gstin,
                        cin,
                        account,
                        user_id,
                    ),
                )
            conn.commit()
        return submission_id

    def _insert_docs_and_extraction(
        self,
        submission_id: uuid.UUID,
        pan: str,
        gstin: str,
        cin: str,
        legal_name: str,
        account: str,
    ) -> None:
        ValidationPersistenceTests._insert_docs_and_extraction(
            self, submission_id, pan, gstin, cin, legal_name=legal_name, account=account
        )

    def test_same_demo_package_works_across_two_guest_sessions(self) -> None:
        pan, gstin, cin, legal_name, account = self._identity()
        first_vendor, first_user = self._insert_vendor_user(guest=True)
        first_submission = self._insert_submission(
            first_vendor, first_user, pan, gstin, cin, legal_name, account
        )
        self._insert_docs_and_extraction(first_submission, pan, gstin, cin, legal_name, account)
        first = persist_validation(first_submission)
        self.assertEqual(first.decision, "approved")
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO vendor_master (
                        vendor_id, legal_name, pan, gstin, cin, bank_account_number,
                        ifsc, registered_address, source_submission_id, approved_by
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'admin')
                    """,
                    (first_vendor, legal_name, pan, gstin, cin, account, IFSC, ADDRESS, first_submission),
                )
            conn.commit()

        second_vendor, second_user = self._insert_vendor_user(guest=True)
        second_submission = self._insert_submission(
            second_vendor, second_user, pan, gstin, cin, legal_name, account
        )
        self._insert_docs_and_extraction(second_submission, pan, gstin, cin, legal_name, account)
        packet = ValidationPacket(
            vendor_id=second_vendor,
            submission_id=second_submission,
            attempt=1,
            form=_form(
                pan=pan,
                gstin=gstin,
                cin=cin,
                legal_name=legal_name,
                account_holder_name=legal_name,
                account_number=account,
            ),
            documents=["pan_card", "gst_certificate", "incorporation_certificate", "bank_proof"],
            extractions={},
        )
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (first_vendor,))
                leftover = cur.fetchone()["n"]
        self.assertEqual(leftover, 1)
        self.assertFalse(any(match.field_name in {"pan", "gstin", "cin"} for match in packet.master_matches))
        second = persist_validation(second_submission)
        self.assertNotEqual(second.decision, "rejected")
        self.assertFalse(
            any(check.check_code == "DUPLICATE_CONFIRMED" and check.status == "fail" for check in second.checks)
        )
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT COUNT(*) AS n FROM vendor_master WHERE vendor_id = %s", (second_vendor,))
                created = cur.fetchone()["n"]
        self.assertEqual(created, 0)

    def test_guest_submission_still_detects_real_vendor_duplicate(self) -> None:
        guest_vendor, guest_user = self._insert_vendor_user(guest=True)
        submission_id = self._insert_submission(
            guest_vendor, guest_user, APEX_PAN, APEX_GSTIN, APEX_CIN, NAME, ACCOUNT
        )
        packet = ValidationPacket(
            vendor_id=guest_vendor,
            submission_id=submission_id,
            attempt=1,
            form=_form(pan=APEX_PAN, gstin=APEX_GSTIN, cin=APEX_CIN),
            documents=["pan_card", "gst_certificate", "incorporation_certificate", "bank_proof"],
            extractions={},
        )
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
        self.assertTrue(any(match.field_name == "pan" for match in packet.master_matches))
        self._insert_docs_and_extraction(
            submission_id, APEX_PAN, APEX_GSTIN, APEX_CIN, legal_name=NAME, account=ACCOUNT
        )
        result = persist_validation(submission_id)
        self.assertEqual(result.decision, "rejected")
        self.assertTrue(
            any(check.check_code == "DUPLICATE_CONFIRMED" and check.status == "fail" for check in result.checks)
        )

    def test_real_vendor_duplicate_checks_remain_unchanged(self) -> None:
        pan, gstin, cin, legal_name, account = self._identity()
        first_vendor, first_user = self._insert_vendor_user(guest=False)
        first_submission = self._insert_submission(
            first_vendor, first_user, pan, gstin, cin, legal_name, account
        )
        self._insert_docs_and_extraction(first_submission, pan, gstin, cin, legal_name, account)
        self.assertEqual(persist_validation(first_submission).decision, "approved")

        second_vendor, second_user = self._insert_vendor_user(guest=False)
        second_submission = self._insert_submission(
            second_vendor,
            second_user,
            pan,
            gstin,
            cin,
            f"{legal_name} Other",
            f"{(int(account) + 1) % 10**12:012d}",
        )
        packet = ValidationPacket(
            vendor_id=second_vendor,
            submission_id=second_submission,
            attempt=1,
            form=_form(pan=pan, gstin=gstin, cin=cin, legal_name=f"{legal_name} Other"),
            documents=["pan_card", "gst_certificate", "incorporation_certificate", "bank_proof"],
            extractions={},
        )
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                load_duplicate_context(cur, packet)
                cur.execute("SELECT pan FROM vendor_master WHERE vendor_id = %s", (first_vendor,))
                master = cur.fetchone()
        self.assertEqual(master["pan"], pan)
        self.assertTrue(any(match.field_name == "pan" for match in packet.master_matches))
        self._insert_docs_and_extraction(
            second_submission,
            pan,
            gstin,
            cin,
            legal_name=f"{legal_name} Other",
            account=f"{(int(account) + 1) % 10**12:012d}",
        )
        result = persist_validation(second_submission)
        self.assertEqual(result.decision, "rejected")
        self.assertTrue(
            any(check.check_code == "DUPLICATE_CONFIRMED" and check.status == "fail" for check in result.checks)
        )


if __name__ == "__main__":
    unittest.main()

