"""Duplicate detection against vendor_master and in-flight submissions."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.guest import is_demo_reviewer, vendor_is_guest
from app.validation.formats import account_digits, normalize_identifier
from app.validation.models import CheckResult, DuplicateMatch, ValidationPacket
from app.validation.names import compare_names

IN_FLIGHT_STATUSES = ("queued", "processing", "pending")


def _check(
    code: str,
    status: str,
    severity: str,
    message: str,
    **kwargs: Any,
) -> CheckResult:
    return CheckResult(
        check_code=code,
        category="duplicate",
        status=status,
        severity=severity,
        message=message,
        **kwargs,
    )


def evaluate_duplicates(packet: ValidationPacket) -> list[CheckResult]:
    checks: list[CheckResult] = []
    master_keys = [
        match for match in packet.master_matches if match.field_name in {"pan", "gstin", "cin"}
    ]
    inflight_keys = [
        match for match in packet.inflight_matches if match.field_name in {"pan", "gstin", "cin"}
    ]
    if master_keys:
        fields = ", ".join(sorted({match.field_name.upper() for match in master_keys}))
        checks.append(
            _check(
                "DUPLICATE_CONFIRMED",
                "fail",
                "reject",
                f"Confirmed duplicate {fields} against an approved vendor.",
                field_name=master_keys[0].field_name,
                source_a="form",
                source_b="vendor_master",
                value_a=master_keys[0].value,
                value_b=master_keys[0].value,
                match_result="exact",
            )
        )
    else:
        checks.append(
            _check("DUPLICATE_CONFIRMED", "pass", "reject", "No approved PAN, GSTIN, or CIN duplicate.")
        )

    if inflight_keys:
        fields = ", ".join(sorted({match.field_name.upper() for match in inflight_keys}))
        checks.append(
            _check(
                "DUPLICATE_IN_PROGRESS",
                "fail",
                "pending",
                f"Same {fields} is already in another vendor's in-flight submission.",
                field_name=inflight_keys[0].field_name,
                match_result="exact",
            )
        )
    else:
        checks.append(
            _check("DUPLICATE_IN_PROGRESS", "pass", "pending", "No in-flight PAN, GSTIN, or CIN duplicate.")
        )

    bank_matches = [
        match
        for match in packet.master_matches + packet.inflight_matches
        if match.field_name == "account_number"
    ]
    if bank_matches:
        checks.append(
            _check(
                "DUPLICATE_BANK_ACCOUNT_REVIEW",
                "needs_review",
                "pending",
                "The full bank account matches another vendor. This is a review signal, not an automatic rejection.",
                field_name="account_number",
                match_result="exact",
            )
        )
    else:
        checks.append(
            _check(
                "DUPLICATE_BANK_ACCOUNT_REVIEW",
                "pass",
                "pending",
                "No shared full bank account was found.",
            )
        )

    form_name = str(packet.form.get("legal_name") or "")
    possible = False
    compared = ""
    if not master_keys:
        for vendor_id, legal_name in packet.master_names:
            match = compare_names(form_name, legal_name)
            if match.similarity >= 0.92:
                possible = True
                compared = legal_name
                break
        if not possible:
            for _vendor_id, _submission_id, legal_name in packet.inflight_names:
                match = compare_names(form_name, legal_name)
                if match.similarity >= 0.92:
                    possible = True
                    compared = legal_name
                    break
    if possible:
        checks.append(
            _check(
                "DUPLICATE_POSSIBLE",
                "needs_review",
                "pending",
                "Legal name is similar to another vendor without a strong-key match.",
                field_name="legal_name",
                source_a="form",
                source_b="other_vendor",
                value_a=form_name,
                value_b=compared,
                match_result="minor_variation",
            )
        )
    else:
        checks.append(
            _check("DUPLICATE_POSSIBLE", "pass", "pending", "No name-only duplicate signal.")
        )
    return checks


def _row_value(row: Any, key: str, index: int) -> Any:
    if isinstance(row, dict):
        return row[key]
    return row[index]


def _optional_row_value(row: Any, key: str, index: int) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    if isinstance(row, (list, tuple)) and len(row) > index:
        return row[index]
    return None


def _other_vendor_is_guest(row: Any, vendor_id: str, email_index: int, role_index: int) -> bool:
    return is_demo_reviewer(
        _optional_row_value(row, "email", email_index),
        _optional_row_value(row, "role", role_index),
        vendor_id,
    )


def load_duplicate_context(cur: Any, packet: ValidationPacket) -> None:
    vendor_id = str(packet.vendor_id)
    current_guest = vendor_is_guest(cur, vendor_id)
    pan = normalize_identifier(str(packet.form.get("pan") or ""))
    gstin = normalize_identifier(str(packet.form.get("gstin") or ""))
    cin = normalize_identifier(str(packet.form.get("cin") or ""))
    account = account_digits(str(packet.form.get("account_number") or packet.form.get("bank_account_number") or ""))
    cur.execute(
        """
        SELECT vm.vendor_id, vm.legal_name, vm.pan, vm.gstin, vm.cin, vm.bank_account_number,
               u.email, u.role
        FROM vendor_master vm
        LEFT JOIN users u ON u.vendor_id = vm.vendor_id
        WHERE vm.vendor_id <> %s
        """,
        (vendor_id,),
    )
    for row in cur.fetchall():
        master_vendor = str(_row_value(row, "vendor_id", 0))
        if current_guest and _other_vendor_is_guest(row, master_vendor, 6, 7):
            continue
        packet.master_names.append((master_vendor, _row_value(row, "legal_name", 1)))
        mapping = {
            "pan": (pan, normalize_identifier(_row_value(row, "pan", 2))),
            "gstin": (gstin, normalize_identifier(_row_value(row, "gstin", 3))),
            "cin": (cin, normalize_identifier(_row_value(row, "cin", 4))),
            "account_number": (account, account_digits(_row_value(row, "bank_account_number", 5))),
        }
        for field_name, (left, right) in mapping.items():
            if left and right and left == right:
                packet.master_matches.append(
                    DuplicateMatch("master", master_vendor, None, field_name, left)
                )

    cur.execute(
        """
        SELECT s.vendor_id, s.id, s.submitted_legal_name, s.submitted_pan, s.submitted_gstin,
               s.submitted_cin, s.submitted_account_number, u.email, u.role
        FROM submissions s
        LEFT JOIN users u ON u.vendor_id = s.vendor_id
        WHERE s.vendor_id <> %s
          AND s.status = ANY(%s)
        """,
        (vendor_id, list(IN_FLIGHT_STATUSES)),
    )
    for row in cur.fetchall():
        other_vendor = str(_row_value(row, "vendor_id", 0))
        if current_guest and _other_vendor_is_guest(row, other_vendor, 7, 8):
            continue
        submission_id = str(_row_value(row, "id", 1))
        packet.inflight_names.append((other_vendor, submission_id, _row_value(row, "submitted_legal_name", 2)))
        mapping = {
            "pan": (pan, normalize_identifier(_row_value(row, "submitted_pan", 3))),
            "gstin": (gstin, normalize_identifier(_row_value(row, "submitted_gstin", 4))),
            "cin": (cin, normalize_identifier(_row_value(row, "submitted_cin", 5))),
            "account_number": (account, account_digits(_row_value(row, "submitted_account_number", 6))),
        }
        for field_name, (left, right) in mapping.items():
            if left and right and left == right:
                packet.inflight_matches.append(
                    DuplicateMatch("inflight", other_vendor, submission_id, field_name, left)
                )


def as_uuid(value: UUID | str) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))
