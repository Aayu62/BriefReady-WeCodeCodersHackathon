"""Reusable UI components for BriefReady Editorial Workbench."""

from __future__ import annotations

import html
import streamlit as st

from src.brief_builder import format_questions_for_copy
from src.schemas import AuditResult, VerifiedRequirement
from src.ui.state import (
    get_current_brief_markdown,
    get_selected_questions,
    toggle_requirement_classification,
)
from src.ui_helpers import copy_button_html


def badge_html(label: str) -> str:
    """Render an accessible status chip with both icon and color."""
    if label == "Confirmed":
        return '<span class="br-chip br-chip-confirmed">✓ Confirmed</span>'
    if label == "Unclear":
        return '<span class="br-chip br-chip-unclear">? Unclear</span>'
    return '<span class="br-chip br-chip-missing">✕ Missing</span>'


def render_topbar(model_name: str, has_api_key: bool) -> None:
    """Render the top BriefReady editorial header bar."""
    engine_chip = (
        f'<span class="br-chip br-chip-confirmed">✓ Engine: Gemini ({html.escape(model_name)})</span>'
        if has_api_key
        else '<span class="br-chip br-chip-unclear">? Engine: Offline Heuristic Fallback</span>'
    )
    st.html(
        f"""
        <div class="br-topbar">
          <div>
            <h1 class="br-title">BriefReady</h1>
            <p class="br-subtitle">Analyze first. Clarify second. Build with confidence — turning unstructured client requests into verifiable briefs.</p>
          </div>
          <div class="br-pill-row">
            <span class="br-chip">3-Way Audit</span>
            <span class="br-chip">Verbatim Offsets</span>
            {engine_chip}
          </div>
        </div>
        """
    )


def render_empty_state_steps() -> None:
    """Render a 4-step workflow guide when no audit has been run yet."""
    st.html(
        """
        <div class="br-steps-grid">
          <div class="br-step-card">
            <div class="br-step-num">Step 1 · Paste</div>
            <p class="br-step-title">Drop raw message</p>
            <p class="br-step-desc">Paste a WhatsApp, chat, or email request or pick a sample above.</p>
          </div>
          <div class="br-step-card">
            <div class="br-step-num">Step 2 · Review</div>
            <p class="br-step-title">Check flags & gaps</p>
            <p class="br-step-desc">Inspect verified quotes, vague terms, and domain-missing decisions.</p>
          </div>
          <div class="br-step-card">
            <div class="br-step-num">Step 3 · Clarify</div>
            <p class="br-step-title">Send questions</p>
            <p class="br-step-desc">Pick the high-priority questions you want and copy in one click.</p>
          </div>
          <div class="br-step-card">
            <div class="br-step-num">Step 4 · Export</div>
            <p class="br-step-title">Share clean brief</p>
            <p class="br-step-desc">Edit confirmed scope, keep gaps marked To be confirmed, and export.</p>
          </div>
        </div>
        """
    )


def render_readiness_banner(result: AuditResult) -> None:
    """Answer 'can I start building?' in one clear banner above metrics."""
    high_q = sum(1 for q in result.questions if q.priority == "high")
    review = sum(1 for r in result.requirements if r.needs_human_review)
    if high_q == 0 and review == 0:
        st.success("Ready to build: all core decisions are confirmed.", icon="✅")
    else:
        st.warning(
            f"Not ready: {high_q} high-priority question(s) to send, "
            f"{review} item(s) need your review.",
            icon="⚠️",
        )


def render_top_action_bar(result: AuditResult) -> None:
    """Render immediate top-level actions for copying questions and exporting the brief."""
    v = st.session_state["audit_version"]
    selected_questions = get_selected_questions(result)
    questions_text = format_questions_for_copy(selected_questions)
    export_md = get_current_brief_markdown(result)

    c_info, c_q, c_b = st.columns([2.2, 1.4, 1.4], vertical_alignment="center")
    with c_info:
        st.caption(
            f"**Next action:** {len(selected_questions)} question(s) selected · "
            f"Domain `{result.detected_domain}`"
        )
    with c_q:
        st.html(
            copy_button_html(
                questions_text,
                f"Copy client questions ({len(selected_questions)})",
                f"top_copy_questions_btn_{v}_{len(selected_questions)}",
            ),
            unsafe_allow_javascript=True,
        )
    with c_b:
        st.download_button(
            "Export brief (.md)",
            data=export_md,
            file_name="briefready_draft_brief.md",
            mime="text/markdown",
            use_container_width=True,
            key="top_export_brief_btn",
        )


def render_metric_grid(result: AuditResult) -> None:
    """Render user-friendly editorial telemetry cards."""
    m = result.metrics
    evidence_label = "Yes (100%)" if m.zero_hallucination_passed else "Review Needed"
    st.html(
        f"""
        <div class="br-metric-grid">
          <div class="br-metric-card">
            <div class="br-metric-label">Confirmed</div>
            <div class="br-metric-value" style="color:#1B4332;">{m.confirmed_count}</div>
          </div>
          <div class="br-metric-card">
            <div class="br-metric-label">Unclear</div>
            <div class="br-metric-value" style="color:#92400E;">{m.unclear_count}</div>
          </div>
          <div class="br-metric-card">
            <div class="br-metric-label">Missing Decisions</div>
            <div class="br-metric-value" style="color:#BA1A1A;">{m.missing_decisions_flagged}</div>
          </div>
          <div class="br-metric-card">
            <div class="br-metric-label">Quotes Grounded</div>
            <div class="br-metric-value">{m.citation_validity_rate:.0%}</div>
          </div>
          <div class="br-metric-card">
            <div class="br-metric-label">Evidence-Verified</div>
            <div class="br-metric-value" style="font-size:18px;padding-top:6px;">{evidence_label}</div>
          </div>
        </div>
        """
    )


def render_requirement_card(idx: int, req: VerifiedRequirement, audit_version: int) -> None:
    """Render a native bordered requirement card with progressive disclosure and single toggle button."""
    with st.container(border=True):
        top, badge = st.columns([3.6, 1.4], vertical_alignment="center")
        top.markdown(f"**{req.id} · {req.title}**")
        badge.html(badge_html(req.classification))

        st.caption(f"Category: `{req.category}`")

        if req.matched_text:
            q_cls = "br-quote" if req.classification == "Confirmed" else "br-quote br-quote-unclear"
            st.html(
                f'<div class="{q_cls}">“{html.escape(req.matched_text)}” '
                f'<span class="br-meta">[{html.escape(req.verification_status)} · {req.span_start}:{req.span_end}]</span></div>'
            )
        elif req.verbatim_quote:
            st.html(
                f'<div class="br-quote br-quote-unclear">Unverified quote: “{html.escape(req.verbatim_quote)}”</div>'
            )

        with st.expander("Why this classification", expanded=req.needs_human_review):
            st.caption(req.rationale)
            for note in req.guardrail_notes:
                st.caption(f"⚠ {note}")

        if req.classification != "Missing":
            target = "Unclear" if req.classification == "Confirmed" else "Confirmed"
            btn_label = f"Mark {target}"
            if target == "Confirmed" and req.verification_status not in ("exact_match", "normalized_match"):
                btn_label = "Force Confirmed (Review)"
            st.button(
                btn_label,
                key=f"toggle_{audit_version}_{idx}",
                use_container_width=True,
                on_click=toggle_requirement_classification,
                args=(idx, target),
            )
