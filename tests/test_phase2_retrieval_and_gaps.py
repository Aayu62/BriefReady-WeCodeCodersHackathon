"""Phase 2 unit tests: hybrid Span + FAISS retrieval, vague-term scanner, and domain gap checklists."""

from __future__ import annotations

from data.sample_requests import SAMPLE_REQUESTS
from src.gap_detector import (
    detect_missing_decisions,
    detect_project_domain,
    detect_vague_terms,
)
from src.indexer import index_request
from src.retriever import HybridEvidenceRetriever, enrich_requirements_with_retrieval
from src.schemas import CandidateRequirement
from src.verifier import verify_requirements


def test_span_mode_for_short_messages() -> None:
    text = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]
    indexed = index_request(text)
    retriever = HybridEvidenceRetriever(indexed, api_key=None)

    assert retriever.mode == "span"
    hits = retriever.retrieve("user login and online payments", top_k=2)
    assert len(hits) == 2
    assert hits[0].retrieval_mode == "span"
    assert "user login" in hits[0].text.lower()


def test_faiss_tfidf_mode_for_long_multi_paragraph_brief(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    text = SAMPLE_REQUESTS["B2B SaaS Multi-Paragraph Rebuild (Email)"]["text"]
    indexed = index_request(text)
    retriever = HybridEvidenceRetriever(indexed, api_key=None, force_faiss=False)

    assert len(indexed.segments) > 4
    assert retriever.mode == "faiss_tfidf"

    hits = retriever.retrieve("Book a Demo form connected to HubSpot", top_k=2)
    assert len(hits) == 2
    assert hits[0].retrieval_mode == "faiss_tfidf"
    assert "HubSpot" in hits[0].text
    assert hits[0].score > 0


def test_enrich_unverified_requirements_with_candidate_passages(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    text = SAMPLE_REQUESTS["B2B SaaS Multi-Paragraph Rebuild (Email)"]["text"]
    indexed = index_request(text)
    retriever = HybridEvidenceRetriever(indexed, api_key=None)

    # Simulate an LLM paraphrasing instead of quoting verbatim
    candidates = [
        CandidateRequirement(
            title="HubSpot CRM demo lead form",
            category="feature",
            classification="Confirmed",
            verbatim_quote="HubSpot lead capture form",  # paraphrased -> unverified
            rationale="Client mentioned HubSpot form.",
        )
    ]
    verified = verify_requirements(candidates, indexed)
    assert verified[0].verification_status == "unverified"
    assert verified[0].retrieved_passage_indices == []

    enriched = enrich_requirements_with_retrieval(verified, retriever, top_k=2)
    assert len(enriched[0].retrieved_passage_indices) >= 1
    top_idx = enriched[0].retrieved_passage_indices[0]
    assert "HubSpot" in indexed.segments[top_idx].text


def test_detect_vague_terms_with_exact_character_offsets() -> None:
    text = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]
    indexed = index_request(text)
    findings = detect_vague_terms(indexed)

    matched_phrases = [f.matched_text.lower() for f in findings]
    assert "modern" in matched_phrases
    assert "as soon as possible" in matched_phrases
    assert "basic features" in matched_phrases

    for f in findings:
        assert indexed.raw_text[f.span_start : f.span_end] == f.matched_text


def test_domain_detection_across_samples() -> None:
    assert (
        detect_project_domain(SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"])
        == "web_development"
    )
    assert (
        detect_project_domain(SAMPLE_REQUESTS["Fintech Mobile App Redesign (Email)"]["text"])
        == "ui_ux_design"
    )
    assert (
        detect_project_domain(SAMPLE_REQUESTS["Event Brochure & Standees (Print Shop)"]["text"])
        == "print_editing"
    )


def test_missing_decision_checklists_web_and_print() -> None:
    # 1. Clothing E-Commerce misses page count, payment gateway, concrete date, content ownership
    ecom_indexed = index_request(SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"])
    ecom_missing = detect_missing_decisions(ecom_indexed, "web_development")
    ecom_keys = {m.key for m in ecom_missing}
    assert {"page_count_sitemap", "payment_gateway", "target_date", "content_ownership"}.issubset(
        ecom_keys
    )

    # 2. Print Shop specifies "500 event brochures and 4 roll-up standees" + "this Friday",
    #    so print_quantity and target_date are satisfied, while dimensions, paper GSM, and artwork remain missing.
    print_indexed = index_request(SAMPLE_REQUESTS["Event Brochure & Standees (Print Shop)"]["text"])
    print_missing = detect_missing_decisions(print_indexed, "print_editing")
    print_keys = {m.key for m in print_missing}
    assert "print_dimensions" in print_keys
    assert "paper_gsm_finish" in print_keys
    assert "artwork_readiness" in print_keys
    assert "print_quantity" not in print_keys
    assert "target_date" not in print_keys


def test_missing_decisions_respects_present_deadline_and_ownership() -> None:
    saas_indexed = index_request(SAMPLE_REQUESTS["B2B SaaS Multi-Paragraph Rebuild (Email)"]["text"])
    saas_missing = detect_missing_decisions(saas_indexed, "web_development")
    saas_keys = {m.key for m in saas_missing}

    # "15 January 2027" + "marketing lead will supply all written copy and customer logos" + named pages
    assert "target_date" not in saas_keys
    assert "content_ownership" not in saas_keys
    assert "page_count_sitemap" not in saas_keys
    # Budget and done criteria are still omitted
    assert "done_criteria" in saas_keys
    assert "budget_range" in saas_keys
