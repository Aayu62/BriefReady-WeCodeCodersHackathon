"""Phase 4 unit & Streamlit AppTest suite for the Editorial Workbench UI."""

from __future__ import annotations

import html
import re

from streamlit.testing.v1 import AppTest

from data.sample_requests import SAMPLE_REQUESTS
from src.gap_detector import detect_vague_terms
from src.indexer import index_request
from src.schemas import ChecklistItem, VerifiedRequirement
from src.ui_helpers import (
    build_editable_markdown,
    copy_button_html,
    render_annotated_source_html,
)


def _strip_tags(markup: str) -> str:
    without_br = markup.replace("<br>", "\n")
    plain = re.sub(r"<[^>]+>", "", without_br)
    return html.unescape(plain)


def test_annotated_source_html_preserves_exact_text_and_escapes_html() -> None:
    raw = 'Need a <script>alert(1)</script> modern "e-commerce" site ASAP.'
    indexed = index_request(raw)
    vague = detect_vague_terms(indexed)

    reqs = [
        VerifiedRequirement(
            id="REQ-01",
            title="Modern e-commerce site",
            category="deliverable",
            classification="Confirmed",
            original_classification="Confirmed",
            verbatim_quote='modern "e-commerce" site',
            matched_text='modern "e-commerce" site',
            span_start=raw.index('modern'),
            span_end=raw.index('modern') + len('modern "e-commerce" site'),
            verification_status="exact_match",
            rationale="Explicit deliverable.",
        )
    ]

    rendered = render_annotated_source_html(raw, reqs, vague)
    assert "<script>alert(1)</script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert '<mark class="br-span-unclear"' in rendered
    assert _strip_tags(rendered) == raw


def test_build_editable_markdown_and_copy_button() -> None:
    checklist = [
        ChecklistItem(
            id="CHK-01",
            label="E-commerce website",
            status="Confirmed",
            source_quote="e-commerce website",
            checked=True,
        ),
        ChecklistItem(
            id="CHK-02",
            label="Payment gateway (To be confirmed)",
            status="To be confirmed",
            checked=False,
        ),
    ]
    md = build_editable_markdown(
        project_domain="web_development",
        project_summary="Custom edited summary",
        confirmed_deliverables_text="- E-commerce website",
        confirmed_features_text="",
        constraints_timeline_text="",
        client_resp_text="",
        builder_resp_text="",
        done_criteria_text="",
        open_decisions_text="- Payment gateway",
        checklist=checklist,
    )

    assert "Custom edited summary" in md
    assert "- E-commerce website" in md
    assert "- To be confirmed" in md
    assert "- [x] **Confirmed** — E-commerce website" in md

    btn_html = copy_button_html('Line 1\n"Quoted"', "Copy Brief", "test_btn")
    assert "copyBriefReady_test_btn" in btn_html
    assert "Copy Brief" in btn_html


def test_streamlit_app_end_to_end_workbench(monkeypatch) -> None:
    """Smoke-test app.py via Streamlit AppTest in deterministic offline mode."""
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    at = AppTest.from_file("app.py", default_timeout=15)
    at.run()
    assert not at.exception

    # Default sample text is preloaded in textarea; click Audit Client Request
    audit_buttons = [b for b in at.button if b.label == "Audit Client Request"]
    assert len(audit_buttons) == 1
    audit_buttons[0].click().run()
    assert not at.exception

    # Verify KPI metrics & 3-pane outputs rendered via st.html
    html_blob = "\n".join(el.body for el in at.get("html"))
    assert "1. Client Request (Immutable)" in html_blob
    assert "2. Requirement Audit & Questions" in html_blob
    assert "3. Confirmed-Only Editable Brief" in html_blob
    assert "Confirmed" in html_blob
    assert "Unclear" in html_blob
    # Ensure CSS was injected as <style>, never leaked into visible markdown text
    markdown_blob = "\n".join(m.value for m in at.markdown)
    assert ".stApp {" not in markdown_blob

    # Verify editable brief textareas populated with To be confirmed defaults
    summary_areas = [ta for ta in at.text_area if ta.label == "Project Summary"]
    assert len(summary_areas) == 1
    assert "To be confirmed" in summary_areas[0].value

    # Verify human override button works (e.g., Mark Confirmed on an Unclear item if applicable,
    # or Mark Unclear on a Confirmed item)
    mark_unclear_btns = [b for b in at.button if b.label == "Mark Unclear"]
    assert len(mark_unclear_btns) >= 1
    mark_unclear_btns[0].click().run()
    assert not at.exception

    # Verify Clear button resets input & audit result without StreamlitAPIException
    clear_btns = [b for b in at.button if b.label == "Clear"]
    assert len(clear_btns) == 1
    clear_btns[0].click().run()
    assert not at.exception
    assert at.session_state["request_input"] == ""
    assert at.session_state["audit_result"] is None
