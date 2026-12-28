"""Bank account and IFSC helpers. Format checks are not bank verification."""

from __future__ import annotations

from app.validation.formats import account_digits, is_masked_account


def last_four(value: str | None) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return digits[-4:] if len(digits) >= 4 else digits


def accounts_match_full(form_account: str | None, proof_account: str | None) -> bool:
    left = account_digits(form_account)
    right = account_digits(proof_account)
    return bool(left and right and left == right and not is_masked_account(proof_account))


def masked_last_four_match(form_account: str | None, proof_account: str | None) -> bool:
    return bool(last_four(form_account) and last_four(form_account) == last_four(proof_account))
