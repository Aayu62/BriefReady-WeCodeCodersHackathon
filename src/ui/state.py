"""Session state management, callbacks, and API key resolution for BriefReady UI."""

from __future__ import annotations

import os
from typing import Optional

import streamlit as st

from data.sample_requests import SAMPLE_REQUESTS
from src.brief_builder import build_clarification_questions, build_draft_brief
from src.gap_detector import detect_missing_decisions
from src.pipeline import compute_audit_metrics
from src.schemas import (
    AuditResult,
    ClarificationQuestion,
    ProjectDomain,
    VerifiedRequirement,
)
from src.ui_helpers import build_editable_markdown, format_lines_to_text


DOMAIN_LABELS: dict[str, Optional[ProjectDomain]] = {
    "Auto-detect": None,
    "Web Development": "web_development",
    "UI/UX Design": "ui_ux_design",
    "Print & Editing": "print_editing",
    "General": "general",
}


def resolve_api_key(user_key: str) -> Optional[str]:
    """Resolve Gemini API key from manual override, environment/.env, or st.secrets."""
    if user_key and user_key.strip():
        return user_key.strip()
    env_key = os.getenv("GEMINI_API_KEY")
    if env_key and env_key.strip():
        return env_key.strip()
    try:
        secret_val = st.secrets.get("GEMINI_API_KEY")
        if secret_val and str(secret_val).strip():
            return str(secret_val).strip()
    except Exception:
        pass
    return None


def init_state() -> None:
    """Initialize required session_state keys once."""
    if "request_input" not in st.session_state:
        st.session_state["request_input"] = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]
    if "audit_result" not in st.session_state:
        st.session_state["audit_result"] = None
    if "audit_version" not in st.session_state:
        st.session_state["audit_version"] = 0


def clear_request_callback() -> None:
    """Clear the request textarea safely before widgets re-instantiate."""
    st.session_state["request_input"] = ""
    st.session_state["audit_result"] = None


def load_sample_callback(sample_key: str) -> None:
    """Load the chosen sample request into state before widgets re-instantiate."""
    st.session_state["request_input"] = SAMPLE_REQUESTS[sample_key]["text"]
    st.session_state["audit_result"] = None


def sync_brief_editor_state(result: AuditResult) -> None:
    """Populate editable brief textareas, checklist checkboxes, and question selection."""
    v = st.session_state["audit_version"]
    brief = result.draft_brief
    st.session_state[f"brief_summary_{v}"] = brief.project_summary
    st.session_state[f"brief_deliv_{v}"] = format_lines_to_text(brief.confirmed_deliverables)
    st.session_state[f"brief_feat_{v}"] = format_lines_to_text(brief.confirmed_features)
    st.session_state[f"brief_const_{v}"] = format_lines_to_text(brief.constraints_and_timeline)
    st.session_state[f"brief_client_{v}"] = format_lines_to_text(brief.client_responsibilities)
    st.session_state[f"brief_builder_{v}"] = format_lines_to_text(brief.builder_responsibilities)
    st.session_state[f"brief_done_{v}"] = format_lines_to_text(brief.done_criteria)
    st.session_state[f"brief_open_{v}"] = format_lines_to_text(brief.open_decisions)
    st.session_state[f"include_sources_{v}"] = False
    for item in brief.checklist:
        st.session_state[f"chk_{v}_{item.id}"] = item.checked
    for q in result.questions:
        st.session_state[f"q_{v}_{q.rank}"] = True


def toggle_requirement_classification(req_index: int, new_label: str) -> None:
    """Apply a human reviewer override to Confirmed/Unclear and rebuild the brief & metrics."""
    result: Optional[AuditResult] = st.session_state.get("audit_result")
    if result is None:
        return

    updated_reqs: list[VerifiedRequirement] = []
    for idx, req in enumerate(result.requirements):
        if idx == req_index:
            notes = list(req.guardrail_notes)
            notes.append(f"Human reviewer set classification to {new_label}.")
            updated_reqs.append(
                req.model_copy(
                    update={
                        "classification": new_label,
                        "needs_human_review": False,
                        "guardrail_notes": notes,
                    }
                )
            )
        else:
            updated_reqs.append(req)

    missing_decisions = detect_missing_decisions(
        result.indexed_request, result.detected_domain, updated_reqs
    )
    questions = build_clarification_questions(
        verified_reqs=updated_reqs,
        vague_findings=result.vague_findings,
        missing_decisions=missing_decisions,
    )
    draft_brief = build_draft_brief(
        indexed=result.indexed_request,
        detected_domain=result.detected_domain,
        verified_reqs=updated_reqs,
        missing_decisions=missing_decisions,
    )
    metrics = compute_audit_metrics(
        verified_reqs=updated_reqs,
        vague_count=len(result.vague_findings),
        missing_decisions_count=len(missing_decisions),
    )

    new_result = result.model_copy(
        update={
            "requirements": updated_reqs,
            "missing_decisions": missing_decisions,
            "questions": questions,
            "draft_brief": draft_brief,
            "metrics": metrics,
        }
    )
    st.session_state["audit_result"] = new_result
    st.session_state["audit_version"] += 1
    sync_brief_editor_state(new_result)


def get_selected_questions(result: AuditResult) -> list[ClarificationQuestion]:
    """Return questions currently checked by the user in session state."""
    v = st.session_state["audit_version"]
    return [
        q
        for q in result.questions
        if st.session_state.get(f"q_{v}_{q.rank}", True)
    ]


def get_current_brief_markdown(result: AuditResult) -> str:
    """Compile the latest edited brief & checklist state into Markdown."""
    v = st.session_state["audit_version"]
    brief = result.draft_brief
    updated_checklist = [
        item.model_copy(update={"checked": st.session_state.get(f"chk_{v}_{item.id}", item.checked)})
        for item in brief.checklist
    ]
    selected_questions = get_selected_questions(result)
    include_sources = bool(st.session_state.get(f"include_sources_{v}", False))

    return build_editable_markdown(
        project_domain=result.detected_domain,
        project_summary=st.session_state.get(f"brief_summary_{v}", brief.project_summary),
        confirmed_deliverables_text=st.session_state.get(
            f"brief_deliv_{v}", format_lines_to_text(brief.confirmed_deliverables)
        ),
        confirmed_features_text=st.session_state.get(
            f"brief_feat_{v}", format_lines_to_text(brief.confirmed_features)
        ),
        constraints_timeline_text=st.session_state.get(
            f"brief_const_{v}", format_lines_to_text(brief.constraints_and_timeline)
        ),
        client_resp_text=st.session_state.get(
            f"brief_client_{v}", format_lines_to_text(brief.client_responsibilities)
        ),
        builder_resp_text=st.session_state.get(
            f"brief_builder_{v}", format_lines_to_text(brief.builder_responsibilities)
        ),
        done_criteria_text=st.session_state.get(
            f"brief_done_{v}", format_lines_to_text(brief.done_criteria)
        ),
        open_decisions_text=st.session_state.get(
            f"brief_open_{v}", format_lines_to_text(brief.open_decisions)
        ),
        checklist=updated_checklist,
        questions=selected_questions,
        include_sources=include_sources,
    )
