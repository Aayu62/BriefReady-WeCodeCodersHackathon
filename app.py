"""BriefReady — Evidence-Based Project Brief Review (Streamlit Editorial Workbench)."""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
import streamlit as st

from data.sample_requests import SAMPLE_REQUESTS
from src.brief_builder import (
    TBC,
    build_clarification_questions,
    build_draft_brief,
    format_questions_for_copy,
)
from src.gap_detector import detect_missing_decisions
from src.pipeline import compute_audit_metrics, run_audit_pipeline
from src.schemas import AuditResult, ProjectDomain, VerifiedRequirement
from src.ui_helpers import (
    build_editable_markdown,
    copy_button_html,
    format_lines_to_text,
    render_annotated_source_html,
)

# Load .env locally if present (ignored in git; Streamlit Cloud uses st.secrets)
load_dotenv(Path(__file__).resolve().parent / ".env")

st.set_page_config(
    page_title="BriefReady — Evidence-Based Project Brief Review",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

DOMAIN_LABELS: dict[str, Optional[ProjectDomain]] = {
    "Auto-detect": None,
    "Web Development": "web_development",
    "UI/UX Design": "ui_ux_design",
    "Print & Editing": "print_editing",
    "General": "general",
}


def _inject_editorial_theme() -> None:
    """Apply BriefReady Editorial Workbench tokens from briefready_design_system.md."""
    st.html(
        """
        <style>
          @import url('https://fonts.googleapis.com/css2?family=Chivo+Mono:wght@400;500&family=Fraunces:opsz,wght@9..144,600&family=Recursive:wght@400;500;600;700&display=swap');
          :root {
            --br-primary: #012D1D;
            --br-primary-hover: #1B4332;
            --br-secondary: #AC3400;
            --br-surface: #F9FAF6;
            --br-surface-low: #F3F4F1;
            --br-surface-card: #FFFFFF;
            --br-border: #C1C8C2;
            --br-text: #1A1C1A;
            --br-muted: #414844;
            --br-confirmed-bg: #E6F2EC;
            --br-confirmed-fg: #0E3727;
            --br-unclear-bg: #FEF3C7;
            --br-unclear-fg: #78350F;
            --br-missing-bg: #FFDAD6;
            --br-missing-fg: #93000A;
          }

          html, body, [class*="css"] {
            font-family: 'Recursive', -apple-system, BlinkMacSystemFont, sans-serif;
            color: var(--br-text);
          }

          .stApp {
            background-color: var(--br-surface);
          }

          section[data-testid="stSidebar"] {
            background-color: var(--br-surface-low);
            border-right: 1px solid var(--br-border);
          }

          h1, h2, h3, .br-headline {
            font-family: 'Fraunces', Georgia, serif !important;
            color: var(--br-text);
            letter-spacing: -0.015em;
          }

          .stButton > button[kind="primary"] {
            background-color: var(--br-primary);
            color: #FFFFFF;
            border: 1px solid var(--br-primary);
            border-radius: 8px;
            font-weight: 600;
            transition: background-color 120ms ease-out;
          }
          .stButton > button[kind="primary"]:hover {
            background-color: var(--br-primary-hover);
            border-color: var(--br-primary-hover);
          }
          .stButton > button[kind="secondary"] {
            background-color: #FFFFFF;
            color: var(--br-text);
            border: 1px solid var(--br-border);
            border-radius: 8px;
            font-weight: 600;
          }

          .br-topbar {
            padding: 16px 20px;
            background: var(--br-surface-card);
            border: 1px solid var(--br-border);
            border-radius: 12px;
            margin-bottom: 16px;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
          }
          .br-title {
            font-family: 'Fraunces', Georgia, serif;
            font-size: 28px;
            font-weight: 600;
            color: var(--br-primary);
            margin: 0;
            line-height: 1.15;
          }
          .br-subtitle {
            font-size: 14px;
            color: var(--br-muted);
            margin: 4px 0 0 0;
          }
          .br-pill-row {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            align-items: center;
          }
          .br-chip {
            font-family: 'Chivo Mono', monospace;
            font-size: 12px;
            font-weight: 500;
            padding: 4px 10px;
            border-radius: 9999px;
            border: 1px solid var(--br-border);
            background: var(--br-surface-low);
            color: var(--br-text);
          }
          .br-chip-confirmed {
            background: var(--br-confirmed-bg);
            color: var(--br-confirmed-fg);
            border-color: #B7D9C8;
          }
          .br-chip-unclear {
            background: var(--br-unclear-bg);
            color: var(--br-unclear-fg);
            border-color: #FCD34D;
          }
          .br-chip-missing {
            background: var(--br-missing-bg);
            color: var(--br-missing-fg);
            border-color: #F5B7B4;
          }

          .br-pane-header {
            padding: 10px 14px;
            background: var(--br-surface-low);
            border: 1px solid var(--br-border);
            border-radius: 10px;
            margin-bottom: 12px;
          }
          .br-pane-title {
            font-family: 'Fraunces', Georgia, serif;
            font-size: 18px;
            font-weight: 600;
            margin: 0;
            color: var(--br-text);
          }
          .br-pane-desc {
            font-size: 12px;
            color: var(--br-muted);
            margin: 2px 0 0 0;
          }

          .br-source-box {
            font-family: 'Chivo Mono', monospace;
            font-size: 13px;
            line-height: 1.7;
            background: var(--br-surface-card);
            border: 1px solid var(--br-border);
            border-radius: 10px;
            padding: 16px;
            color: var(--br-text);
            white-space: normal;
            word-break: break-word;
          }
          .br-span-confirmed {
            background: var(--br-confirmed-bg);
            color: var(--br-confirmed-fg);
            padding: 2px 5px;
            border-radius: 6px;
            border-bottom: 2px solid #1B4332;
          }
          .br-span-unclear {
            background: var(--br-unclear-bg);
            color: var(--br-unclear-fg);
            padding: 2px 5px;
            border-radius: 6px;
            border-bottom: 2px solid #92400E;
          }

          .br-card {
            background: var(--br-surface-card);
            border: 1px solid var(--br-border);
            border-radius: 10px;
            padding: 12px 14px;
            margin-bottom: 10px;
          }
          .br-card-top {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 8px;
            margin-bottom: 6px;
          }
          .br-card-title {
            font-weight: 600;
            font-size: 14px;
            color: var(--br-text);
          }
          .br-quote {
            font-family: 'Chivo Mono', monospace;
            font-size: 12px;
            background: var(--br-surface-low);
            border-left: 3px solid var(--br-primary);
            padding: 6px 10px;
            border-radius: 4px;
            margin: 6px 0;
            color: var(--br-text);
          }
          .br-quote-unclear {
            border-left-color: #92400E;
          }
          .br-note {
            font-size: 12px;
            color: var(--br-secondary);
            margin-top: 4px;
          }
          .br-meta {
            font-family: 'Chivo Mono', monospace;
            font-size: 11px;
            color: var(--br-muted);
          }

          .br-metric-grid {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 10px;
            margin-bottom: 16px;
          }
          @media (max-width: 900px) {
            .br-metric-grid {
              grid-template-columns: repeat(2, minmax(0, 1fr));
            }
          }
          .br-metric-card {
            background: var(--br-surface-card);
            border: 1px solid var(--br-border);
            border-radius: 10px;
            padding: 12px 14px;
          }
          .br-metric-label {
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--br-muted);
          }
          .br-metric-value {
            font-family: 'Fraunces', Georgia, serif;
            font-size: 24px;
            font-weight: 600;
            color: var(--br-text);
            margin-top: 2px;
          }
        </style>
        """
    )


def _resolve_api_key(user_key: str) -> Optional[str]:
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


def _init_state() -> None:
    if "request_input" not in st.session_state:
        st.session_state["request_input"] = SAMPLE_REQUESTS["Clothing E-Commerce (WhatsApp)"]["text"]
    if "audit_result" not in st.session_state:
        st.session_state["audit_result"] = None
    if "audit_version" not in st.session_state:
        st.session_state["audit_version"] = 0


def _clear_request_callback() -> None:
    """Clear the request textarea safely before widgets re-instantiate."""
    st.session_state["request_input"] = ""
    st.session_state["audit_result"] = None


def _sync_brief_editor_state(result: AuditResult) -> None:
    """Populate editable brief textareas and checklist checkboxes from an AuditResult."""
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
    for item in brief.checklist:
        st.session_state[f"chk_{v}_{item.id}"] = item.checked


def _toggle_requirement_classification(req_index: int, new_label: str) -> None:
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
    _sync_brief_editor_state(new_result)


def _badge_html(label: str) -> str:
    if label == "Confirmed":
        cls = "br-chip br-chip-confirmed"
    elif label == "Unclear":
        cls = "br-chip br-chip-unclear"
    else:
        cls = "br-chip br-chip-missing"
    return f'<span class="{cls}">{html.escape(label)}</span>'


def main() -> None:
    _inject_editorial_theme()
    _init_state()

    # Sidebar controls
    with st.sidebar:
        st.markdown("### Workbench Controls")
        sample_choice = st.selectbox(
            "Load Sample Client Request",
            options=list(SAMPLE_REQUESTS.keys()),
            index=0,
        )
        if st.button("Load Selected Sample", use_container_width=True):
            st.session_state["request_input"] = SAMPLE_REQUESTS[sample_choice]["text"]
            st.session_state["audit_result"] = None
            st.rerun()

        st.divider()

        domain_choice = st.selectbox(
            "Project Domain Profile",
            options=list(DOMAIN_LABELS.keys()),
            index=0,
            help="Select a project checklist or leave on Auto-detect.",
        )

        st.markdown("#### Gemini Configuration")
        has_env_or_secret = bool(_resolve_api_key(""))
        if has_env_or_secret:
            st.success("API key detected in environment / secrets.", icon="✅")
        else:
            st.info("No server key found. Enter one below or run in offline heuristic mode.")

        manual_key = st.text_input(
            "Override Gemini API Key (optional)",
            type="password",
            placeholder="AQ....",
            help="Processed in session memory only; never stored.",
        )
        model_name = st.text_input("Gemini Model", value="gemini-3.5-flash-lite")
        enable_entailment = st.checkbox(
            "Enable secondary semantic entailment check",
            value=True,
            help="Runs Stage 5b check on Confirmed quotes to catch vague wishes.",
        )

        st.divider()
        st.caption(
            "**Privacy & Human Oversight:** Requests are audited statelessly in your current "
            "session with no database storage. Review all flagged items before sharing with clients."
        )

    resolved_key = _resolve_api_key(manual_key)
    engine_chip = (
        f'<span class="br-chip br-chip-confirmed">Engine: Gemini ({html.escape(model_name)})</span>'
        if resolved_key
        else '<span class="br-chip br-chip-unclear">Engine: Offline Heuristic Fallback</span>'
    )

    # Top Editorial Header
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

    # Request Input Area
    raw_input = st.text_area(
        "Paste Client Request (WhatsApp, Chat, or Email)",
        key="request_input",
        height=130,
        placeholder="Paste the client's exact message here...",
    )

    act_col1, act_col2, _ = st.columns([2, 1, 5])
    with act_col1:
        run_clicked = st.button("Audit Client Request", type="primary", use_container_width=True)
    with act_col2:
        st.button(
            "Clear",
            type="secondary",
            use_container_width=True,
            on_click=_clear_request_callback,
        )

    if run_clicked:
        if not raw_input.strip():
            st.warning("Please paste a client request before running an audit.")
        else:
            with st.spinner("Running 9-stage extraction, retrieval & verification pipeline..."):
                result = run_audit_pipeline(
                    raw_text=raw_input,
                    api_key=resolved_key,
                    domain_override=DOMAIN_LABELS[domain_choice],
                    model_name=model_name.strip() or "gemini-3.5-flash-lite",
                    enable_llm_entailment=enable_entailment,
                    allow_heuristic_fallback=True,
                )
            st.session_state["audit_result"] = result
            st.session_state["audit_version"] += 1
            _sync_brief_editor_state(result)
            st.rerun()

    result: Optional[AuditResult] = st.session_state.get("audit_result")

    if result is None:
        st.info(
            "Paste a client request above (or pick a sample in the sidebar) and click **Audit Client Request** to launch the 3-pane Editorial Workbench."
        )
        return

    # Warn cleanly if fallback ran after a Gemini API error
    stage3_log = next((s.summary for s in result.pipeline_trace if s.stage_number == 3), "")
    if "heuristic fallback after Gemini error" in stage3_log:
        st.warning(f"Live Gemini call failed and fell back to deterministic extraction: `{stage3_log}`")

    m = result.metrics
    zero_label = "Pass (100%)" if m.zero_hallucination_passed else "Review Needed"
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
            <div class="br-metric-label">Citation Validity</div>
            <div class="br-metric-value">{m.citation_validity_rate:.0%}</div>
          </div>
          <div class="br-metric-card">
            <div class="br-metric-label">Zero-Hallucination</div>
            <div class="br-metric-value" style="font-size:18px;padding-top:6px;">{zero_label}</div>
          </div>
        </div>
        """
    )

    tab_workbench, tab_pipeline, tab_about = st.tabs(
        ["Editorial Workbench (3-Pane)", "9-Stage Pipeline & Telemetry", "How BriefReady Works"]
    )

    with tab_workbench:
        pane1, pane2, pane3 = st.columns([1.0, 1.25, 1.25], gap="medium")

        # PANE 1: Immutable Source Text with Inline Span Highlights
        with pane1:
            st.html(
                """
                <div class="br-pane-header">
                  <p class="br-pane-title">1. Client Request (Immutable)</p>
                  <p class="br-pane-desc">Original wording preserved side-by-side with verified quote highlights.</p>
                </div>
                """
            )
            annotated_html = render_annotated_source_html(
                result.indexed_request.raw_text,
                result.requirements,
                result.vague_findings,
            )
            st.html(annotated_html)

            st.html(
                f"""
                <div style="margin-top:10px; display:flex; flex-wrap:wrap; gap:8px; align-items:center;">
                  <span class="br-span-confirmed" style="font-size:12px;">Confirmed span</span>
                  <span class="br-span-unclear" style="font-size:12px;">Unclear / vague span</span>
                  <span class="br-meta">{result.indexed_request.word_count} words · {result.indexed_request.char_count} chars · Domain: {result.detected_domain}</span>
                </div>
                """
            )

            with st.expander("Indexed Segments & Offsets", expanded=False):
                for seg in result.indexed_request.segments:
                    st.markdown(
                        f"`[{seg.index}]` `({seg.start_char}:{seg.end_char})` {seg.text}"
                    )

        # PANE 2: Three-Way Audit, Gaps & Prioritized Client Questions
        with pane2:
            st.html(
                """
                <div class="br-pane-header">
                  <p class="br-pane-title">2. Requirement Audit & Questions</p>
                  <p class="br-pane-desc">Verified classifications, missing decisions, and ranked client questions.</p>
                </div>
                """
            )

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
                quote_html = ""
                if req.matched_text:
                    q_cls = "br-quote" if req.classification == "Confirmed" else "br-quote br-quote-unclear"
                    quote_html = (
                        f'<div class="{q_cls}">“{html.escape(req.matched_text)}” '
                        f'<span class="br-meta">[{req.verification_status} · {req.span_start}:{req.span_end}]</span></div>'
                    )
                elif req.verbatim_quote:
                    quote_html = (
                        f'<div class="br-quote br-quote-unclear">Unverified quote: “{html.escape(req.verbatim_quote)}”</div>'
                    )

                notes_html = "".join(
                    f'<div class="br-note">⚠ {html.escape(n)}</div>' for n in req.guardrail_notes
                )

                st.html(
                    f"""
                    <div class="br-card">
                      <div class="br-card-top">
                        <span class="br-card-title">{html.escape(req.id)} · {html.escape(req.title)}</span>
                        {_badge_html(req.classification)}
                      </div>
                      <div class="br-meta">Category: {html.escape(req.category)}</div>
                      {quote_html}
                      <div style="font-size:13px; color:#414844; margin-top:4px;">{html.escape(req.rationale)}</div>
                      {notes_html}
                    </div>
                    """
                )

                if req.classification != "Missing":
                    btn_col1, btn_col2 = st.columns(2)
                    with btn_col1:
                        if req.classification != "Confirmed":
                            can_confirm = req.verification_status in ("exact_match", "normalized_match")
                            btn_label = "Mark Confirmed" if can_confirm else "Force Confirmed (Review)"
                            if st.button(btn_label, key=f"confirm_{st.session_state['audit_version']}_{idx}", use_container_width=True):
                                _toggle_requirement_classification(idx, "Confirmed")
                                st.rerun()
                    with btn_col2:
                        if req.classification != "Unclear":
                            if st.button("Mark Unclear", key=f"unclear_{st.session_state['audit_version']}_{idx}", use_container_width=True):
                                _toggle_requirement_classification(idx, "Unclear")
                                st.rerun()

            # Missing Decisions & Vague-Term Checklist
            with st.expander(f"Missing Project Decisions ({len(result.missing_decisions)})", expanded=True):
                if not result.missing_decisions:
                    st.caption("No critical missing decisions detected for this domain profile.")
                for gap in result.missing_decisions:
                    st.html(
                        f"""
                        <div class="br-card">
                          <div class="br-card-top">
                            <span class="br-card-title">{html.escape(gap.title)}</span>
                            <span class="br-chip br-chip-missing">{html.escape(gap.priority.upper())} · Missing</span>
                          </div>
                          <div style="font-size:13px; color:#414844;">{html.escape(gap.reason)}</div>
                        </div>
                        """
                    )

            # Prioritized Client Questions + One-Click Copy
            st.markdown("#### Prioritized Questions for Client")
            questions_text = format_questions_for_copy(result.questions)
            for q in result.questions:
                prio_cls = (
                    "br-chip-missing"
                    if q.priority == "high"
                    else ("br-chip-unclear" if q.priority == "medium" else "")
                )
                st.html(
                    f"""
                    <div class="br-card">
                      <div class="br-card-top">
                        <span class="br-card-title">Q{q.rank}. {html.escape(q.question)}</span>
                        <span class="br-chip {prio_cls}">{html.escape(q.priority.upper())}</span>
                      </div>
                      <div class="br-meta">{html.escape(q.related_item)} — {html.escape(q.blocking_impact)}</div>
                    </div>
                    """
                )

            q_copy_col, q_dl_col = st.columns(2)
            with q_copy_col:
                st.html(
                    copy_button_html(questions_text, "Copy Client Questions", "copy_questions_btn"),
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

        # PANE 3: Confirmed-Only Editable Brief & Deliverables Checklist
        with pane3:
            st.html(
                """
                <div class="br-pane-header">
                  <p class="br-pane-title">3. Confirmed-Only Editable Brief</p>
                  <p class="br-pane-desc">Populated solely from verified facts; unresolved fields stay "To be confirmed".</p>
                </div>
                """
            )

            v = st.session_state["audit_version"]
            edited_summary = st.text_area("Project Summary", key=f"brief_summary_{v}", height=78)
            edited_deliv = st.text_area("Confirmed Deliverables", key=f"brief_deliv_{v}", height=88)
            edited_feat = st.text_area("Confirmed Features & Scope", key=f"brief_feat_{v}", height=96)
            edited_const = st.text_area("Constraints & Timeline", key=f"brief_const_{v}", height=78)

            resp_c1, resp_c2 = st.columns(2)
            with resp_c1:
                edited_client_resp = st.text_area("Client Responsibilities", key=f"brief_client_{v}", height=78)
            with resp_c2:
                edited_builder_resp = st.text_area("Builder Responsibilities", key=f"brief_builder_{v}", height=78)

            edited_done = st.text_area("Definition of Done", key=f"brief_done_{v}", height=72)
            edited_open = st.text_area(f"Open Decisions ({TBC})", key=f"brief_open_{v}", height=110)

            st.markdown("#### Deliverables Checklist")
            updated_checklist = []
            for item in result.draft_brief.checklist:
                checked_val = st.checkbox(
                    f"[{item.status}] {item.label}",
                    key=f"chk_{v}_{item.id}",
                )
                updated_checklist.append(item.model_copy(update={"checked": checked_val}))

            export_md = build_editable_markdown(
                project_domain=result.detected_domain,
                project_summary=edited_summary,
                confirmed_deliverables_text=edited_deliv,
                confirmed_features_text=edited_feat,
                constraints_timeline_text=edited_const,
                client_resp_text=edited_client_resp,
                builder_resp_text=edited_builder_resp,
                done_criteria_text=edited_done,
                open_decisions_text=edited_open,
                checklist=updated_checklist,
                questions=result.questions,
            )

            exp_c1, exp_c2 = st.columns(2)
            with exp_c1:
                st.html(
                    copy_button_html(export_md, "Copy Brief (Markdown)", "copy_brief_btn"),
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

            with st.expander("Preview Exported Markdown Brief", expanded=False):
                st.markdown(export_md)

    with tab_pipeline:
        st.markdown("#### 9-Stage Hybrid Retrieval & Deterministic Verification Trace")
        for stage in result.pipeline_trace:
            st.html(
                f"""
                <div class="br-card">
                  <div class="br-card-top">
                    <span class="br-card-title">Stage {stage.stage_number}: {html.escape(stage.stage_name)}</span>
                    <span class="br-chip br-chip-confirmed">Completed</span>
                  </div>
                  <div style="font-size:13px; color:#414844;">{html.escape(stage.summary)}</div>
                </div>
                """
            )

        st.markdown("#### Quality & Integrity Telemetry (Round 1 Section 09)")
        st.json(result.metrics.model_dump())

    with tab_about:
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


if __name__ == "__main__":
    main()
