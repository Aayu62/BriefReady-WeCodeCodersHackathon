"""Phase 4 unit & Streamlit AppTest suite for the Editorial Workbench UI."""

from __future__ import annotations

import html
import re

from streamlit.testing.v1 import AppTest

from src.brief_builder import format_questions_for_copy
from src.gap_detector import detect_vague_terms
from src.indexer import index_request
from src.schemas import ChecklistItem, ClarificationQuestion, VerifiedRequirement
from src.ui_helpers import (
    build_editable_markdown,
    copy_button_html,
    render_annotated_source_html,
)


def _strip_tags_and_refs(markup: str) -> str:
    without_refs = re.sub(r'<sup class="br-ref">.*?</sup>', "", markup)
    without_br = without_refs.replace("<br>", "\n")
    plain = re.sub(r"<[^>]+>", "", without_br)
    return html.unescape(plain)


def test_annotated_source_html_splits_confirmed_around_vague_and_escapes_html() -> None:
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
            span_start=raw.index("modern"),
            span_end=raw.index("modern") + len('modern "e-commerce" site'),
            verification_status="exact_match",
            rationale="Explicit deliverable.",
        )
    ]

    rendered = render_annotated_source_html(raw, reqs, vague)
    assert "<script>alert(1)</script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    # V1 ("modern") must NOT be swallowed by REQ-01; both Unclear V1 and split Confirmed REQ-01 render
    assert '<mark class="br-span-unclear"' in rendered
    assert '<mark class="br-span-confirmed"' in rendered
    assert '<sup class="br-ref">V1</sup>' in rendered
    assert '<sup class="br-ref">REQ-01</sup>' in rendered
    assert _strip_tags_and_refs(rendered) == raw


def test_build_editable_markdown_sources_toggle_and_question_renumbering() -> None:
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
    clean_md = build_editable_markdown(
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
        include_sources=False,
    )
    assert "Custom edited summary" in clean_md
    assert "## Source Evidence" not in clean_md

    with_sources_md = build_editable_markdown(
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
        include_sources=True,
    )
    assert "## Source Evidence" in with_sources_md
    assert '`\"e-commerce website\"`' in with_sources_md

    # Selected questions with non-contiguous ranks renumber sequentially 1, 2
    selected = [
        ClarificationQuestion(
            rank=2,
            priority="high",
            question="Which payment gateway do you prefer?",
            related_item="Payment gateway",
            blocking_impact="Blocker",
        ),
        ClarificationQuestion(
            rank=5,
            priority="medium",
            question="What is your target launch date?",
            related_item="Target date",
            blocking_impact="Schedule",
        ),
    ]
    copied = format_questions_for_copy(selected)
    assert "1. Which payment gateway do you prefer?" in copied
    assert "2. What is your target launch date?" in copied
    assert "5. " not in copied

    btn_html = copy_button_html('Line 1\n"Quoted"', "Copy Brief", "test_btn")
    assert "addEventListener" in btn_html
    assert "onclick=" not in btn_html
    assert 'id="test_btn"' in btn_html


def test_streamlit_app_end_to_end_workbench(monkeypatch) -> None:
    """Smoke-test refactored app.py via Streamlit AppTest in deterministic offline mode."""
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    at = AppTest.from_file("app.py", default_timeout=15)
    at.run()
    assert not at.exception

    # Initial empty state shows visible API key input & 4-step workflow guide
    key_inputs = [ti for ti in at.text_input if "Gemini API Key" in ti.label]
    assert len(key_inputs) == 1
    initial_html = "\n".join(el.body for el in at.get("html"))
    assert "Step 1 · Paste" in initial_html
    assert "Step 4 · Export" in initial_html

    # Click Audit Client Request
    audit_buttons = [b for b in at.button if b.label == "Audit Client Request"]
    assert len(audit_buttons) == 1
    audit_buttons[0].click().run()
    assert not at.exception

    # Verify readiness banner, 2-column readable panes, linked REQ/V badges, and clean CSS injection
    assert len(at.warning) >= 1
    assert "Not ready:" in at.warning[0].value

    html_blob = "\n".join(el.body for el in at.get("html"))
    assert "Original Client Request (Immutable)" in html_blob
    assert "Audit Review & Deliverables" in html_blob
    assert "✓ Confirmed" in html_blob
    assert "? Unclear" in html_blob
    assert "Evidence-Verified" in html_blob
    assert '<sup class="br-ref">' in html_blob
    assert "addEventListener" in html_blob
    markdown_blob = "\n".join(m.value for m in at.markdown)
    assert ".stApp {" not in markdown_blob
    assert "Questions to send to client" in markdown_blob

    # Verify single toggle button works cleanly via on_click without extra rerun errors
    mark_unclear_btns = [b for b in at.button if b.label == "Mark Unclear"]
    assert len(mark_unclear_btns) >= 1
    mark_unclear_btns[0].click().run()
    assert not at.exception

    # Verify Clear button resets input & audit result safely
    clear_btns = [b for b in at.button if b.label == "Clear"]
    assert len(clear_btns) == 1
    clear_btns[0].click().run()
    assert not at.exception
    assert at.session_state["request_input"] == ""
    assert at.session_state["audit_result"] is None
