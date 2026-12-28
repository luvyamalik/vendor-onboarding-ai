"""Cross-document identifier, name, bank, and address checks."""

from __future__ import annotations

from typing import Any

from app.services.extraction import gst_pan_required
from app.validation.banking import accounts_match_full, masked_last_four_match
from app.validation.formats import (
    gstin_checksum_valid,
    gstin_embedded_pan,
    gstin_format_valid,
    is_masked_account,
    normalize_identifier,
    pan_format_valid,
    cin_format_valid,
)
from app.validation.models import (
    CheckResult,
    DocumentExtraction,
    ExtractedField,
    ValidationPacket,
)
from app.validation.names import compare_names, normalize_name

CONFIDENT = 0.80


def _check(
    code: str,
    category: str,
    status: str,
    severity: str,
    message: str,
    **kwargs: Any,
) -> CheckResult:
    return CheckResult(
        check_code=code,
        category=category,
        status=status,
        severity=severity,
        message=message,
        **kwargs,
    )


def _form_value(packet: ValidationPacket, name: str) -> str:
    if name == "account_number":
        return str(packet.form.get("account_number") or packet.form.get("bank_account_number") or "").strip()
    return str(packet.form.get(name) or "").strip()


def _field(extraction: DocumentExtraction | None, name: str) -> ExtractedField | None:
    if extraction is None:
        return None
    return extraction.fields.get(name)


def _field_value(extraction: DocumentExtraction | None, name: str) -> str | None:
    item = _field(extraction, name)
    if item is None:
        return None
    return item.normalized_value or item.value


def _confident(extraction: DocumentExtraction | None, name: str) -> bool:
    if extraction is None or extraction.status != "success":
        return False
    item = _field(extraction, name)
    if item is None or not (item.normalized_value or item.value):
        return False
    if item.combined_confidence < CONFIDENT:
        return False
    return bool(item.ocr_supported or item.vision_supported)


def _extraction_ok(extraction: DocumentExtraction | None) -> bool:
    return extraction is not None and extraction.status == "success"


def _form_identifier_ready(field_name: str, value: str) -> bool:
    normalized = normalize_identifier(value)
    if field_name == "pan":
        return pan_format_valid(normalized)
    if field_name == "gstin":
        return bool(normalized and gstin_format_valid(normalized) and gstin_checksum_valid(normalized))
    if field_name == "cin":
        return cin_format_valid(normalized)
    return True


def _identifier_cross_check(
    *,
    code: str,
    field_name: str,
    form_value: str,
    extracted: str | None,
    extraction: DocumentExtraction | None,
    source_b: str,
) -> CheckResult:
    form_norm = normalize_identifier(form_value)
    extracted_norm = normalize_identifier(extracted)
    if not _extraction_ok(extraction) or not extracted_norm:
        return _check(
            code,
            "cross_check",
            "skipped",
            "pending",
            f"{code} skipped because extraction evidence is insufficient.",
            field_name=field_name,
            source_a="form",
            source_b=source_b,
            value_a=form_value,
            value_b=extracted,
        )
    if not _form_identifier_ready(field_name, form_value):
        return _check(
            code,
            "cross_check",
            "skipped",
            "pending",
            f"{code} skipped because the form value failed format or checksum checks.",
            field_name=field_name,
            source_a="form",
            source_b=source_b,
            value_a=form_value,
            value_b=extracted,
        )
    if form_norm == extracted_norm:
        return _check(
            code,
            "cross_check",
            "pass",
            "reject",
            f"{field_name} matches across form and {source_b}.",
            field_name=field_name,
            source_a="form",
            source_b=source_b,
            value_a=form_value,
            value_b=extracted,
            normalized_a=form_norm,
            normalized_b=extracted_norm,
            match_result="exact",
        )
    if _confident(extraction, field_name):
        return _check(
            code,
            "cross_check",
            "fail",
            "reject",
            f"{field_name} on the form does not match {source_b}.",
            field_name=field_name,
            source_a="form",
            source_b=source_b,
            value_a=form_value,
            value_b=extracted,
            normalized_a=form_norm,
            normalized_b=extracted_norm,
            match_result="mismatch",
        )
    return _check(
        code,
        "cross_check",
        "needs_review",
        "pending",
        f"{field_name} differs but extraction evidence is not confident enough to reject.",
        field_name=field_name,
        source_a="form",
        source_b=source_b,
        value_a=form_value,
        value_b=extracted,
        normalized_a=form_norm,
        normalized_b=extracted_norm,
        match_result="uncertain",
    )


def _name_check(
    *,
    code: str,
    left: str | None,
    right: str | None,
    left_source: str,
    right_source: str,
    extraction: DocumentExtraction | None,
    field_name: str,
) -> CheckResult:
    match = compare_names(left, right)
    item = _field(extraction, field_name)
    confident = (
        extraction is not None
        and extraction.status == "success"
        and item is not None
        and item.combined_confidence >= CONFIDENT
        and bool(item.ocr_supported or item.vision_supported or field_name in {"legal_name", "account_holder"})
    )
    kwargs = dict(
        field_name=field_name,
        source_a=left_source,
        source_b=right_source,
        value_a=left,
        value_b=right,
        normalized_a=match.normalized_a,
        normalized_b=match.normalized_b,
        match_result=match.match_result,
    )
    if extraction is None or not _extraction_ok(extraction):
        return _check(code, "cross_check", "skipped", "pending", f"{code} skipped because extraction evidence is insufficient.", **kwargs)
    if not left or not right:
        return _check(code, "cross_check", "skipped", "pending", f"{code} skipped because a compared name is missing.", **kwargs)
    if match.band == "exact":
        return _check(code, "cross_check", "pass", "pending", "Legal names match exactly after normalization.", **kwargs)
    if match.band == "accepted_suffix":
        return _check(code, "cross_check", "pass", "info", "Accepted legal-suffix variation.", **kwargs)
    if match.band == "minor_pass" and confident:
        return _check(code, "cross_check", "pass", "pending", "Minor spelling variation accepted.", **kwargs)
    if match.band in {"minor_review", "minor_pass", "uncertain"} or not confident:
        return _check(code, "cross_check", "needs_review", "pending", "Legal-name comparison needs manual review.", **kwargs)
    if match.band == "mismatch" and confident:
        return _check(code, "cross_check", "fail", "reject", "Confident legal-entity name mismatch.", **kwargs)
    return _check(code, "cross_check", "needs_review", "pending", "Legal-name comparison is uncertain.", **kwargs)


def run_cross_checks(packet: ValidationPacket) -> list[CheckResult]:
    pan_ext = packet.extractions.get("pan_card")
    gst_ext = packet.extractions.get("gst_certificate")
    cin_ext = packet.extractions.get("incorporation_certificate")
    bank_ext = packet.extractions.get("bank_proof")
    form_pan = _form_value(packet, "pan")
    form_gstin = _form_value(packet, "gstin")
    form_cin = _form_value(packet, "cin")
    form_name = _form_value(packet, "legal_name")
    form_ifsc = _form_value(packet, "ifsc")
    form_account = _form_value(packet, "account_number")

    checks = [
        _identifier_cross_check(
            code="PAN_FORM_VS_CARD",
            field_name="pan",
            form_value=form_pan,
            extracted=_field_value(pan_ext, "pan"),
            extraction=pan_ext,
            source_b="pan_card",
        ),
        _identifier_cross_check(
            code="GSTIN_FORM_VS_CERT",
            field_name="gstin",
            form_value=form_gstin,
            extracted=_field_value(gst_ext, "gstin"),
            extraction=gst_ext,
            source_b="gst_certificate",
        ),
        _identifier_cross_check(
            code="CIN_FORM_VS_CERT",
            field_name="cin",
            form_value=form_cin,
            extracted=_field_value(cin_ext, "cin"),
            extraction=cin_ext,
            source_b="incorporation_certificate",
        ),
    ]

    embedded = gstin_embedded_pan(_field_value(gst_ext, "gstin") or form_gstin)
    card_pan = normalize_identifier(_field_value(pan_ext, "pan"))
    form_pan_norm = normalize_identifier(form_pan)
    gst_pan = normalize_identifier(_field_value(gst_ext, "pan"))
    if not _form_identifier_ready("gstin", form_gstin) or not _form_identifier_ready("pan", form_pan):
        checks.append(
            _check(
                "GSTIN_EMBEDDED_PAN_MATCH",
                "cross_check",
                "skipped",
                "pending",
                "Embedded PAN check skipped because form PAN or GSTIN format or checksum is invalid.",
                field_name="pan",
            )
        )
    elif not _extraction_ok(gst_ext) or not embedded:
        checks.append(
            _check(
                "GSTIN_EMBEDDED_PAN_MATCH",
                "cross_check",
                "skipped",
                "pending",
                "Embedded PAN check skipped because GST extraction is insufficient.",
                field_name="pan",
            )
        )
    else:
        targets = [value for value in (form_pan_norm, card_pan, gst_pan) if value]
        mismatch = any(value != embedded for value in targets)
        if not mismatch:
            checks.append(
                _check(
                    "GSTIN_EMBEDDED_PAN_MATCH",
                    "cross_check",
                    "pass",
                    "reject",
                    "GSTIN embedded PAN matches the form and PAN card.",
                    field_name="pan",
                    source_a="gstin",
                    source_b="pan",
                    value_a=embedded,
                    value_b=form_pan,
                    normalized_a=embedded,
                    normalized_b=form_pan_norm,
                    match_result="exact",
                )
            )
        elif _confident(gst_ext, "gstin"):
            checks.append(
                _check(
                    "GSTIN_EMBEDDED_PAN_MATCH",
                    "cross_check",
                    "fail",
                    "reject",
                    "GSTIN embedded PAN does not match the form PAN or PAN card.",
                    field_name="pan",
                    source_a="gstin",
                    source_b="pan",
                    value_a=embedded,
                    value_b=form_pan,
                    normalized_a=embedded,
                    normalized_b=form_pan_norm,
                    match_result="mismatch",
                )
            )
        else:
            checks.append(
                _check(
                    "GSTIN_EMBEDDED_PAN_MATCH",
                    "cross_check",
                    "needs_review",
                    "pending",
                    "GSTIN embedded PAN differs but GST evidence is not confident enough to reject.",
                    field_name="pan",
                    match_result="uncertain",
                )
            )

    if gst_pan and card_pan and gst_pan != card_pan:
        if _confident(gst_ext, "pan") and _confident(pan_ext, "pan"):
            checks.append(
                _check(
                    "PAN_CARD_VS_GST",
                    "cross_check",
                    "fail",
                    "reject",
                    "PAN card PAN does not match the PAN extracted from the GST certificate.",
                    field_name="pan",
                    value_a=card_pan,
                    value_b=gst_pan,
                    match_result="mismatch",
                )
            )
        else:
            checks.append(
                _check(
                    "PAN_CARD_VS_GST",
                    "cross_check",
                    "needs_review",
                    "pending",
                    "PAN values differ across documents without confident evidence.",
                    field_name="pan",
                    match_result="uncertain",
                )
            )
    else:
        gst_pan_visible = bool(gst_ext and gst_pan_required(gst_ext.raw_text))
        if gst_pan_visible and not gst_pan:
            checks.append(
                _check(
                    "PAN_CARD_VS_GST",
                    "cross_check",
                    "skipped",
                    "pending",
                    "GST PAN was visible but was not extracted.",
                    field_name="pan",
                )
            )
        else:
            checks.append(
                _check(
                    "PAN_CARD_VS_GST",
                    "cross_check",
                    "pass" if card_pan else "skipped",
                    "reject",
                    "PAN card and GST PAN values are consistent or GST PAN was not visible.",
                    field_name="pan",
                )
            )

    checks.extend(
        [
            _name_check(
                code="NAME_FORM_VS_PAN",
                left=form_name,
                right=_field_value(pan_ext, "legal_name"),
                left_source="form",
                right_source="pan_card",
                extraction=pan_ext,
                field_name="legal_name",
            ),
            _name_check(
                code="NAME_FORM_VS_GST",
                left=form_name,
                right=_field_value(gst_ext, "legal_name"),
                left_source="form",
                right_source="gst_certificate",
                extraction=gst_ext,
                field_name="legal_name",
            ),
            _name_check(
                code="NAME_FORM_VS_INCORPORATION",
                left=form_name,
                right=_field_value(cin_ext, "legal_name"),
                left_source="form",
                right_source="incorporation_certificate",
                extraction=cin_ext,
                field_name="legal_name",
            ),
            _name_check(
                code="NAME_BANK_VS_LEGAL",
                left=form_name,
                right=_field_value(bank_ext, "account_holder"),
                left_source="form",
                right_source="bank_proof",
                extraction=bank_ext,
                field_name="account_holder",
            ),
        ]
    )

    proof_account = _field_value(bank_ext, "account_number")
    if not _extraction_ok(bank_ext) or not proof_account:
        checks.append(
            _check(
                "BANK_ACCOUNT_FORM_VS_PROOF",
                "cross_check",
                "skipped",
                "pending",
                "Bank account compare skipped because bank-proof extraction is insufficient.",
                field_name="account_number",
            )
        )
        checks.append(
            _check(
                "BANK_ACCOUNT_MASKED_MATCH",
                "cross_check",
                "skipped",
                "info",
                "Masked-account check skipped.",
                field_name="account_number",
            )
        )
    elif is_masked_account(proof_account):
        if masked_last_four_match(form_account, proof_account):
            checks.append(
                _check(
                    "BANK_ACCOUNT_MASKED_MATCH",
                    "cross_check",
                    "needs_review",
                    "pending",
                    "Masked bank account last four digits match the form. Auto-approval is not allowed.",
                    field_name="account_number",
                    value_a=form_account,
                    value_b=proof_account,
                    match_result="exact",
                )
            )
            checks.append(
                _check(
                    "BANK_ACCOUNT_FORM_VS_PROOF",
                    "cross_check",
                    "needs_review",
                    "pending",
                    "Bank proof shows a masked account number.",
                    field_name="account_number",
                    match_result="uncertain",
                )
            )
        elif _confident(bank_ext, "account_number"):
            checks.append(
                _check(
                    "BANK_ACCOUNT_FORM_VS_PROOF",
                    "cross_check",
                    "fail",
                    "pending",
                    "Masked bank account last four digits do not match the form.",
                    field_name="account_number",
                    value_a=form_account,
                    value_b=proof_account,
                    match_result="mismatch",
                )
            )
            checks.append(
                _check(
                    "BANK_ACCOUNT_MASKED_MATCH",
                    "cross_check",
                    "fail",
                    "pending",
                    "Masked account last-four comparison failed.",
                    field_name="account_number",
                )
            )
        else:
            checks.append(
                _check(
                    "BANK_ACCOUNT_FORM_VS_PROOF",
                    "cross_check",
                    "needs_review",
                    "pending",
                    "Masked account comparison is uncertain.",
                    field_name="account_number",
                )
            )
            checks.append(
                _check(
                    "BANK_ACCOUNT_MASKED_MATCH",
                    "cross_check",
                    "needs_review",
                    "pending",
                    "Masked account comparison needs review.",
                    field_name="account_number",
                )
            )
    elif accounts_match_full(form_account, proof_account):
        checks.append(
            _check(
                "BANK_ACCOUNT_FORM_VS_PROOF",
                "cross_check",
                "pass",
                "pending",
                "Unmasked bank account matches the form.",
                field_name="account_number",
                value_a=form_account,
                value_b=proof_account,
                match_result="exact",
            )
        )
        checks.append(
            _check(
                "BANK_ACCOUNT_MASKED_MATCH",
                "cross_check",
                "pass",
                "info",
                "Bank proof account number is unmasked.",
                field_name="account_number",
            )
        )
    elif _confident(bank_ext, "account_number"):
        checks.append(
            _check(
                "BANK_ACCOUNT_FORM_VS_PROOF",
                "cross_check",
                "fail",
                "pending",
                "Bank proof account number does not match the form.",
                field_name="account_number",
                value_a=form_account,
                value_b=proof_account,
                match_result="mismatch",
            )
        )
        checks.append(
            _check(
                "BANK_ACCOUNT_MASKED_MATCH",
                "cross_check",
                "pass",
                "info",
                "Bank proof account number is unmasked.",
                field_name="account_number",
            )
        )
    else:
        checks.append(
            _check(
                "BANK_ACCOUNT_FORM_VS_PROOF",
                "cross_check",
                "needs_review",
                "pending",
                "Bank account comparison is uncertain.",
                field_name="account_number",
            )
        )
        checks.append(
            _check(
                "BANK_ACCOUNT_MASKED_MATCH",
                "cross_check",
                "skipped",
                "info",
                "Masked-account check not applicable.",
                field_name="account_number",
            )
        )

    proof_ifsc = normalize_identifier(_field_value(bank_ext, "ifsc"))
    form_ifsc_norm = normalize_identifier(form_ifsc)
    if not _extraction_ok(bank_ext) or not proof_ifsc:
        checks.append(
            _check(
                "IFSC_FORM_VS_PROOF",
                "cross_check",
                "skipped",
                "pending",
                "IFSC compare skipped because bank-proof extraction is insufficient.",
                field_name="ifsc",
            )
        )
    elif form_ifsc_norm == proof_ifsc:
        checks.append(
            _check(
                "IFSC_FORM_VS_PROOF",
                "cross_check",
                "pass",
                "pending",
                "IFSC matches the bank proof.",
                field_name="ifsc",
                match_result="exact",
            )
        )
    elif _confident(bank_ext, "ifsc"):
        checks.append(
            _check(
                "IFSC_FORM_VS_PROOF",
                "cross_check",
                "fail",
                "pending",
                "IFSC on the form does not match the bank proof.",
                field_name="ifsc",
                match_result="mismatch",
            )
        )
    else:
        checks.append(
            _check(
                "IFSC_FORM_VS_PROOF",
                "cross_check",
                "needs_review",
                "pending",
                "IFSC comparison is uncertain.",
                field_name="ifsc",
            )
        )

    gst_text = (gst_ext.raw_text if gst_ext else "") or ""
    address = _form_value(packet, "registered_address")
    if not _extraction_ok(gst_ext) or not address:
        checks.append(
            _check(
                "ADDRESS_FORM_VS_GST",
                "cross_check",
                "skipped",
                "pending",
                "Address check skipped because GST extraction or form address is missing.",
                field_name="registered_address",
            )
        )
    elif normalize_name(address) and normalize_name(address) in normalize_name(gst_text):
        checks.append(
            _check(
                "ADDRESS_FORM_VS_GST",
                "cross_check",
                "pass",
                "info",
                "Form address appears in GST certificate text.",
                field_name="registered_address",
                match_result="exact",
            )
        )
    else:
        checks.append(
            _check(
                "ADDRESS_FORM_VS_GST",
                "cross_check",
                "needs_review",
                "pending",
                "Form address was not confirmed in GST certificate text.",
                field_name="registered_address",
                match_result="uncertain",
            )
        )
    return checks
