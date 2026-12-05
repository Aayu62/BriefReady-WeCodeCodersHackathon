"""Stage 9 Orchestrator: End-to-end 9-stage BriefReady requirement audit pipeline."""

from __future__ import annotations

import os
from typing import Callable, Optional

from src.brief_builder import build_clarification_questions, build_draft_brief
from src.extractor import (
    extract_heuristic_fallback,
    extract_with_gemini,
    verify_entailment_with_gemini,
)
from src.gap_detector import (
    detect_missing_decisions,
    detect_project_domain,
    detect_vague_terms,
)
from src.indexer import index_request
from src.retriever import HybridEvidenceRetriever, enrich_requirements_with_retrieval
from src.schemas import (
    AuditMetrics,
    AuditResult,
    ExtractionBatch,
    IndexedRequest,
    PipelineStageLog,
    ProjectDomain,
    VerifiedRequirement,
)
from src.verifier import verify_requirements


def compute_audit_metrics(
    verified_reqs: list[VerifiedRequirement],
    vague_count: int,
    missing_decisions_count: int,
) -> AuditMetrics:
    """Compute Round 1 Section 09 telemetry metrics for the completed audit."""
    confirmed = [r for r in verified_reqs if r.classification == "Confirmed"]
    unclear = [r for r in verified_reqs if r.classification == "Unclear"]
    missing = [r for r in verified_reqs if r.classification == "Missing"]
    downgraded = [r for r in verified_reqs if r.classification != r.original_classification]
    human_review = [r for r in verified_reqs if r.needs_human_review]

    cited_items = [r for r in verified_reqs if r.classification in ("Confirmed", "Unclear")]
    verified_citations = [
        r for r in cited_items if r.verification_status in ("exact_match", "normalized_match")
    ]
    citation_rate = (
        round(len(verified_citations) / len(cited_items), 4) if cited_items else 1.0
    )

    # Zero-Hallucination Integrity: NO Confirmed item may lack an exact/normalized quote
    zero_hallucination_passed = all(
        r.verification_status in ("exact_match", "normalized_match")
        for r in confirmed
    )

    return AuditMetrics(
        total_requirements=len(verified_reqs),
        confirmed_count=len(confirmed),
        unclear_count=len(unclear),
        missing_count=len(missing),
        downgraded_count=len(downgraded),
        human_review_count=len(human_review),
        verified_citations_count=len(verified_citations),
        total_cited_items=len(cited_items),
        citation_validity_rate=citation_rate,
        vague_terms_flagged=vague_count,
        missing_decisions_flagged=missing_decisions_count,
        zero_hallucination_passed=zero_hallucination_passed,
    )


def run_audit_pipeline(
    raw_text: str,
    api_key: Optional[str] = None,
    domain_override: Optional[ProjectDomain] = None,
    model_name: str = "gemini-3.5-flash-lite",
    enable_llm_entailment: bool = True,
    allow_heuristic_fallback: bool = True,
    custom_extractor: Optional[Callable[[IndexedRequest], ExtractionBatch]] = None,
) -> AuditResult:
    """
    Execute all 9 stages of the BriefReady audit workflow on one pasted client message.
    """
    if not raw_text or not raw_text.strip():
        raise ValueError("Client request text cannot be empty.")

    trace: list[PipelineStageLog] = []
    resolved_key = api_key or os.getenv("GEMINI_API_KEY")

    # Stage 1: Immutable Request Input
    trace.append(
        PipelineStageLog(
            stage_number=1,
            stage_name="Request Input",
            summary=f"Captured immutable client request ({len(raw_text)} chars).",
        )
    )

    # Stage 2: Text Indexing & Offset Mapping
    indexed = index_request(raw_text)
    trace.append(
        PipelineStageLog(
            stage_number=2,
            stage_name="Text Indexing",
            summary=f"Segmented into {len(indexed.segments)} spans with character-offset mapping.",
        )
    )

    # Stage 3: AI Extraction (Gemini or fallback/custom extractor)
    used_gemini = False
    if custom_extractor is not None:
        batch = custom_extractor(indexed)
        extraction_source = "custom extractor"
    elif resolved_key:
        try:
            batch = extract_with_gemini(indexed, api_key=resolved_key, model_name=model_name)
            extraction_source = f"Gemini ({model_name})"
            used_gemini = True
        except Exception as exc:
            if not allow_heuristic_fallback:
                raise
            batch = extract_heuristic_fallback(indexed, domain_hint=domain_override)
            detail = " ".join(str(exc).split())[:180]
            extraction_source = f"heuristic fallback after Gemini error ({type(exc).__name__}: {detail})"
    else:
        if not allow_heuristic_fallback:
            raise ValueError("No Gemini API key provided and heuristic fallback is disabled.")
        batch = extract_heuristic_fallback(indexed, domain_hint=domain_override)
        extraction_source = "offline heuristic extractor (no API key)"

    trace.append(
        PipelineStageLog(
            stage_number=3,
            stage_name="AI Extraction",
            summary=f"Extracted {len(batch.requirements)} candidate items via {extraction_source}.",
        )
    )

    # Stage 4: Hybrid Evidence Retrieval (Span + FAISS)
    retriever = HybridEvidenceRetriever(indexed, api_key=resolved_key if used_gemini else None)
    trace.append(
        PipelineStageLog(
            stage_number=4,
            stage_name="Evidence Retrieval",
            summary=f"Initialized hybrid retriever in '{retriever.mode}' mode across {len(indexed.segments)} segments.",
        )
    )

    # Stage 5: Deterministic Verification Layer (+ optional Gemini entailment check)
    verified_reqs = verify_requirements(batch.requirements, indexed)
    if used_gemini and enable_llm_entailment:
        verified_reqs = verify_entailment_with_gemini(
            verified_reqs, indexed, api_key=resolved_key, model_name=model_name
        )
    verified_reqs = enrich_requirements_with_retrieval(verified_reqs, retriever, top_k=2)

    downgraded = sum(1 for r in verified_reqs if r.classification != r.original_classification)
    trace.append(
        PipelineStageLog(
            stage_number=5,
            stage_name="Verification Layer",
            summary=f"Verified {len(verified_reqs)} items deterministically ({downgraded} downgraded by guardrails).",
        )
    )

    # Stage 6: Context-Aware Gap & Vague Audit
    detected_domain = domain_override or detect_project_domain(
        indexed.raw_text, domain_hint=batch.detected_domain
    )
    vague_findings = detect_vague_terms(indexed)
    missing_decisions = detect_missing_decisions(indexed, detected_domain, verified_reqs)
    trace.append(
        PipelineStageLog(
            stage_number=6,
            stage_name="Gap & Vague Audit",
            summary=(
                f"Domain='{detected_domain}'; flagged {len(vague_findings)} vague phrases and "
                f"{len(missing_decisions)} missing project decisions."
            ),
        )
    )

    # Stage 7: Prioritized Question Drafting
    questions = build_clarification_questions(
        verified_reqs=verified_reqs,
        vague_findings=vague_findings,
        missing_decisions=missing_decisions,
    )
    trace.append(
        PipelineStageLog(
            stage_number=7,
            stage_name="Question Drafting",
            summary=f"Ranked {len(questions)} prioritized clarification questions for the client.",
        )
    )

    # Stage 8: Confirmed-Only Brief & Checklist Generation
    draft_brief = build_draft_brief(
        indexed=indexed,
        detected_domain=detected_domain,
        verified_reqs=verified_reqs,
        missing_decisions=missing_decisions,
    )
    trace.append(
        PipelineStageLog(
            stage_number=8,
            stage_name="Brief Generation",
            summary=f"Compiled editable brief with {len(draft_brief.checklist)} checklist items (unresolved marked 'To be confirmed').",
        )
    )

    # Stage 9: Telemetry & Integrity Audit
    metrics = compute_audit_metrics(
        verified_reqs=verified_reqs,
        vague_count=len(vague_findings),
        missing_decisions_count=len(missing_decisions),
    )
    trace.append(
        PipelineStageLog(
            stage_number=9,
            stage_name="Review & Export",
            summary=(
                f"Citation Validity={metrics.citation_validity_rate:.0%}, "
                f"Zero-Hallucination={metrics.zero_hallucination_passed}."
            ),
        )
    )

    return AuditResult(
        indexed_request=indexed,
        detected_domain=detected_domain,
        requirements=verified_reqs,
        vague_findings=vague_findings,
        missing_decisions=missing_decisions,
        questions=questions,
        draft_brief=draft_brief,
        metrics=metrics,
        pipeline_trace=trace,
    )
