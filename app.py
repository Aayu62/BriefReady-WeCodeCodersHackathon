"""BriefReady — Evidence-Based Project Brief Review (Streamlit Editorial Workbench)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
import streamlit as st

from data.sample_requests import SAMPLE_REQUESTS
from src.pipeline import run_audit_pipeline
from src.schemas import AuditResult
from src.ui.components import (
    render_empty_state_steps,
    render_metric_grid,
    render_readiness_banner,
    render_top_action_bar,
    render_topbar,
)
from src.ui.panes import (
    render_about_tab,
    render_pipeline_tab,
    render_review_workspace,
    render_source_pane,
)
from src.ui.state import (
    DOMAIN_LABELS,
    clear_request_callback,
    init_state,
    load_sample_callback,
    resolve_api_key,
    sync_brief_editor_state,
)
from src.ui.theme import load_editorial_theme

# Load .env locally if present (ignored in git; Streamlit Cloud uses st.secrets)
load_dotenv(Path(__file__).resolve().parent / ".env")

st.set_page_config(
    page_title="BriefReady — Evidence-Based Project Brief Review",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def main() -> None:
    load_editorial_theme()
    init_state()

    has_env_or_secret = bool(resolve_api_key(""))
    manual_key = st.session_state.get("manual_gemini_key", "")
    resolved_key = resolve_api_key(manual_key)
    model_name = st.session_state.get("gemini_model_name", "gemini-3.5-flash-lite")

    render_topbar(model_name=model_name, has_api_key=bool(resolved_key))

    # Visible inline API Key & Engine setup (always discoverable on first visit)
    api_expander_label = (
        "Gemini API Key & Engine Settings — Connected (click to use your own key)"
        if has_env_or_secret or manual_key.strip()
        else "Add your Gemini API Key (optional — currently running Offline Heuristic mode)"
    )
    with st.expander(api_expander_label, expanded=not bool(resolved_key)):
        k_c1, k_c2, k_c3 = st.columns([2.2, 1.4, 1.4], vertical_alignment="center")
        with k_c1:
            manual_key = st.text_input(
                "Use your own Gemini API Key (session-only, never stored)",
                key="manual_gemini_key",
                type="password",
                placeholder="Paste your AI Studio key (AQ....) or leave blank to use default",
                help="Get a free key from Google AI Studio (aistudio.google.com). Only kept in this browser session.",
            )
        with k_c2:
            model_name = st.text_input(
                "Gemini Model",
                value="gemini-3.5-flash-lite",
                key="gemini_model_name",
            )
        with k_c3:
            enable_entailment = st.checkbox(
                "Semantic entailment guard",
                value=True,
                help="Runs Stage 5b check on Confirmed quotes to catch vague wishes.",
            )
        st.caption(
            "Stateless privacy: client messages and optional API keys are processed in session memory only and never saved to a database."
        )

    resolved_key = resolve_api_key(manual_key)
    result: Optional[AuditResult] = st.session_state.get("audit_result")

    # Collapsible Input Box (auto-collapses after an audit runs so workbench starts higher)
    with st.expander("Client request", expanded=result is None):
        ctrl_c1, ctrl_c2, ctrl_c3 = st.columns([2.4, 1.0, 1.4], vertical_alignment="bottom")
        with ctrl_c1:
            sample_choice = st.selectbox(
                "Sample Client Request",
                options=list(SAMPLE_REQUESTS.keys()),
                index=0,
            )
        with ctrl_c2:
            st.button(
                "Load Sample",
                use_container_width=True,
                on_click=load_sample_callback,
                args=(sample_choice,),
            )
        with ctrl_c3:
            domain_choice = st.selectbox(
                "Project Domain Profile",
                options=list(DOMAIN_LABELS.keys()),
                index=0,
                help="Select a project checklist or leave on Auto-detect.",
            )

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
                on_click=clear_request_callback,
            )

    if run_clicked:
        if not raw_input.strip():
            st.warning("Please paste a client request before running an audit.")
        else:
            with st.spinner("Running extraction, retrieval & verification pipeline..."):
                new_result = run_audit_pipeline(
                    raw_text=raw_input,
                    api_key=resolved_key,
                    domain_override=DOMAIN_LABELS[domain_choice],
                    model_name=model_name.strip() or "gemini-3.5-flash-lite",
                    enable_llm_entailment=enable_entailment,
                    allow_heuristic_fallback=True,
                )
            st.session_state["audit_result"] = new_result
            st.session_state["audit_version"] += 1
            sync_brief_editor_state(new_result)
            st.rerun()

    result = st.session_state.get("audit_result")
    if result is None:
        render_empty_state_steps()
        return

    stage3_log = next((s.summary for s in result.pipeline_trace if s.stage_number == 3), "")
    if "heuristic fallback after Gemini error" in stage3_log:
        st.warning(f"Live Gemini call failed and fell back to deterministic extraction: `{stage3_log}`")

    # User-centric flow: Readiness -> Immediate Top Actions -> Summary Metrics -> 2-Column Workbench
    render_readiness_banner(result)
    render_top_action_bar(result)
    render_metric_grid(result)

    tab_workbench, tab_pipeline, tab_about = st.tabs(
        ["Review Workbench", "9-Stage Pipeline & Telemetry", "How BriefReady Works"]
    )

    with tab_workbench:
        left_col, right_col = st.columns([1.0, 1.65], gap="large")
        with left_col:
            render_source_pane(result)
        with right_col:
            render_review_workspace(result)

    with tab_pipeline:
        render_pipeline_tab(result)

    with tab_about:
        render_about_tab()


if __name__ == "__main__":
    main()
