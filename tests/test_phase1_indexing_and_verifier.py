"""Phase 1 unit tests: request indexing, offset normalization, and deterministic verification."""

from __future__ import annotations

from src.indexer import index_request, normalize_with_offsets
from src.schemas import CandidateRequirement
from src.verifier import verify_quote_in_source, verify_requirements


WALKTHROUGH_TEXT = (
    "I need a modern e-commerce website for my clothing brand as soon as possible. "
    "It should have all the basic features, user login, and online payments."
)


def test_index_request_preserves_raw_text_and_segments() -> None:
    raw = "  First sentence.\nSecond   line!  Third? "
    indexed = index_request(raw)

    assert indexed.raw_text == raw
    assert indexed.char_count == len(raw)
    assert len(indexed.segments) == 3

    for seg in indexed.segments:
        assert indexed.raw_text[seg.start_char : seg.end_char] == seg.text

    assert [s.text for s in indexed.segments] == [
        "First sentence.",
        "Second   line!",
        "Third?",
    ]


def test_offset_preserving_normalization_maps_back_to_exact_raw_slice() -> None:
    raw = "We want \u201cuser   login\u201d \u2014 and online\npayments."
    norm, mapping = normalize_with_offsets(raw)

    assert norm == 'We want "user login" - and online payments.'
    assert len(norm) == len(mapping)

    indexed = index_request(raw)
    # LLM returns ASCII quotes and single space instead of smart quotes/multi-space
    status, start, end, matched = verify_quote_in_source('"user login" - and online payments', indexed)

    assert status == "normalized_match"
    assert start is not None and end is not None
    assert matched == raw[start:end]
    assert matched == "\u201cuser   login\u201d \u2014 and online\npayments"


def test_verify_quote_exact_and_unwrapped() -> None:
    indexed = index_request(WALKTHROUGH_TEXT)

    status, start, end, matched = verify_quote_in_source("user login, and online payments", indexed)
    assert status == "exact_match"
    assert matched == "user login, and online payments"
    assert indexed.raw_text[start:end] == matched

    # LLM wrapped quote in double quotes
    status2, _, _, matched2 = verify_quote_in_source('"e-commerce website for my clothing brand"', indexed)
    assert status2 == "exact_match"
    assert matched2 == "e-commerce website for my clothing brand"


def test_hallucinated_quote_is_rejected_and_downgraded() -> None:
    indexed = index_request(WALKTHROUGH_TEXT)
    candidates = [
        CandidateRequirement(
            title="Admin inventory dashboard",
            category="feature",
            classification="Confirmed",
            verbatim_quote="admin dashboard with inventory management",
            rationale="Standard e-commerce backend feature.",
        ),
        CandidateRequirement(
            title="Stripe payment gateway",
            category="feature",
            classification="Confirmed",
            verbatim_quote=None,
            rationale="Assumed payment provider.",
        ),
    ]

    verified = verify_requirements(candidates, indexed)
    assert len(verified) == 2

    for item in verified:
        assert item.original_classification == "Confirmed"
        assert item.classification == "Unclear"
        assert item.verification_status == "unverified"
        assert item.needs_human_review is True
        assert item.span_start is None and item.span_end is None
        assert len(item.guardrail_notes) >= 1


def test_vague_only_quotes_cannot_pass_as_confirmed() -> None:
    indexed = index_request(WALKTHROUGH_TEXT)
    candidates = [
        CandidateRequirement(
            title="Modern visual aesthetic",
            category="constraint",
            classification="Confirmed",
            verbatim_quote="modern",
            rationale="Client asked for modern style.",
        ),
        CandidateRequirement(
            title="Basic e-commerce features",
            category="feature",
            classification="Confirmed",
            verbatim_quote="basic features",
            rationale="Client wants basic features.",
        ),
        CandidateRequirement(
            title="Urgent delivery timeline",
            category="timeline",
            classification="Confirmed",
            verbatim_quote="as soon as possible",
            rationale="Client wants it fast.",
        ),
        CandidateRequirement(
            title="User login and online payments",
            category="feature",
            classification="Confirmed",
            verbatim_quote="user login, and online payments",
            rationale="Explicitly stated capabilities.",
        ),
    ]

    verified = verify_requirements(candidates, indexed)

    # First three must be downgraded from Confirmed -> Unclear
    for vague_item in verified[:3]:
        assert vague_item.verification_status == "exact_match"
        assert vague_item.original_classification == "Confirmed"
        assert vague_item.classification == "Unclear"
        assert vague_item.needs_human_review is True

    # Fourth concrete requirement stays Confirmed
    concrete = verified[3]
    assert concrete.classification == "Confirmed"
    assert concrete.verification_status == "exact_match"
    assert concrete.needs_human_review is False
    assert concrete.retrieved_passage_indices == [1]


def test_missing_item_guardrail() -> None:
    indexed = index_request(WALKTHROUGH_TEXT)
    candidates = [
        CandidateRequirement(
            title="Target launch date",
            category="timeline",
            classification="Missing",
            verbatim_quote=None,
            rationale="No specific launch date mentioned.",
        ),
        CandidateRequirement(
            title="Clothing brand focus",
            category="deliverable",
            classification="Missing",
            verbatim_quote="clothing brand",
            rationale="Accidental quote on Missing classification.",
        ),
    ]

    verified = verify_requirements(candidates, indexed)
    assert verified[0].verification_status == "not_applicable"
    assert verified[0].needs_human_review is False

    assert verified[1].verification_status == "not_applicable"
    assert verified[1].needs_human_review is True
    assert "Missing" in verified[1].guardrail_notes[0]
