"""Legal-name normalization and architecture match bands."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

SUFFIX_PATTERNS = (
    (re.compile(r"\bPVT\.?\s*LTD\.?\b"), "PRIVATE LIMITED"),
    (re.compile(r"\bPVT\.?\s*LIMITED\b"), "PRIVATE LIMITED"),
    (re.compile(r"\bPRIVATE\s+LTD\.?\b"), "PRIVATE LIMITED"),
    (re.compile(r"\bPRIVATE\s+LIMITED\b"), "PRIVATE LIMITED"),
)
STOPWORDS = {"THE", "AND"}
SUFFIX_TOKENS = {"PRIVATE", "LIMITED", "PVT", "LTD"}


@dataclass(frozen=True)
class NameMatch:
    band: str
    similarity: float
    normalized_a: str
    normalized_b: str
    match_result: str
    distinctive_differ: bool


def basic_normalize(value: str | None) -> str:
    text = (value or "").upper().replace("&", " AND ")
    text = re.sub(r"[^A-Z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_name(value: str | None) -> str:
    text = basic_normalize(value)
    for pattern, replacement in SUFFIX_PATTERNS:
        text = pattern.sub(replacement, text)
    return re.sub(r"\s+", " ", text).strip()


def distinctive_tokens(value: str | None) -> set[str]:
    tokens = set(normalize_name(value).split())
    return {token for token in tokens if token not in STOPWORDS and token not in SUFFIX_TOKENS}


def token_overlap_high(left: str | None, right: str | None) -> bool:
    a = distinctive_tokens(left)
    b = distinctive_tokens(right)
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= 0.8


def compare_names(left: str | None, right: str | None) -> NameMatch:
    basic_a = basic_normalize(left)
    basic_b = basic_normalize(right)
    norm_a = normalize_name(left)
    norm_b = normalize_name(right)
    similarity = SequenceMatcher(None, norm_a, norm_b).ratio() if norm_a or norm_b else 0.0
    tokens_a = distinctive_tokens(left)
    tokens_b = distinctive_tokens(right)
    distinctive_differ = bool(tokens_a and tokens_b and tokens_a != tokens_b)
    if basic_a and basic_a == basic_b:
        return NameMatch("exact", 1.0, norm_a, norm_b, "exact", False)
    if norm_a and norm_a == norm_b:
        return NameMatch("accepted_suffix", 1.0, norm_a, norm_b, "exact", False)
    if similarity >= 0.96 and not distinctive_differ and token_overlap_high(left, right):
        return NameMatch("minor_pass", similarity, norm_a, norm_b, "minor_variation", False)
    if similarity >= 0.92 and token_overlap_high(left, right) and not distinctive_differ:
        return NameMatch("minor_review", similarity, norm_a, norm_b, "minor_variation", False)
    if similarity >= 0.80:
        return NameMatch("uncertain", similarity, norm_a, norm_b, "uncertain", distinctive_differ)
    if distinctive_differ:
        return NameMatch("mismatch", similarity, norm_a, norm_b, "mismatch", True)
    return NameMatch("uncertain", similarity, norm_a, norm_b, "uncertain", distinctive_differ)
