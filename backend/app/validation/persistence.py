"""Persist validation checks, decisions, audit events, and approved master rows."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from psycopg.errors import CheckViolation, UniqueViolation
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.db import get_connection
from app.guest import vendor_is_guest
from app.services.audit import hash_identifier, mask_account, mask_identifier, write_audit_event
from app.services.jobs import lock_owned_job
from app.validation.decision import decide
from app.validation.engine import packet_from_submission, validate_packet
from app.validation.formats import account_digits, normalize_identifier
from app.validation.models import CheckResult, DecisionResult, DuplicateMatch, ValidationPacket
from app.validation.names import compare_names


class PersistenceConstraintError(Exception):
    """Raised when an approved master insert fails a database check constraint."""


def _insert_checks(cur: Any, submission_id: UUID | str, attempt: int, checks: list[CheckResult]) -> None:
    for check in checks:
        cur.execute(
            """
            INSERT INTO validation_checks (
                submission_id, attempt, check_code, category, status, severity, field_name,
                source_a, source_b, value_a, value_b, normalized_a, normalized_b, match_result, message
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (submission_id, attempt, check_code) DO NOTHING
            """,
            (
                str(submission_id),
                attempt,
                check.check_code,
                check.category,
                check.status,
                check.severity,
                check.field_name,
                check.source_a,
                check.source_b,
                check.value_a,
                check.value_b,
                check.normalized_a,
                check.normalized_b,
                check.match_result,
                check.message,
            ),
        )


def canonical_master_values(submission: dict[str, Any]) -> dict[str, str]:
    form = submission.get("form_payload") or {}
    pan = normalize_identifier(submission.get("submitted_pan"))
    gstin = normalize_identifier(submission.get("submitted_gstin"))
    cin = normalize_identifier(submission.get("submitted_cin"))
    ifsc = normalize_identifier(str(form.get("ifsc") or ""))
    account = account_digits(submission.get("submitted_account_number"))
    if not pan or not gstin or not cin or not ifsc or not account:
        raise PersistenceConstraintError("Approved master identifiers could not be normalized.")
    return {
        "legal_name": str(submission.get("submitted_legal_name") or ""),
        "pan": pan,
        "gstin": gstin,
        "cin": cin,
        "bank_account_number": account,
        "ifsc": ifsc,
        "registered_address": str(form.get("registered_address") or ""),
    }


def duplicate_vendor_id(packet: ValidationPacket, result: DecisionResult) -> str | None:
    active = {
        check.check_code
        for check in result.checks
        if check.status in {"fail", "needs_review"}
    }
    if "DUPLICATE_CONFIRMED" in active:
        for match in packet.master_matches:
            if match.field_name in {"pan", "gstin", "cin"}:
                return str(match.vendor_id)
    if "DUPLICATE_IN_PROGRESS" in active:
        for match in packet.inflight_matches:
            if match.field_name in {"pan", "gstin", "cin"}:
                return str(match.vendor_id)
    if "DUPLICATE_BANK_ACCOUNT_REVIEW" in active:
        for match in packet.master_matches + packet.inflight_matches:
            if match.field_name == "account_number":
                return str(match.vendor_id)
    if "DUPLICATE_POSSIBLE" in active:
        form_name = str(packet.form.get("legal_name") or "")
        for vendor_id, legal_name in packet.master_names:
            if compare_names(form_name, legal_name).similarity >= 0.92:
                return str(vendor_id)
        for vendor_id, _submission_id, legal_name in packet.inflight_names:
            if compare_names(form_name, legal_name).similarity >= 0.92:
                return str(vendor_id)
    return None


def mark_already_approved(result: DecisionResult) -> DecisionResult:
    checks = list(result.checks)
    checks.append(
        CheckResult(
            check_code="VENDOR_ALREADY_APPROVED",
            category="duplicate",
            status="fail",
            severity="reject",
            message="This vendor is already approved. The existing approved record was not changed.",
        )
    )
    decided = decide(checks)
    decided.checks = checks
    return decided


def mark_duplicate_confirmed(result: DecisionResult, field_name: str, matched_value: str) -> DecisionResult:
    checks: list[CheckResult] = []
    replaced = False
    for check in result.checks:
        if check.check_code == "DUPLICATE_CONFIRMED":
            checks.append(
                CheckResult(
                    check_code="DUPLICATE_CONFIRMED",
                    category="duplicate",
                    status="fail",
                    severity="reject",
                    message=f"Confirmed duplicate {field_name.upper()} against an approved vendor.",
                    field_name=field_name,
                    source_a="form",
                    source_b="vendor_master",
                    value_a=matched_value,
                    value_b=matched_value,
                    match_result="exact",
                )
            )
            replaced = True
        else:
            checks.append(check)
    if not replaced:
        checks.append(
            CheckResult(
                check_code="DUPLICATE_CONFIRMED",
                category="duplicate",
                status="fail",
                severity="reject",
                message=f"Confirmed duplicate {field_name.upper()} against an approved vendor.",
                field_name=field_name,
                source_a="form",
                source_b="vendor_master",
                match_result="exact",
            )
        )
    decided = decide(checks)
    decided.checks = checks
    return decided


def existing_master_conflict(cur: Any, vendor_id: Any, values: dict[str, str]) -> tuple[str, str, str] | None:
    cur.execute(
        """
        SELECT vendor_id, pan, gstin, cin
        FROM vendor_master
        WHERE vendor_id <> %s
          AND (pan = %s OR gstin = %s OR cin = %s)
        FOR UPDATE
        """,
        (str(vendor_id), values["pan"], values["gstin"], values["cin"]),
    )
    row = cur.fetchone()
    if not row:
        return None
    if vendor_is_guest(cur, vendor_id) and vendor_is_guest(cur, row["vendor_id"]):
        return None
    if row["pan"] == values["pan"]:
        return str(row["vendor_id"]), "pan", values["pan"]
    if row["gstin"] == values["gstin"]:
        return str(row["vendor_id"]), "gstin", values["gstin"]
    return str(row["vendor_id"]), "cin", values["cin"]


def persist_validation(
    submission_id: UUID | str,
    attempt: int | None = None,
    *,
    apply_decision: bool = True,
    job_id: UUID | str | None = None,
    worker_id: str | None = None,
) -> DecisionResult:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if job_id is not None and worker_id is not None:
                lock_owned_job(cur, job_id, worker_id)
            cur.execute("SELECT * FROM submissions WHERE id = %s FOR UPDATE", (str(submission_id),))
            submission = cur.fetchone()
            if submission is None:
                raise ValueError("Submission was not found")
            cur.execute("SELECT id FROM vendors WHERE id = %s FOR UPDATE", (submission["vendor_id"],))
            current_attempt = attempt or submission["current_attempt"]
            packet = packet_from_submission(submission_id, current_attempt)
            result = validate_packet(packet)
            if apply_decision and submission["decision"] is not None:
                _insert_checks(cur, submission["id"], current_attempt, result.checks)
                conn.commit()
                return result
            if apply_decision and result.decision == "approved":
                values = canonical_master_values(submission)
                conflict = existing_master_conflict(cur, submission["vendor_id"], values)
                if conflict:
                    matched_vendor, field_name, matched_value = conflict
                    result = mark_duplicate_confirmed(result, field_name, matched_value)
                    packet.master_matches.append(
                        DuplicateMatch("master", matched_vendor, None, field_name, matched_value)
                    )
                else:
                    cur.execute(
                        "SELECT vendor_id FROM vendor_master WHERE vendor_id = %s FOR UPDATE",
                        (submission["vendor_id"],),
                    )
                    if cur.fetchone() is not None:
                        result = mark_already_approved(result)
                    elif vendor_is_guest(cur, submission["vendor_id"]):
                        pass
                    else:
                        try:
                            cur.execute(
                                """
                                INSERT INTO vendor_master (
                                    vendor_id, legal_name, pan, gstin, cin, bank_account_number,
                                    ifsc, registered_address, source_submission_id, approved_by
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'engine')
                                """,
                                (
                                    submission["vendor_id"],
                                    values["legal_name"],
                                    values["pan"],
                                    values["gstin"],
                                    values["cin"],
                                    values["bank_account_number"],
                                    values["ifsc"],
                                    values["registered_address"],
                                    submission["id"],
                                ),
                            )
                        except UniqueViolation:
                            conn.rollback()
                            return persist_unique_conflict(
                                submission_id,
                                current_attempt,
                                job_id=job_id,
                                worker_id=worker_id,
                            )
                        except CheckViolation as exc:
                            conn.rollback()
                            raise PersistenceConstraintError(
                                "Approved master insert failed a database format constraint."
                            ) from exc
            _insert_checks(cur, submission["id"], current_attempt, result.checks)
            if apply_decision:
                _write_decision(
                    cur,
                    submission,
                    current_attempt,
                    result,
                    result.decision,
                    duplicate_vendor_id(packet, result),
                )
        conn.commit()
    return result


def persist_unique_conflict(
    submission_id: UUID | str,
    attempt: int,
    *,
    job_id: UUID | str | None = None,
    worker_id: str | None = None,
) -> DecisionResult:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if job_id is not None and worker_id is not None:
                lock_owned_job(cur, job_id, worker_id)
            cur.execute("SELECT * FROM submissions WHERE id = %s FOR UPDATE", (str(submission_id),))
            submission = cur.fetchone()
            if submission is None:
                raise ValueError("Submission was not found")
            cur.execute("SELECT id FROM vendors WHERE id = %s FOR UPDATE", (submission["vendor_id"],))
            packet = packet_from_submission(submission_id, attempt)
            result = validate_packet(packet)
            if submission["decision"] is not None:
                conn.commit()
                return result
            values = canonical_master_values(submission)
            conflict = existing_master_conflict(cur, submission["vendor_id"], values)
            cur.execute(
                "SELECT vendor_id FROM vendor_master WHERE vendor_id = %s",
                (submission["vendor_id"],),
            )
            same_vendor_master = cur.fetchone() is not None
            confirmed = any(
                check.check_code == "DUPLICATE_CONFIRMED" and check.status == "fail"
                for check in result.checks
            )
            matched_vendor = None
            if conflict:
                if not confirmed:
                    result = mark_duplicate_confirmed(result, conflict[1], conflict[2])
                    packet.master_matches.append(
                        DuplicateMatch("master", conflict[0], None, conflict[1], conflict[2])
                    )
                matched_vendor = conflict[0]
            elif same_vendor_master:
                result = mark_already_approved(result)
            elif not confirmed:
                result = mark_already_approved(result)
                result.explanation = (
                    "Rejected because the approved vendor record could not be written and no other-vendor duplicate was found."
                )
                result.vendor_message = (
                    "Onboarding cannot continue on this packet because the approved vendor record could not be written."
                )
            else:
                matched_vendor = duplicate_vendor_id(packet, result)
            _insert_checks(cur, submission["id"], attempt, result.checks)
            _write_decision(cur, submission, attempt, result, "rejected", matched_vendor)
        conn.commit()
    return result


def _write_decision(
    cur: Any,
    submission: dict[str, Any],
    attempt: int,
    result: DecisionResult,
    decision: str,
    matched_vendor_id: str | None = None,
) -> None:
    cur.execute(
        """
        UPDATE submissions
        SET status = %s,
            processing_stage = 'completed',
            decision = %s,
            decision_source = 'engine',
            needs_human_review = %s,
            explanation = %s,
            vendor_message = %s,
            correction_fields = %s,
            decided_at = now()
        WHERE id = %s
        """,
        (
            decision,
            decision,
            result.needs_human_review,
            result.explanation,
            result.vendor_message,
            Jsonb(result.correction_fields),
            submission["id"],
        ),
    )
    cur.execute(
        """
        UPDATE vendors
        SET current_status = %s, current_submission_id = %s, updated_at = now()
        WHERE id = %s
        """,
        (decision, submission["id"], submission["vendor_id"]),
    )
    payload = {
        "decision": decision,
        "attempt": attempt,
        "pan": mask_identifier(submission["submitted_pan"]),
        "gstin": mask_identifier(submission["submitted_gstin"]),
        "cin": mask_identifier(submission["submitted_cin"]),
        "account": mask_account(submission["submitted_account_number"]),
        "pan_hash": hash_identifier(submission["submitted_pan"]),
    }
    if matched_vendor_id:
        payload["matched_vendor_id"] = matched_vendor_id
    write_audit_event(
        cur,
        vendor_id=submission["vendor_id"],
        submission_id=submission["id"],
        event_type="decision_made",
        actor_type="system",
        actor_id=None,
        payload=payload,
        dedupe_key=f"{submission['id']}:{attempt}:decision_made",
    )
