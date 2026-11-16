"""Deterministic medicine matching.

Matching is rule-based and reproducible: exact alias, prefix, containment, then
a guarded fuzzy pass. No LLM is involved, so the same query always returns the
same ranking and confidence.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Medicine, MedicineAlias

TOKEN_RE = re.compile(r"[a-z0-9]+")
STRENGTH_RE = re.compile(
    r"(?<![a-z0-9])(\d+(?:\.\d+)?)\s*(mg|mcg|ug|µg|g|ml|iu)\b", re.IGNORECASE
)

# Fuzzy matching is deliberately conservative: short aliases are excluded so
# "Mox" cannot match arbitrary three-letter OCR noise.
MIN_FUZZY_ALIAS_LENGTH = 5
MIN_FUZZY_RATIO = 0.82


@dataclass(frozen=True)
class Match:
    medicine: Medicine
    confidence: float
    match_type: str
    matched_text: str


@dataclass(frozen=True)
class ScanMatch:
    medicine: Medicine
    confidence: float
    matched_text: str
    detected_strength: str


def normalize_key(text: str | None) -> str:
    """Lowercase, ASCII-fold and strip punctuation so keys compare cleanly."""
    if not text:
        return ""
    folded = unicodedata.normalize("NFKD", text)
    folded = folded.encode("ascii", "ignore").decode("ascii")
    folded = re.sub(r"[^a-z0-9]+", " ", folded.lower())
    return re.sub(r"\s+", " ", folded).strip()


def _compact(text: str) -> str:
    return text.replace(" ", "")


def _alias_index(db: Session) -> list[tuple[str, str, Medicine]]:
    rows = (
        db.execute(
            select(MedicineAlias).options(joinedload(MedicineAlias.medicine))
        )
        .scalars()
        .all()
    )
    return [(row.alias_key, row.alias, row.medicine) for row in rows]


def score_alias(query: str, query_compact: str, alias_key: str) -> tuple[float, str]:
    """Score one query against one alias. Returns (0..1, match_type)."""
    if not query or not alias_key:
        return 0.0, ""

    alias_compact = _compact(alias_key)
    if query == alias_key or query_compact == alias_compact:
        return 1.0, "exact"

    if alias_key.startswith(query) or alias_compact.startswith(query_compact):
        coverage = len(query_compact) / max(len(alias_compact), 1)
        return 0.82 + 0.15 * coverage, "prefix"

    if query in alias_key or query_compact in alias_compact:
        coverage = len(query_compact) / max(len(alias_compact), 1)
        return 0.7 + 0.2 * coverage, "contains"

    if alias_key in query or alias_compact in query_compact:
        coverage = len(alias_compact) / max(len(query_compact), 1)
        return 0.68 + 0.22 * coverage, "contains"

    if len(alias_compact) >= MIN_FUZZY_ALIAS_LENGTH:
        ratio = _ratio(query_compact, alias_compact)
        if ratio >= MIN_FUZZY_RATIO:
            return 0.55 + 0.35 * ratio, "fuzzy"

    return 0.0, ""


def _ratio(left: str, right: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, left, right).ratio()


def _phrase_in(alias_key: str, text: str) -> bool:
    return f" {alias_key} " in f" {text} "


def _score_line(
    line_key: str, line_compact: str, tokens: list[str], alias_key: str
) -> tuple[float, str]:
    """Score an OCR line, tolerating surrounding text."""
    alias_compact = _compact(alias_key)
    if not alias_key or not line_key:
        return 0.0, ""

    if line_key == alias_key:
        return 0.99, "exact"

    if _phrase_in(alias_key, line_key):
        coverage = min(len(alias_compact) / max(len(line_compact), 1), 1.0)
        return 0.9 + 0.09 * coverage, "contains"

    if len(alias_compact) < MIN_FUZZY_ALIAS_LENGTH:
        return 0.0, ""

    # Compare the alias with every 1-3 token window of the line. OCR rarely
    # splits a brand name apart, so short windows are enough.
    best = 0.0
    for size in (1, 2, 3):
        if size > len(tokens):
            continue
        for start in range(len(tokens) - size + 1):
            window = "".join(tokens[start : start + size])
            if abs(len(window) - len(alias_compact)) > max(4, len(alias_compact) // 2):
                continue
            ratio = _ratio(window, alias_compact)
            if ratio > best:
                best = ratio

    if best >= MIN_FUZZY_RATIO:
        return 0.55 + 0.35 * best, "fuzzy"
    return 0.0, ""


def search_medicines(db: Session, query: str, limit: int = 10) -> list[Match]:
    """Rank medicines for a short user query such as a brand or generic name."""
    key = normalize_key(query)
    if not key:
        return []
    key_compact = _compact(key)

    best: dict[int, Match] = {}
    for alias_key, alias, medicine in _alias_index(db):
        score, match_type = score_alias(key, key_compact, alias_key)
        if score <= 0:
            continue
        current = best.get(medicine.id)
        if current is None or score > current.confidence:
            best[medicine.id] = Match(
                medicine=medicine,
                confidence=round(min(score, 0.99), 3),
                match_type=match_type,
                matched_text=alias,
            )

    ranked = sorted(
        best.values(), key=lambda item: (-item.confidence, item.medicine.generic_name)
    )
    return ranked[:limit]


def scan_ocr_text(db: Session, text: str, limit: int = 5) -> list[ScanMatch]:
    """Find medicines mentioned in OCR text, with a detected strength if present."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return []

    index = _alias_index(db)
    best: dict[int, ScanMatch] = {}

    line_strengths: list[str] = []
    for line in lines:
        match = STRENGTH_RE.search(line)
        line_strengths.append(
            f"{match.group(1)} {match.group(2).lower()}" if match else ""
        )

    distinct_strengths = {value for value in line_strengths if value}
    document_strength = (
        next(iter(distinct_strengths)) if len(distinct_strengths) == 1 else ""
    )

    for position, line in enumerate(lines):
        line_key = normalize_key(line)
        if not line_key:
            continue
        tokens = line_key.split()
        line_compact = _compact(line_key)
        # Packaging often puts the strength on the line below the brand name.
        # Fall back to an adjacent line, then to the only strength in the photo.
        strength = line_strengths[position]
        if not strength:
            for neighbour in (position - 1, position + 1):
                if 0 <= neighbour < len(line_strengths) and line_strengths[neighbour]:
                    strength = line_strengths[neighbour]
                    break
        if not strength:
            strength = document_strength

        for alias_key, alias, medicine in index:
            score, _ = _score_line(line_key, line_compact, tokens, alias_key)
            if score <= 0:
                continue
            current = best.get(medicine.id)
            if current is None or score > current.confidence:
                best[medicine.id] = ScanMatch(
                    medicine=medicine,
                    confidence=round(min(score, 0.99), 3),
                    # Keep the OCR line so the user can see what was read.
                    matched_text=line[:160],
                    detected_strength=strength,
                )

    ranked = sorted(
        best.values(), key=lambda item: (-item.confidence, item.medicine.generic_name)
    )
    return ranked[:limit]
