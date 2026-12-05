"""Strict Pydantic schemas for BriefReady's 9-stage requirement audit pipeline."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


Classification = Literal["Confirmed", "Unclear", "Missing"]
RequirementCategory = Literal[
    "deliverable",
    "feature",
    "constraint",
    "timeline",
    "responsibility",
    "done_criteria",
    "other",
]
ProjectDomain = Literal[
    "web_development",
    "ui_ux_design",
    "print_editing",
    "general",
]
VerificationStatus = Literal[
    "exact_match",
    "normalized_match",
    "unverified",
    "not_applicable",
]
PriorityLevel = Literal["high", "medium", "low"]


class SentenceSegment(BaseModel):
    """A sentence or line segment indexed with exact raw character offsets."""

    index: int = Field(ge=0)
    text: str
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)


class TextSpanMapping(BaseModel):
    """Maps a normalized character index back to raw character bounds."""

    raw_start: int = Field(ge=0)
    raw_end: int = Field(ge=0)


class IndexedRequest(BaseModel):
    """Immutable original request paired with segments and normalized offset map."""

    raw_text: str
    normalized_text: str
    norm_to_raw: list[TextSpanMapping] = Field(default_factory=list)
    segments: list[SentenceSegment] = Field(default_factory=list)
    char_count: int = Field(ge=0)
    word_count: int = Field(ge=0)


class CandidateRequirement(BaseModel):
    """Raw requirement candidate produced by LLM extraction prior to deterministic checks."""

    title: str = Field(min_length=1, max_length=160)
    category: RequirementCategory = "other"
    classification: Classification
    verbatim_quote: Optional[str] = None
    rationale: str = Field(min_length=1, max_length=500)
    clarification_needed: Optional[str] = None

    @field_validator("verbatim_quote")
    @classmethod
    def normalize_empty_quote(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        stripped = value.strip()
        return stripped if stripped else None


class ExtractionBatch(BaseModel):
    """Structured extraction payload returned by Gemini."""

    detected_domain: ProjectDomain = "general"
    project_summary: Optional[str] = None
    requirements: list[CandidateRequirement] = Field(default_factory=list)


class VerifiedRequirement(BaseModel):
    """Requirement item after deterministic quote, offset, and guardrail verification."""

    id: str
    title: str
    category: RequirementCategory
    classification: Classification
    original_classification: Classification
    verbatim_quote: Optional[str] = None
    matched_text: Optional[str] = None
    span_start: Optional[int] = None
    span_end: Optional[int] = None
    verification_status: VerificationStatus
    rationale: str
    clarification_needed: Optional[str] = None
    needs_human_review: bool = False
    guardrail_notes: list[str] = Field(default_factory=list)
    retrieved_passage_indices: list[int] = Field(default_factory=list)


class VagueTermFinding(BaseModel):
    """A subjective or ambiguous phrase flagged by deterministic vague-term rules."""

    term: str
    matched_text: str
    span_start: int = Field(ge=0)
    span_end: int = Field(ge=0)
    reason: str
    suggested_question: str


class MissingDecisionItem(BaseModel):
    """A critical project decision absent from the request."""

    key: str
    title: str
    domain: ProjectDomain
    priority: PriorityLevel
    reason: str
    suggested_question: str


class ClarificationQuestion(BaseModel):
    """A prioritized, copy-ready question for the client."""

    rank: int = Field(ge=1)
    priority: PriorityLevel
    question: str
    related_item: str
    blocking_impact: str


class ChecklistItem(BaseModel):
    """An item in the deliverables checklist—never fabricated as confirmed."""

    id: str
    label: str
    status: Literal["Confirmed", "To be confirmed"]
    source_quote: Optional[str] = None
    checked: bool = False


class DraftBrief(BaseModel):
    """Confirmed-only editable brief where unresolved fields stay 'To be confirmed'."""

    project_summary: str
    project_domain: ProjectDomain
    confirmed_deliverables: list[str] = Field(default_factory=list)
    confirmed_features: list[str] = Field(default_factory=list)
    constraints_and_timeline: list[str] = Field(default_factory=list)
    client_responsibilities: list[str] = Field(default_factory=list)
    builder_responsibilities: list[str] = Field(default_factory=list)
    done_criteria: list[str] = Field(default_factory=list)
    open_decisions: list[str] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)


class AuditMetrics(BaseModel):
    """Quality and integrity telemetry aligned with Round 1 Section 09 metrics."""

    total_requirements: int = Field(ge=0)
    confirmed_count: int = Field(ge=0)
    unclear_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    downgraded_count: int = Field(ge=0)
    human_review_count: int = Field(ge=0)
    verified_citations_count: int = Field(ge=0)
    total_cited_items: int = Field(ge=0)
    citation_validity_rate: float = Field(ge=0.0, le=1.0)
    vague_terms_flagged: int = Field(ge=0)
    missing_decisions_flagged: int = Field(ge=0)
    zero_hallucination_passed: bool = True


class PipelineStageLog(BaseModel):
    """Auditability record for a single stage in the 9-stage pipeline."""

    stage_number: int = Field(ge=1, le=9)
    stage_name: str
    summary: str


class AuditResult(BaseModel):
    """Complete end-to-end audit output for one pasted client request."""

    indexed_request: IndexedRequest
    detected_domain: ProjectDomain
    requirements: list[VerifiedRequirement] = Field(default_factory=list)
    vague_findings: list[VagueTermFinding] = Field(default_factory=list)
    missing_decisions: list[MissingDecisionItem] = Field(default_factory=list)
    questions: list[ClarificationQuestion] = Field(default_factory=list)
    draft_brief: DraftBrief
    metrics: AuditMetrics
    pipeline_trace: list[PipelineStageLog] = Field(default_factory=list)
