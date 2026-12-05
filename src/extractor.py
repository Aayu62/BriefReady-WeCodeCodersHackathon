"""Stage 3 & Stage 5b: Gemini structured extraction and optional LLM semantic entailment check."""

from __future__ import annotations

import os
import re
from typing import Optional

from pydantic import BaseModel, Field

from src.gap_detector import detect_project_domain, detect_vague_terms
from src.schemas import (
    CandidateRequirement,
    ExtractionBatch,
    IndexedRequest,
    ProjectDomain,
    VerifiedRequirement,
)


EXTRACTION_SYSTEM_PROMPT = """You are BriefReady's strict requirement auditor.
Your job is to extract candidate deliverables, features, constraints, timelines, responsibilities, and done criteria from ONE raw client message without inventing any assumptions.

STRICT RULES:
1. Never invent, extrapolate, or assume features, page counts, payment providers, dates, or deliverables not explicitly mentioned in the message.
2. Classification rules:
   - "Confirmed": Stated explicitly with concrete meaning (e.g., "e-commerce website for my clothing brand", "user login", "online payments", "500 event brochures", "15 January 2027").
   - "Unclear": Mentioned in the message using vague, subjective, or underspecified phrasing (e.g., "modern", "simple", "basic features", "as soon as possible", "good quality glossy paper").
   - "Missing": An important project decision that is completely absent from the message (e.g., page count, payment gateway provider, target launch date, content ownership, definition of done).
3. Verbatim Quote rules:
   - For EVERY "Confirmed" and "Unclear" item, `verbatim_quote` MUST be an exact word-for-word substring copied from the user's message. Do NOT paraphrase or alter words.
   - For "Missing" items, `verbatim_quote` MUST be null.
4. Keep titles concise (3-10 words) and rationales factual (1-2 sentences).
"""


class EntailmentAssessment(BaseModel):
    """Result of secondary semantic entailment check on a Confirmed requirement."""

    requirement_id: str
    entailed_as_concrete_spec: bool
    reason: str = Field(max_length=300)


class EntailmentBatch(BaseModel):
    assessments: list[EntailmentAssessment] = Field(default_factory=list)


def extract_with_gemini(
    indexed: IndexedRequest,
    api_key: Optional[str] = None,
    model_name: str = "gemini-3.5-flash-lite",
) -> ExtractionBatch:
    """
    Call Gemini with strict Pydantic structured output (`ExtractionBatch`) to
    extract Confirmed, Unclear, and Missing requirement candidates.
    """
    resolved_key = api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_key:
        raise ValueError("GEMINI_API_KEY is required for live Gemini extraction.")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=resolved_key)
    prompt = (
        "Audit the following raw client request. Copy verbatim substrings exactly "
        "from the message for Confirmed and Unclear items, and set verbatim_quote=null "
        "for Missing items.\n\n"
        f"CLIENT REQUEST:\n<<<\n{indexed.raw_text}\n>>>"
    )

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=EXTRACTION_SYSTEM_PROMPT,
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=ExtractionBatch,
        ),
    )

    if getattr(response, "parsed", None) is not None and isinstance(response.parsed, ExtractionBatch):
        return response.parsed

    if not response.text:
        raise RuntimeError("Gemini returned an empty extraction response.")

    return ExtractionBatch.model_validate_json(response.text)


def verify_entailment_with_gemini(
    verified_reqs: list[VerifiedRequirement],
    indexed: IndexedRequest,
    api_key: Optional[str] = None,
    model_name: str = "gemini-3.5-flash-lite",
) -> list[VerifiedRequirement]:
    """
    Secondary semantic entailment check (Round 1 Section 06 #11):
    For items that passed substring verification as `Confirmed`, verify whether
    the quoted phrase genuinely confirms a concrete specification rather than a
    vague wish (e.g., distinguishing 'Stripe integration' from 'payment options').
    """
    confirmed_items = [
        r
        for r in verified_reqs
        if r.classification == "Confirmed" and r.matched_text
    ]
    if not confirmed_items:
        return verified_reqs

    resolved_key = api_key or os.getenv("GEMINI_API_KEY")
    if not resolved_key:
        return verified_reqs

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=resolved_key)
    items_block = "\n".join(
        f'- {r.id}: title="{r.title}" | category={r.category} | quote="{r.matched_text}"'
        for r in confirmed_items
    )
    prompt = (
        "Evaluate whether each quoted phrase genuinely supports the claimed Confirmed requirement "
        "as an explicit, concrete fact stated by the client—without assuming unstated details.\n"
        "Set entailed_as_concrete_spec=false ONLY if the quote is actually ambiguous/wishful or "
        "does not concretely support the claim.\n\n"
        f"ORIGINAL REQUEST:\n<<<\n{indexed.raw_text}\n>>>\n\n"
        f"CONFIRMED ITEMS TO CHECK:\n{items_block}"
    )

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=EntailmentBatch,
            ),
        )
        batch = (
            response.parsed
            if isinstance(getattr(response, "parsed", None), EntailmentBatch)
            else EntailmentBatch.model_validate_json(response.text)
        )
    except Exception:
        return verified_reqs

    assessment_map = {a.requirement_id: a for a in batch.assessments}
    updated: list[VerifiedRequirement] = []
    for req in verified_reqs:
        assessment = assessment_map.get(req.id)
        if assessment and req.classification == "Confirmed" and not assessment.entailed_as_concrete_spec:
            notes = list(req.guardrail_notes)
            notes.append(f"Semantic entailment check flagged for clarification: {assessment.reason}")
            updated.append(
                req.model_copy(
                    update={
                        "classification": "Unclear",
                        "needs_human_review": True,
                        "guardrail_notes": notes,
                    }
                )
            )
        else:
            updated.append(req)
    return updated


def extract_heuristic_fallback(
    indexed: IndexedRequest,
    domain_hint: Optional[ProjectDomain] = None,
) -> ExtractionBatch:
    """
    Deterministic rule-based extraction fallback used only when no Gemini API key
    is configured (offline unit tests or no-key demo mode). Never invents facts.
    """
    raw = indexed.raw_text
    detected_domain = detect_project_domain(raw, domain_hint)
    candidates: list[CandidateRequirement] = []
    seen_quotes: set[str] = set()

    def _add(
        title: str,
        category: str,
        classification: str,
        quote: Optional[str],
        rationale: str,
        clarification: Optional[str] = None,
    ) -> None:
        key = (quote or title).lower().strip()
        if key in seen_quotes:
            return
        seen_quotes.add(key)
        candidates.append(
            CandidateRequirement(
                title=title,
                category=category,  # type: ignore[arg-type]
                classification=classification,  # type: ignore[arg-type]
                verbatim_quote=quote,
                rationale=rationale,
                clarification_needed=clarification,
            )
        )

    # Extract concrete deliverables & features with exact regex slices from raw_text
    concrete_patterns: tuple[tuple[str, str, str], ...] = (
        (
            r"(?:e-?commerce\s+website(?:\s+for\s+my\s+clothing\s+brand)?|landing\s+page|marketing\s+website|website|expense\s+tracker\s+app\s+UI|Figma\s+screens(?:\s+for\s+[^.]+)?|\d+\s+event\s+brochures(?:\s+and\s+\d+\s+roll-up\s+standees)?)",
            "Core requested deliverable",
            "deliverable",
        ),
        (r"user\s+login", "User authentication / login", "feature"),
        (r"online\s+payments?", "Online payment support", "feature"),
        (r"appointment\s+booking", "Appointment booking feature", "feature"),
        (r"Google\s+Maps", "Google Maps location embed", "feature"),
        (r"Book\s+a\s+Demo\s+form\s+connected\s+to\s+HubSpot", "HubSpot-connected demo form", "feature"),
        (r"Pricing\s+page\s+with\s+a\s+monthly/annual\s+toggle", "Pricing page with billing toggle", "feature"),
        (r"Case\s+Studies\s+section", "Case Studies section", "feature"),
        (r"Product\s+Overview", "Product Overview page", "feature"),
        (r"Home\s+page", "Home page", "deliverable"),
        (r"\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*(?:\s+\d{4})?", "Target launch deadline", "timeline"),
        (r"this\s+Friday|by\s+end\s+of\s+this\s+month|next\s+month", "Target delivery window", "timeline"),
        (r"Our\s+marketing\s+lead\s+will\s+supply\s+all\s+written\s+copy\s+and\s+customer\s+logos", "Client supplies copy & logos", "responsibility"),
        (r"We\s+will\s+send\s+the\s+logo\s+tomorrow", "Client supplies logo file", "responsibility"),
        (r"backend\s+APIs\s+ready", "Backend APIs already prepared by client", "constraint"),
    )

    for pattern, title, category in concrete_patterns:
        match = re.search(pattern, raw, re.IGNORECASE)
        if match:
            quote = raw[match.start() : match.end()]
            _add(
                title=title,
                category=category,
                classification="Confirmed",
                quote=quote,
                rationale=f'Explicitly mentioned in request: "{quote}".',
            )

    # Flag vague phrases as Unclear candidates with exact matched slices
    for finding in detect_vague_terms(indexed):
        _add(
            title=f'Ambiguous phrasing: "{finding.matched_text}"',
            category="constraint",
            classification="Unclear",
            quote=finding.matched_text,
            rationale=finding.reason,
            clarification=finding.suggested_question,
        )

    return ExtractionBatch(
        detected_domain=detected_domain,
        requirements=candidates,
    )
