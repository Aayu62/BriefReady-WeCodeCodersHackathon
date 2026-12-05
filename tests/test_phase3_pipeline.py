"""Phase 3 unit tests: question synthesis, confirmed-only brief generation, and 9-stage pipeline."""

from __future__ import annotations

from data.sample_requests import SAMPLE_REQUESTS
from src.brief_builder import (
    TBC,
    build_clarification_questions,
    build_draft_brief,
    format_questions_for_copy,
    render_brief_markdown,
)
from src.pipeline import run_audit_pipeline
from src.schemas import CandidateRequirement, ExtractionBatch, IndexedRequest


def test_pipeline_blocks_hallucinated_and_vague_confirmed_claims_end_to_end() -> None:
    """
    Simulate an LLM returning 2 valid Confirmed claims, 1 vague Confirmed claim,
    and 1 hallucinated Confirmed claim. Verify Stage 5 downgrades the bad ones
    and Stage 8 excludes them from Confirmed brief sections.
    """
    text = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]

    def simulated_llm(_: IndexedRequest) -> ExtractionBatch:
        return ExtractionBatch(
            detected_domain="web_development",
            requirements=[
                CandidateRequirement(
                    title="Clothing brand e-commerce website",
                    category="deliverable",
                    classification="Confirmed",
                    verbatim_quote="e-commerce website for my clothing brand",
                    rationale="Explicit core deliverable.",
                ),
                CandidateRequirement(
                    title="User login and online payments",
                    category="feature",
                    classification="Confirmed",
                    verbatim_quote="user login, and online payments",
                    rationale="Explicitly requested features.",
                ),
                CandidateRequirement(
                    title="Modern visual design",
                    category="constraint",
                    classification="Confirmed",  # Should be downgraded!
                    verbatim_quote="modern",
                    rationale="Subjective adjective.",
                ),
                CandidateRequirement(
                    title="Admin inventory & GST invoicing",
                    category="feature",
                    classification="Confirmed",  # Hallucinated quote -> must be downgraded!
                    verbatim_quote="admin dashboard with GST invoice generator",
                    rationale="Common e-commerce feature.",
                ),
            ],
        )

    result = run_audit_pipeline(raw_text=text, custom_extractor=simulated_llm)

    assert len(result.pipeline_trace) == 9
    assert result.metrics.confirmed_count == 2
    assert result.metrics.unclear_count == 2
    assert result.metrics.downgraded_count == 2
    assert result.metrics.zero_hallucination_passed is True
    assert result.metrics.citation_validity_rate == 0.75  # 3/4 cited quotes verified; 1 hallucinated

    # Confirmed-only brief must NOT contain the hallucinated GST feature or vague modern claim
    brief = result.draft_brief
    confirmed_blob = " ".join(
        brief.confirmed_deliverables
        + brief.confirmed_features
        + brief.constraints_and_timeline
    )
    assert "Clothing brand e-commerce website" in confirmed_blob
    assert "User login and online payments" in confirmed_blob
    assert "GST" not in confirmed_blob
    assert "Modern visual design" not in confirmed_blob

    # Unresolved sections must explicitly carry "To be confirmed"
    assert brief.constraints_and_timeline == [TBC]
    assert brief.client_responsibilities == [TBC]
    assert brief.done_criteria == [TBC]


def test_questions_are_ranked_deduplicated_and_copy_ready(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    text = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]
    result = run_audit_pipeline(raw_text=text, api_key=None)

    questions = result.questions
    assert 1 <= len(questions) <= 7
    assert [q.rank for q in questions] == list(range(1, len(questions) + 1))

    # High-priority questions appear before medium/low
    priorities = [q.priority for q in questions]
    rank_map = {"high": 0, "medium": 1, "low": 2}
    assert [rank_map[p] for p in priorities] == sorted(rank_map[p] for p in priorities)

    copy_msg = format_questions_for_copy(questions)
    assert "1. " in copy_msg
    assert "confirm" in copy_msg.lower()


def test_markdown_export_contains_tbc_and_verified_checklist(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    text = SAMPLE_REQUESTS["Event Brochure & Standees (Print Shop)"]["text"]
    result = run_audit_pipeline(raw_text=text, api_key=None)

    md = render_brief_markdown(result.draft_brief, result.questions)
    assert "# Project Brief (BriefReady Draft)" in md
    assert "**Confirmed**" in md
    assert "**To be confirmed**" in md
    assert "Prioritized Questions for Client" in md


def test_all_five_samples_run_end_to_end_with_zero_hallucinations(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    for name, meta in SAMPLE_REQUESTS.items():
        result = run_audit_pipeline(raw_text=meta["text"], api_key=None)
        assert result.detected_domain == meta["domain_hint"], f"Domain mismatch for {name}"
        assert result.metrics.zero_hallucination_passed is True
        assert result.metrics.citation_validity_rate == 1.0
        assert len(result.questions) >= 1
        assert len(result.draft_brief.checklist) >= 1


def test_gemini_extractor_and_entailment_wiring_with_mock_client(monkeypatch) -> None:
    """Verify google-genai Client structured-output call & entailment downgrade flow."""
    from types import SimpleNamespace
    import google.genai as genai

    from src.extractor import EntailmentAssessment, EntailmentBatch

    text = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]

    call_count = {"n": 0}

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            call_count["n"] += 1
            if call_count["n"] == 1:
                parsed = ExtractionBatch(
                    detected_domain="web_development",
                    requirements=[
                        CandidateRequirement(
                            title="E-commerce website for clothing brand",
                            category="deliverable",
                            classification="Confirmed",
                            verbatim_quote="e-commerce website for my clothing brand",
                            rationale="Explicit deliverable.",
                        ),
                        CandidateRequirement(
                            title="Online payments integration",
                            category="feature",
                            classification="Confirmed",
                            verbatim_quote="online payments",
                            rationale="Mentions online payments.",
                        ),
                    ],
                )
                return SimpleNamespace(parsed=parsed, text=parsed.model_dump_json())

            # Second call: semantic entailment flags "online payments" as needing provider detail
            entailment = EntailmentBatch(
                assessments=[
                    EntailmentAssessment(
                        requirement_id="REQ-01",
                        entailed_as_concrete_spec=True,
                        reason="Explicitly states e-commerce website for clothing brand.",
                    ),
                    EntailmentAssessment(
                        requirement_id="REQ-02",
                        entailed_as_concrete_spec=False,
                        reason="Mentions online payments generally without naming a gateway or flow.",
                    ),
                ]
            )
            return SimpleNamespace(parsed=entailment, text=entailment.model_dump_json())

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key
            self.models = FakeModels()

    monkeypatch.setattr(genai, "Client", FakeClient)

    result = run_audit_pipeline(
        raw_text=text,
        api_key="dummy-test-key",
        enable_llm_entailment=True,
        allow_heuristic_fallback=False,
    )

    assert call_count["n"] == 2
    assert result.metrics.confirmed_count == 1
    assert result.metrics.unclear_count == 1
    assert result.metrics.downgraded_count == 1
    assert result.metrics.zero_hallucination_passed is True
    assert "Semantic entailment check flagged" in result.requirements[1].guardrail_notes[0]

