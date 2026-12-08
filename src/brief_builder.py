"""Stages 7 & 8: Prioritized client question builder and confirmed-only brief & checklist generator. brief_builder.py"""

from __future__ import annotations

import re
from typing import Optional

from src.schemas import (
    ChecklistItem,
    ClarificationQuestion,
    DraftBrief,
    IndexedRequest,
    MissingDecisionItem,
    PriorityLevel,
    ProjectDomain,
    VagueTermFinding,
    VerifiedRequirement,
)


TBC = "To be confirmed"

_PRIORITY_ORDER: dict[PriorityLevel, int] = {"high": 0, "medium": 1, "low": 2}


def _normalize_question_key(text: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    stopwords = {"what", "which", "who", "will", "you", "do", "we", "the", "a", "an", "for", "your", "this", "is", "are", "to", "of", "in", "on", "or", "and", "be", "can", "could", "please"}
    core = [t for t in tokens if t not in stopwords]
    return " ".join(core[:6])


def build_clarification_questions(
    verified_reqs: list[VerifiedRequirement],
    vague_findings: list[VagueTermFinding],
    missing_decisions: list[MissingDecisionItem],
    max_questions: int = 7,
) -> list[ClarificationQuestion]:
    """
    Synthesize a short, deduplicated, project-blocking-priority list of
    clarification questions ready to send back to the client.
    """
    raw_candidates: list[tuple[PriorityLevel, str, str, str]] = []

    # 1. Domain & core missing-decision blockers (already priority-ranked)
    for gap in missing_decisions:
        impact = (
            "Critical scope/schedule blocker before quoting or starting work"
            if gap.priority == "high"
            else "Required to prevent mid-build assumptions or scope creep"
        )
        raw_candidates.append(
            (gap.priority, gap.suggested_question, gap.title, impact)
        )

    # 2. Unclear requirements extracted & verified (or downgraded by guardrails)
    for req in verified_reqs:
        if req.classification != "Unclear":
            continue
        q_text = req.clarification_needed
        if not q_text:
            phrase = req.matched_text or req.verbatim_quote or req.title
            q_text = f'Could you clarify exact expectations for "{phrase}" ({req.title})?'
        priority: PriorityLevel = (
            "high" if req.category in ("deliverable", "timeline", "responsibility") else "medium"
        )
        impact = (
            "Clarifies ambiguous requirement flagged during verification"
            if req.needs_human_review
            else "Resolves subjective wording before execution"
        )
        raw_candidates.append((priority, q_text, req.title, impact))

    # 3. Missing requirements produced by extractor that may not overlap rule keys
    for req in verified_reqs:
        if req.classification != "Missing":
            continue
        q_text = req.clarification_needed or f"Could you specify your requirements for {req.title}?"
        priority = "high" if req.category in ("deliverable", "timeline", "responsibility") else "medium"
        raw_candidates.append((priority, q_text, req.title, "Resolves omitted project decision"))

    # 4. Vague-term scanner findings not already covered
    for finding in vague_findings:
        raw_candidates.append(
            (
                "medium",
                finding.suggested_question,
                f'Vague phrase: "{finding.matched_text}"',
                "Replaces subjective adjective with measurable criteria",
            )
        )

    # Sort by priority while preserving relative insertion order within same tier
    raw_candidates.sort(key=lambda item: _PRIORITY_ORDER[item[0]])

    seen_topics: list[set[str]] = []
    questions: list[ClarificationQuestion] = []

    for priority, q_text, related_item, impact in raw_candidates:
        q_clean = q_text.strip()
        if not q_clean:
            continue

        topic_tokens = set(_normalize_question_key(f"{related_item} {q_clean}").split())
        # Deduplicate near-identical questions (e.g. "ASAP" vague rule + "target_date" missing rule)
        is_duplicate = False
        for existing in seen_topics:
            if not topic_tokens or not existing:
                continue
            overlap = len(topic_tokens & existing) / max(min(len(topic_tokens), len(existing)), 1)
            if overlap >= 0.6:
                is_duplicate = True
                break
        if is_duplicate:
            continue

        seen_topics.append(topic_tokens)
        questions.append(
            ClarificationQuestion(
                rank=len(questions) + 1,
                priority=priority,
                question=q_clean,
                related_item=related_item,
                blocking_impact=impact,
            )
        )
        if len(questions) >= max_questions:
            break

    return questions


def format_questions_for_copy(questions: list[ClarificationQuestion]) -> str:
    """Format selected prioritized questions sequentially (1..N) for WhatsApp or email."""
    if not questions:
        return "No clarification questions selected."

    lines = [
        "Hi! Before we lock scope and begin work, could you confirm a few quick details?",
        "",
    ]
    for i, q in enumerate(questions, start=1):
        lines.append(f"{i}. {q.question}")
    lines.append("")
    lines.append("Once confirmed, I will update the project brief and share the final timeline.")
    return "\n".join(lines)


def _format_confirmed_entry(req: VerifiedRequirement) -> str:
    return req.title


def _is_client_responsibility(req: VerifiedRequirement) -> bool:
    blob = f"{req.title} {req.matched_text or ''} {req.rationale}".lower()
    return any(
        kw in blob
        for kw in ("client", "they will", "we will", "customer", "marketing lead", "provide", "supply", "send")
    )


def build_draft_brief(
    indexed: IndexedRequest,
    detected_domain: ProjectDomain,
    verified_reqs: list[VerifiedRequirement],
    missing_decisions: list[MissingDecisionItem],
) -> DraftBrief:
    """
    Assemble an assumption-resistant project brief and deliverables checklist
    using strictly verified `Confirmed` items. Every unresolved field is marked
    explicitly as 'To be confirmed'.
    """
    confirmed = [
        r
        for r in verified_reqs
        if r.classification == "Confirmed"
        and r.verification_status in ("exact_match", "normalized_match")
    ]

    deliverables: list[str] = []
    features: list[str] = []
    constraints_timeline: list[str] = []
    client_resp: list[str] = []
    builder_resp: list[str] = []
    done_criteria: list[str] = []

    for req in confirmed:
        entry = _format_confirmed_entry(req)
        if req.category == "deliverable":
            deliverables.append(entry)
        elif req.category == "feature":
            features.append(entry)
        elif req.category in ("constraint", "timeline"):
            constraints_timeline.append(entry)
        elif req.category == "responsibility":
            if _is_client_responsibility(req):
                client_resp.append(entry)
            else:
                builder_resp.append(entry)
        elif req.category == "done_criteria":
            done_criteria.append(entry)
        else:
            features.append(entry)

    # Project summary built strictly from verified deliverables (never invented)
    if deliverables:
        confirmed_titles = "; ".join(
            r.title for r in confirmed if r.category == "deliverable"
        )
        project_summary = f"Confirmed scope covers: {confirmed_titles}. Unresolved parameters remain marked '{TBC}'."
    elif confirmed:
        confirmed_titles = "; ".join(r.title for r in confirmed[:2])
        project_summary = f"Confirmed items identified ({confirmed_titles}); full deliverable scope is {TBC}."
    else:
        project_summary = f"{TBC} — no concrete deliverables could be verified from the request."

    open_decisions: list[str] = []
    seen_open: set[str] = set()
    for req in verified_reqs:
        if req.classification in ("Unclear", "Missing"):
            label = f"{req.title} ({req.classification})"
            if req.title.lower() not in seen_open:
                seen_open.add(req.title.lower())
                open_decisions.append(label)

    for gap in missing_decisions:
        if gap.title.lower() not in seen_open:
            seen_open.add(gap.title.lower())
            open_decisions.append(f"{gap.title} (Missing)")

    # Deliverables & Decisions Checklist
    checklist: list[ChecklistItem] = []
    chk_idx = 1

    for req in confirmed:
        if req.category in ("deliverable", "feature", "timeline", "responsibility", "done_criteria"):
            checklist.append(
                ChecklistItem(
                    id=f"CHK-{chk_idx:02d}",
                    label=req.title,
                    status="Confirmed",
                    source_quote=req.matched_text,
                    checked=True,
                )
            )
            chk_idx += 1

    for req in verified_reqs:
        if req.classification in ("Unclear", "Missing"):
            checklist.append(
                ChecklistItem(
                    id=f"CHK-{chk_idx:02d}",
                    label=f"{req.title} ({TBC})",
                    status=TBC,
                    source_quote=req.matched_text,
                    checked=False,
                )
            )
            chk_idx += 1

    for gap in missing_decisions:
        # Avoid duplicating if already added from Missing reqs
        if any(gap.title.lower() in item.label.lower() for item in checklist):
            continue
        checklist.append(
            ChecklistItem(
                id=f"CHK-{chk_idx:02d}",
                label=f"{gap.title} ({TBC})",
                status=TBC,
                source_quote=None,
                checked=False,
            )
        )
        chk_idx += 1

    return DraftBrief(
        project_summary=project_summary,
        project_domain=detected_domain,
        confirmed_deliverables=deliverables or [TBC],
        confirmed_features=features or [TBC],
        constraints_and_timeline=constraints_timeline or [TBC],
        client_responsibilities=client_resp or [TBC],
        builder_responsibilities=builder_resp or [TBC],
        done_criteria=done_criteria or [TBC],
        open_decisions=open_decisions or ["None — all checked decisions confirmed"],
        checklist=checklist,
    )


def render_brief_markdown(
    brief: DraftBrief,
    questions: Optional[list[ClarificationQuestion]] = None,
    include_sources: bool = False,
) -> str:
    """Render an editable `DraftBrief` and checklist into clean Markdown for export/copy."""

    def _bullets(items: list[str]) -> str:
        return "\n".join(f"- {item}" for item in items) if items else f"- {TBC}"

    sections = [
        "# Project Brief (BriefReady Draft)",
        f"**Domain:** `{brief.project_domain}`",
        "",
        "## Project Summary",
        brief.project_summary,
        "",
        "## Confirmed Deliverables",
        _bullets(brief.confirmed_deliverables),
        "",
        "## Confirmed Features & Scope",
        _bullets(brief.confirmed_features),
        "",
        "## Constraints & Timeline",
        _bullets(brief.constraints_and_timeline),
        "",
        "## Client Responsibilities",
        _bullets(brief.client_responsibilities),
        "",
        "## Builder Responsibilities",
        _bullets(brief.builder_responsibilities),
        "",
        "## Definition of Done",
        _bullets(brief.done_criteria),
        "",
        "## Open Decisions (To be confirmed)",
        _bullets(brief.open_decisions),
        "",
        "## Deliverables Checklist",
    ]

    evidence_lines: list[str] = []
    for item in brief.checklist:
        box = "x" if item.checked else " "
        sections.append(f"- [{box}] **{item.status}** — {item.label}")
        if include_sources and item.source_quote:
            evidence_lines.append(f'- **{item.label}:** `"{item.source_quote}"`')

    if include_sources and evidence_lines:
        sections.extend(["", "## Source Evidence", *evidence_lines])

    if questions:
        sections.extend(["", "## Prioritized Questions for Client"])
        for i, q in enumerate(questions, start=1):
            sections.append(f"{i}. **[{q.priority.upper()}]** {q.question}")

    return "\n".join(sections)
