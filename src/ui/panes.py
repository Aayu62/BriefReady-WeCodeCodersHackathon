"""Two-column workbench (Immutable Source + Tabbed Review Workspace) and secondary tabs."""

from __future__ import annotations

import html
import streamlit as st

from src.brief_builder import TBC, format_questions_for_copy
from src.schemas import AuditResult, PriorityLevel
from src.ui.components import badge_html, render_requirement_card
from src.ui.state import get_current_brief_markdown, get_selected_questions
from src.ui_helpers import copy_button_html, render_annotated_source_html


PANE_H = 680


def render_source_pane(result: AuditResult) -> None:
    """Left column: Immutable client request with linked REQ-xx / V-x inline highlights."""
    st.html(
        """
        <div class="br-pane-header">
          <p class="br-pane-title">Original Client Request (Immutable)</p>
          <p class="br-pane-desc">Exact wording preserved side-by-side with linked quote & vague-term badges.</p>
        </div>
        """
    )
    with st.container(height=PANE_H, border=False):
        annotated_html = render_annotated_source_html(
            result.indexed_request.raw_text,
            result.requirements,
            result.vague_findings,
        )
        st.html(annotated_html)

        st.html(
            f"""
            <div style="margin-top:10px; display:flex; flex-wrap:wrap; gap:8px; align-items:center;">
              <span class="br-span-confirmed" style="font-size:12px;">Confirmed<sup class="br-ref">REQ</sup></span>
              <span class="br-span-unclear" style="font-size:12px;">Unclear / Vague<sup class="br-ref">V1</sup></span>
              <span class="br-meta">{result.indexed_request.word_count} words · {result.indexed_request.char_count} chars · Domain: {result.detected_domain}</span>
            </div>
            """
        )

        if result.vague_findings:
            with st.expander(f"Vague wording highlights ({len(result.vague_findings)})", expanded=False):
                for i, vf in enumerate(result.vague_findings, start=1):
                    st.markdown(
                        f"**V{i} · `{vf.matched_text}`** *(chars {vf.span_start}:{vf.span_end})* — {vf.reason}"
                    )

        with st.expander("Indexed segments & offsets", expanded=False):
            for seg in result.indexed_request.segments:
                st.markdown(f"`[{seg.index}]` `({seg.start_char}:{seg.end_char})` {seg.text}")


def _render_questions_and_gaps_tab(result: AuditResult) -> None:
    """Primary action tab: Client questions right at the top, followed by missing decisions."""
    v = st.session_state["audit_version"]

    st.markdown("#### Questions to send to client")
    st.caption("All questions start selected; uncheck any you want to skip and remaining items renumber automatically.")

    priority_sections: tuple[tuple[PriorityLevel, str], ...] = (
        ("high", "High Priority (Blockers)"),
        ("medium", "Medium Priority"),
        ("low", "Low Priority"),
    )
    for prio, heading in priority_sections:
        group = [q for q in result.questions if q.priority == prio]
        if not group:
            continue
        st.markdown(f"**{heading}**")
        for q in group:
            st.checkbox(
                q.question,
                value=st.session_state.get(f"q_{v}_{q.rank}", True),
                key=f"q_{v}_{q.rank}",
                help=f"{q.related_item}: {q.blocking_impact}",
            )

    selected = get_selected_questions(result)
    questions_text = format_questions_for_copy(selected)
    q_copy_col, q_dl_col = st.columns(2)
    with q_copy_col:
        st.html(
            copy_button_html(
                questions_text,
                f"Copy Selected Questions ({len(selected)})",
                f"tab_copy_questions_btn_{v}_{len(selected)}",
            ),
            unsafe_allow_javascript=True,
        )
    with q_dl_col:
        st.download_button(
            "Download Questions (.txt)",
            data=questions_text,
            file_name="briefready_client_questions.txt",
            mime="text/plain",
            use_container_width=True,
        )

    st.divider()
    with st.expander(f"Missing project decisions ({len(result.missing_decisions)})", expanded=True):
        if not result.missing_decisions:
            st.caption("No critical missing decisions detected for this domain profile.")
        for gap in result.missing_decisions:
            with st.container(border=True):
                top, badge = st.columns([3.5, 1.5], vertical_alignment="center")
                top.markdown(f"**{gap.title}**")
                badge.html(
                    f'<span class="br-chip br-chip-missing">✕ {html.escape(gap.priority.upper())}</span>'
                )
                st.caption(gap.reason)


def _render_requirement_audit_tab(result: AuditResult) -> None:
    """Requirement audit tab with filter pills, quotes, rationale, and single toggle button."""
    v = st.session_state["audit_version"]

    filter_opt = st.radio(
        "Filter Audit Items",
        options=["All", "Confirmed", "Unclear", "Missing", "Needs Review"],
        horizontal=True,
        label_visibility="collapsed",
    )

    filtered_reqs = []
    for idx, req in enumerate(result.requirements):
        if filter_opt == "All":
            filtered_reqs.append((idx, req))
        elif filter_opt == "Needs Review" and req.needs_human_review:
            filtered_reqs.append((idx, req))
        elif filter_opt == req.classification:
            filtered_reqs.append((idx, req))

    if not filtered_reqs:
        st.caption("No requirement items match this filter.")

    for idx, req in filtered_reqs:
        render_requirement_card(idx, req, v)


def _render_brief_editor_tab(result: AuditResult) -> None:
    """Confirmed-only editable brief organized into Scope, Terms, Open items & Export."""
    v = st.session_state["audit_version"]
    t_scope, t_terms, t_open, t_export = st.tabs(["Scope", "Terms", "Open items", "Export"])

    with t_scope:
        st.text_area("Project Summary", key=f"brief_summary_{v}", height=90)
        st.text_area("Confirmed Deliverables", key=f"brief_deliv_{v}", height=130)
        st.text_area("Confirmed Features & Scope", key=f"brief_feat_{v}", height=150)

    with t_terms:
        st.text_area("Constraints & Timeline", key=f"brief_const_{v}", height=100)
        resp_c1, resp_c2 = st.columns(2)
        with resp_c1:
            st.text_area("Client Responsibilities", key=f"brief_client_{v}", height=110)
        with resp_c2:
            st.text_area("Builder Responsibilities", key=f"brief_builder_{v}", height=110)
        st.text_area("Definition of Done", key=f"brief_done_{v}", height=90)

    with t_open:
        st.text_area(f"Open Decisions ({TBC})", key=f"brief_open_{v}", height=150)
        st.markdown("#### Deliverables Checklist")
        for item in result.draft_brief.checklist:
            st.checkbox(
                f"[{item.status}] {item.label}",
                key=f"chk_{v}_{item.id}",
            )

    with t_export:
        st.checkbox(
            "Include source quotes (append Evidence section)",
            key=f"include_sources_{v}",
        )
        export_md = get_current_brief_markdown(result)
        exp_c1, exp_c2 = st.columns(2)
        with exp_c1:
            st.html(
                copy_button_html(
                    export_md,
                    "Copy Brief (Markdown)",
                    f"copy_brief_btn_{v}_{len(export_md)}",
                ),
                unsafe_allow_javascript=True,
            )
        with exp_c2:
            st.download_button(
                "Export Markdown Brief (.md)",
                data=export_md,
                file_name="briefready_draft_brief.md",
                mime="text/markdown",
                use_container_width=True,
            )

        st.divider()
        st.markdown("#### Live Brief Preview")
        st.markdown(export_md)


def render_review_workspace(result: AuditResult) -> None:
    """Right column: Spacious 3-tab review area ordered around user actions."""
    st.html(
        """
        <div class="br-pane-header">
          <p class="br-pane-title">Audit Review & Deliverables</p>
          <p class="br-pane-desc">Start by picking questions for your client, verify requirement flags, then export your brief.</p>
        </div>
        """
    )
    with st.container(height=PANE_H, border=False):
        tab_q, tab_audit, tab_brief = st.tabs(
            [
                f"1. Client Questions ({len(result.questions)})",
                f"2. Requirement Audit ({len(result.requirements)})",
                "3. Editable Brief & Export",
            ]
        )
        with tab_q:
            _render_questions_and_gaps_tab(result)
        with tab_audit:
            _render_requirement_audit_tab(result)
        with tab_brief:
            _render_brief_editor_tab(result)


def render_pipeline_tab(result: AuditResult) -> None:
    """Secondary tab: 9-stage trace with real fallback awareness & Section 09 telemetry metrics."""
    st.markdown("#### 9-Stage Hybrid Retrieval & Deterministic Verification Trace")
    for stage in result.pipeline_trace:
        is_fallback = "fallback" in stage.summary.lower()
        chip = (
            '<span class="br-chip br-chip-unclear">? Fallback</span>'
            if is_fallback
            else badge_html("Confirmed").replace("Confirmed", "Completed")
        )
        st.html(
            f"""
            <div class="br-card">
              <div class="br-card-top">
                <span class="br-card-title">Stage {stage.stage_number}: {html.escape(stage.stage_name)}</span>
                {chip}
              </div>
              <div style="font-size:13px; color:#414844;">{html.escape(stage.summary)}</div>
            </div>
            """
        )

    st.markdown("#### Section 09 Integrity Telemetry")
    m = result.metrics
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Citation Validity Rate", f"{m.citation_validity_rate:.0%}", f"{m.verified_citations_count}/{m.total_cited_items} cited")
    c2.metric("Zero-Hallucination Integrity", "Pass" if m.zero_hallucination_passed else "Failed")
    c3.metric("Downgraded by Guardrails", m.downgraded_count)
    c4.metric("Human Review Flags", m.human_review_count)


def render_about_tab() -> None:
    """Secondary tab: concise summary of BriefReady's guarantees."""
    st.markdown(
        """
        ### Why BriefReady?
        Freelancers and small service teams routinely receive project requests over WhatsApp, chat, or email that omit key parameters (page count, payment provider, content ownership, target launch date, or definition of done).

        BriefReady enforces three core guarantees:
        1. **Deterministic Evidence-Backed Classification:** Every `Confirmed` and `Unclear` claim is verified against exact character offsets in the original message; unverified or subjective claims are automatically downgraded and flagged.
        2. **Context-Aware Missing-Decision Detection:** Combines Gemini reasoning with domain checklists (`Web Development`, `UI/UX Design`, `Print & Editing`) to catch omitted blockers early.
        3. **Assumption-Resistant Editable Brief:** Populates the brief strictly from verified facts and labels every unresolved field `To be confirmed`.
        """
    )
