"""Deterministic submission decision. Groq is not consulted."""

from __future__ import annotations

from app.validation.models import CheckResult, DecisionResult

REVIEW_CODES = {
    "DUPLICATE_POSSIBLE",
    "DUPLICATE_BANK_ACCOUNT_REVIEW",
    "BANK_ACCOUNT_MASKED_MATCH",
}


def _correction(check: CheckResult) -> dict[str, str] | None:
    if check.status == "pass" or check.severity == "info":
        return None
    field = check.field_name or check.check_code.lower()
    action = "Review the submitted packet and resubmit corrected documents or form values"
    if check.check_code.startswith("DOCUMENT_") or check.category == "extraction":
        action = "Upload a clear copy of the required document"
    elif check.category == "format":
        action = "Correct the form value or upload a matching document"
    elif check.category == "duplicate":
        action = "This packet cannot continue until the duplicate signal is resolved"
    return {"field": field, "reason": check.message, "action": action}


def needs_human_review(checks: list[CheckResult], decision: str) -> bool:
    if decision == "approved":
        return False
    for check in checks:
        if check.status == "pass":
            continue
        if check.check_code.startswith("NAME_") and check.status == "needs_review":
            return True
        if check.check_code in REVIEW_CODES and check.status in {"needs_review", "fail"}:
            if check.check_code == "BANK_ACCOUNT_MASKED_MATCH" and check.status != "needs_review":
                continue
            return True
        if check.check_code == "EXTRACTION_LOW_CONFIDENCE" and check.status == "fail":
            return True
    return False


def decide(checks: list[CheckResult]) -> DecisionResult:
    reject = [
        check
        for check in checks
        if check.status == "fail" and check.severity == "reject"
    ]
    pending = [
        check
        for check in checks
        if check.status in {"fail", "needs_review"} and check.severity == "pending"
    ]
    if reject:
        decision = "rejected"
    elif pending or any(check.status == "needs_review" for check in checks):
        decision = "pending"
    elif all(check.status in {"pass", "skipped"} or check.severity == "info" for check in checks):
        required_pending = [
            check
            for check in checks
            if check.severity == "pending" and check.status not in {"pass", "skipped"}
        ]
        decision = "approved" if not required_pending else "pending"
    else:
        decision = "pending"

    if decision == "approved" and any(
        (
            check.check_code == "BANK_ACCOUNT_MASKED_MATCH"
            and check.status in {"needs_review", "fail"}
        )
        or check.status == "needs_review"
        for check in checks
    ):
        decision = "pending"

    corrections = [item for item in (_correction(check) for check in checks) if item]
    review = needs_human_review(checks, decision)
    if decision == "approved":
        explanation = "All required validation checks passed."
        vendor_message = "Your vendor onboarding packet was approved. No action is required."
        corrections = []
        review = False
    elif decision == "rejected":
        reasons = "; ".join(check.message for check in reject)
        explanation = f"Rejected because of confident identity or duplicate failures: {reasons}"
        vendor_message = (
            "Onboarding cannot continue on this packet. "
            + " ".join(check.message for check in reject)
        )
        corrections = []
    else:
        reasons = "; ".join(
            check.message
            for check in checks
            if check.status in {"fail", "needs_review"} and check.severity != "info"
        )
        explanation = f"Pending review or correction: {reasons}" if reasons else "Pending manual review."
        numbered = [
            f"{index}. {item['action']}: {item['reason']}"
            for index, item in enumerate(corrections, start=1)
        ]
        vendor_message = "Please correct the following items and resubmit:\n" + "\n".join(numbered)

    return DecisionResult(
        decision=decision,
        needs_human_review=review,
        explanation=explanation,
        vendor_message=vendor_message,
        correction_fields=corrections,
        checks=checks,
    )
