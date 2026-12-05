"""Stage 5: Deterministic quote, character-offset, and vague-entailment verification."""

from __future__ import annotations

import re
from typing import Optional

from src.indexer import normalize_with_offsets
from src.schemas import (
    CandidateRequirement,
    IndexedRequest,
    VerificationStatus,
    VerifiedRequirement,
)

# Subjective or underspecified phrases that must never stand alone as a Confirmed spec.
VAGUE_ONLY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:a\s+)?modern(?:\s+(?:look|design|ui|website|site|app))?$", re.IGNORECASE),
    re.compile(r"^(?:a\s+)?simple(?:\s+(?:website|site|app|design|ui|page))?$", re.IGNORECASE),
    re.compile(r"^(?:a\s+)?clean(?:\s+(?:look|design|ui|layout))?$", re.IGNORECASE),
    re.compile(r"^(?:a\s+)?professional(?:\s+(?:look|design|website|site))?$", re.IGNORECASE),
    re.compile(r"^(?:all\s+(?:the\s+)?)?basic\s+features$", re.IGNORECASE),
    re.compile(r"^(?:all\s+(?:the\s+)?)?standard\s+features$", re.IGNORECASE),
    re.compile(r"^(?:as\s+soon\s+as\s+possible|asap|quickly|fast|soon|urgent(?:ly)?)$", re.IGNORECASE),
    re.compile(r"^(?:user[-\s]?friendly|easy\s+to\s+use|nice\s+looking|good\s+looking)$", re.IGNORECASE),
    re.compile(r"^(?:budget[-\s]?friendly|affordable|cheap|reasonable\s+price)$", re.IGNORECASE),
)

# Phrases that carry embedded ambiguity even inside a larger clause when classified as timeline/constraint
VAGUE_INLINE_TOKENS: tuple[str, ...] = (
    "modern",
    "simple",
    "clean",
    "professional",
    "basic features",
    "standard features",
    "as soon as possible",
    "asap",
    "quickly",
    "soon",
    "user-friendly",
    "user friendly",
    "affordable",
    "etc",
)


def _strip_wrapping_quotes(text: str) -> str:
    stripped = text.strip()
    if len(stripped) >= 2 and (
        (stripped[0] == '"' and stripped[-1] == '"')
        or (stripped[0] == "'" and stripped[-1] == "'")
        or (stripped[0] == "\u201c" and stripped[-1] == "\u201d")
    ):
        return stripped[1:-1].strip()
    return stripped


def verify_quote_in_source(
    quote: Optional[str],
    indexed: IndexedRequest,
) -> tuple[VerificationStatus, Optional[int], Optional[int], Optional[str]]:
    """
    Verify that `quote` exists verbatim (or via offset-preserving normalization)
    inside `indexed.raw_text`.

    Returns:
        (status, span_start, span_end, matched_raw_slice)
    """
    if not quote or not quote.strip():
        return "unverified", None, None, None

    raw = indexed.raw_text
    candidates_to_try = [quote]
    unwrapped = _strip_wrapping_quotes(quote)
    if unwrapped != quote and unwrapped:
        candidates_to_try.append(unwrapped)

    # 1. Exact substring match against raw_text
    for cand in candidates_to_try:
        idx = raw.find(cand)
        if idx != -1:
            end = idx + len(cand)
            return "exact_match", idx, end, raw[idx:end]

    # 2. Offset-preserving normalized match (handles smart quotes / whitespace drift)
    norm_source = indexed.normalized_text
    norm_lower = norm_source.lower()

    for cand in candidates_to_try:
        norm_cand, _ = normalize_with_offsets(cand)
        if not norm_cand:
            continue

        norm_idx = norm_source.find(norm_cand)
        if norm_idx == -1:
            norm_idx = norm_lower.find(norm_cand.lower())

        if norm_idx != -1 and indexed.norm_to_raw:
            norm_end = norm_idx + len(norm_cand)
            if norm_end <= len(indexed.norm_to_raw):
                raw_start = indexed.norm_to_raw[norm_idx].raw_start
                raw_end = indexed.norm_to_raw[norm_end - 1].raw_end
                return "normalized_match", raw_start, raw_end, raw[raw_start:raw_end]

    return "unverified", None, None, None


def is_vague_only_quote(quote: str) -> bool:
    """Return True if the quoted phrase expresses only subjective/vague criteria."""
    norm_q, _ = normalize_with_offsets(quote)
    cleaned = norm_q.strip(" .,;:!?\"'")
    if not cleaned:
        return True
    return any(pattern.match(cleaned) for pattern in VAGUE_ONLY_PATTERNS)


def _find_matching_passages(
    span_start: Optional[int],
    span_end: Optional[int],
    indexed: IndexedRequest,
) -> list[int]:
    if span_start is None or span_end is None:
        return []
    indices: list[int] = []
    for seg in indexed.segments:
        # Check overlap between [span_start, span_end) and [seg.start_char, seg.end_char)
        if span_start < seg.end_char and span_end > seg.start_char:
            indices.append(seg.index)
    return indices


def verify_requirements(
    candidates: list[CandidateRequirement],
    indexed: IndexedRequest,
) -> list[VerifiedRequirement]:
    """
    Run deterministic quote, offset, and entailment guardrails on all candidate
    requirements so no ungrounded or vague claim passes as Confirmed.
    """
    verified: list[VerifiedRequirement] = []

    for idx, cand in enumerate(candidates, start=1):
        req_id = f"REQ-{idx:02d}"
        final_classification = cand.classification
        needs_human_review = False
        guardrail_notes: list[str] = []

        if cand.classification == "Missing":
            if cand.verbatim_quote:
                # Missing items shouldn't carry a confirming source quote; verify whether one leaked in
                status, start, end, matched = verify_quote_in_source(cand.verbatim_quote, indexed)
                if status in ("exact_match", "normalized_match"):
                    needs_human_review = True
                    guardrail_notes.append(
                        "Item classified as Missing but included a matching quote; review classification."
                    )
                verified.append(
                    VerifiedRequirement(
                        id=req_id,
                        title=cand.title,
                        category=cand.category,
                        classification="Missing",
                        original_classification=cand.classification,
                        verbatim_quote=None,
                        matched_text=matched,
                        span_start=start,
                        span_end=end,
                        verification_status="not_applicable",
                        rationale=cand.rationale,
                        clarification_needed=cand.clarification_needed,
                        needs_human_review=needs_human_review,
                        guardrail_notes=guardrail_notes,
                    )
                )
            else:
                verified.append(
                    VerifiedRequirement(
                        id=req_id,
                        title=cand.title,
                        category=cand.category,
                        classification="Missing",
                        original_classification=cand.classification,
                        verbatim_quote=None,
                        matched_text=None,
                        span_start=None,
                        span_end=None,
                        verification_status="not_applicable",
                        rationale=cand.rationale,
                        clarification_needed=cand.clarification_needed,
                        needs_human_review=False,
                        guardrail_notes=[],
                    )
                )
            continue

        # Confirmed or Unclear items MUST have a deterministically verified quote
        status, span_start, span_end, matched_text = verify_quote_in_source(cand.verbatim_quote, indexed)

        if status == "unverified":
            needs_human_review = True
            if final_classification == "Confirmed":
                final_classification = "Unclear"
                guardrail_notes.append(
                    "Downgraded Confirmed -> Unclear: cited quote was missing or not found verbatim in source text."
                )
            else:
                guardrail_notes.append(
                    "Flagged for review: cited quote could not be matched to source text."
                )
        else:
            # Quote exists in source text; run deterministic entailment / vagueness check
            assert matched_text is not None
            if final_classification == "Confirmed" and is_vague_only_quote(matched_text):
                final_classification = "Unclear"
                needs_human_review = True
                guardrail_notes.append(
                    f'Downgraded Confirmed -> Unclear: "{matched_text}" is subjective/vague without concrete criteria.'
                )
            elif final_classification == "Confirmed" and cand.category == "timeline":
                lowered = matched_text.lower()
                if any(tok in lowered for tok in ("asap", "as soon as possible", "quickly", "soon")) and not re.search(
                    r"\d", lowered
                ):
                    final_classification = "Unclear"
                    needs_human_review = True
                    guardrail_notes.append(
                        f'Downgraded Confirmed -> Unclear: timeline phrase "{matched_text}" lacks a concrete date or duration.'
                    )

        passage_indices = _find_matching_passages(span_start, span_end, indexed)

        verified.append(
            VerifiedRequirement(
                id=req_id,
                title=cand.title,
                category=cand.category,
                classification=final_classification,
                original_classification=cand.classification,
                verbatim_quote=cand.verbatim_quote,
                matched_text=matched_text,
                span_start=span_start,
                span_end=span_end,
                verification_status=status,
                rationale=cand.rationale,
                clarification_needed=cand.clarification_needed,
                needs_human_review=needs_human_review,
                guardrail_notes=guardrail_notes,
                retrieved_passage_indices=passage_indices,
            )
        )

    return verified
