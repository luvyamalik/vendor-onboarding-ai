"""Identifier and contact format checks. Format validity is not live verification."""

from __future__ import annotations

import re

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CIN_RE = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
VALID_STATE_CODES = {f"{code:02d}" for code in range(1, 39)} | {"97"}


def normalize_identifier(value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", "", str(value)).upper()
    return text or None


def pan_format_valid(value: str | None) -> bool:
    pan = normalize_identifier(value)
    return bool(pan and PAN_RE.match(pan) and pan[3] == "C")


def gstin_checksum_valid(gstin: str) -> bool:
    if not GSTIN_RE.match(gstin):
        return False
    total = 0
    factor = 1
    for char in gstin[:14]:
        code = GSTIN_CHARS.index(char)
        product = code * factor
        total += product // 36 + product % 36
        factor = 2 if factor == 1 else 1
    check = (36 - (total % 36)) % 36
    return GSTIN_CHARS[check] == gstin[14]


def gstin_format_valid(value: str | None) -> bool:
    gstin = normalize_identifier(value)
    if not gstin or len(gstin) != 15 or not GSTIN_RE.match(gstin):
        return False
    if gstin[:2] not in VALID_STATE_CODES:
        return False
    return pan_format_valid(gstin[2:12])


def gstin_embedded_pan(value: str | None) -> str | None:
    gstin = normalize_identifier(value)
    if not gstin or len(gstin) < 12:
        return None
    return gstin[2:12]


def cin_format_valid(value: str | None) -> bool:
    cin = normalize_identifier(value)
    return bool(cin and len(cin) == 21 and CIN_RE.match(cin))


def ifsc_format_valid(value: str | None) -> bool:
    ifsc = normalize_identifier(value)
    return bool(ifsc and IFSC_RE.match(ifsc))


def phone_format_valid(value: str | None) -> bool:
    if value is None:
        return False
    digits = re.sub(r"\D", "", str(value))
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    return len(digits) == 10


def account_digits(value: str | None) -> str:
    return re.sub(r"[\s-]", "", str(value or ""))


def is_masked_account(value: str | None) -> bool:
    return bool(re.search(r"[X*•]", str(value or ""), re.IGNORECASE))


def account_format_valid(value: str | None) -> bool:
    if value is None:
        return False
    compact = account_digits(value)
    if is_masked_account(compact):
        visible = re.sub(r"\D", "", compact)
        return len(visible) >= 4
    return compact.isdigit() and 9 <= len(compact) <= 18
