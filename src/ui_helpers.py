"""UI helper functions for BriefReady Editorial Workbench (HTML span highlighting, brief editing, clipboard export)."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from typing import Optional

from src.brief_builder import TBC, render_brief_markdown
from src.schemas import (
    ChecklistItem,
    ClarificationQuestion,
    DraftBrief,
    ProjectDomain,
    VagueTermFinding,
    VerifiedRequirement,
)


@dataclass(frozen=True)
class HighlightSpan:
    start: int
    end: int
    kind: str  # "confirmed" | "unclear"
    tooltip: str


def _collect_non_overlapping_spans(
    raw_len: int,
    requirements: list[VerifiedRequirement],
    vague_findings: list[VagueTermFinding],
) -> list[HighlightSpan]:
    """
    Collect character spans from verified requirements and vague-term hits,
    resolving overlaps deterministically (Unclear/vague cues take priority for
    exact subjective words inside broader Confirmed clauses when shorter, or
    earlier spans first without splitting characters).
    """
    candidates: list[HighlightSpan] = []

    for req in requirements:
        if req.classification not in ("Confirmed", "Unclear"):
            continue
        if req.span_start is None or req.span_end is None:
            continue
        if not (0 <= req.span_start < req.span_end <= raw_len):
            continue
        kind = "confirmed" if req.classification == "Confirmed" else "unclear"
        tip = f"[{req.classification}] {req.title} (chars {req.span_start}:{req.span_end})"
        candidates.append(HighlightSpan(req.span_start, req.span_end, kind, tip))

    for vf in vague_findings:
        if not (0 <= vf.span_start < vf.span_end <= raw_len):
            continue
        tip = f"[Unclear / Vague] {vf.term}: {vf.reason} (chars {vf.span_start}:{vf.span_end})"
        candidates.append(HighlightSpan(vf.span_start, vf.span_end, "unclear", tip))

    # Prefer Unclear (vague alert) over Confirmed if exact same start, and shorter
    # specific spans first only when not overlapping; otherwise sort by start, then longer span
    candidates.sort(key=lambda s: (s.start, 0 if s.kind == "unclear" else 1, -(s.end - s.start)))

    accepted: list[HighlightSpan] = []
    cursor = 0
    for span in candidates:
        if span.start >= cursor:
            accepted.append(span)
            cursor = span.end

    return accepted


def render_annotated_source_html(
    raw_text: str,
    requirements: list[VerifiedRequirement],
    vague_findings: list[VagueTermFinding],
) -> str:
    """
    Render immutable `raw_text` as safe HTML with inline Editorial Workbench
    highlights (`#E6F2EC` for Confirmed, `#FEF3C7` for Unclear).
    Preserves every character of `raw_text` verbatim.
    """
    spans = _collect_non_overlapping_spans(len(raw_text), requirements, vague_findings)
    parts: list[str] = []
    pos = 0

    for span in spans:
        if span.start > pos:
            parts.append(html.escape(raw_text[pos : span.start]))

        segment = html.escape(raw_text[span.start : span.end])
        tip = html.escape(span.tooltip, quote=True)
        css_class = "br-span-confirmed" if span.kind == "confirmed" else "br-span-unclear"
        parts.append(f'<mark class="{css_class}" title="{tip}">{segment}</mark>')
        pos = span.end

    if pos < len(raw_text):
        parts.append(html.escape(raw_text[pos:]))

    body_html = "".join(parts).replace("\n", "<br>")
    return f'<div class="br-source-box">{body_html}</div>'


def format_lines_to_text(items: list[str]) -> str:
    """Join brief bullet items into newline-separated text for st.text_area editing."""
    return "\n".join(items) if items else TBC


def parse_text_to_lines(text: str) -> list[str]:
    """Parse edited textarea lines back into non-empty items, defaulting to 'To be confirmed'."""
    lines = [line.strip().lstrip("-•").strip() for line in text.splitlines() if line.strip()]
    return lines if lines else [TBC]


def build_editable_markdown(
    project_domain: ProjectDomain,
    project_summary: str,
    confirmed_deliverables_text: str,
    confirmed_features_text: str,
    constraints_timeline_text: str,
    client_resp_text: str,
    builder_resp_text: str,
    done_criteria_text: str,
    open_decisions_text: str,
    checklist: list[ChecklistItem],
    questions: Optional[list[ClarificationQuestion]] = None,
) -> str:
    """Compile user-edited brief textareas and checklist states into Markdown."""
    edited_brief = DraftBrief(
        project_summary=project_summary.strip() or TBC,
        project_domain=project_domain,
        confirmed_deliverables=parse_text_to_lines(confirmed_deliverables_text),
        confirmed_features=parse_text_to_lines(confirmed_features_text),
        constraints_and_timeline=parse_text_to_lines(constraints_timeline_text),
        client_responsibilities=parse_text_to_lines(client_resp_text),
        builder_responsibilities=parse_text_to_lines(builder_resp_text),
        done_criteria=parse_text_to_lines(done_criteria_text),
        open_decisions=parse_text_to_lines(open_decisions_text),
        checklist=checklist,
    )
    return render_brief_markdown(edited_brief, questions=questions)


def copy_button_html(
    text_to_copy: str,
    button_label: str,
    element_id: str,
    variant: str = "primary",
) -> str:
    """Return a self-contained HTML+JS clipboard copy button styled in BriefReady tokens."""
    payload = json.dumps(text_to_copy)
    bg = "#012D1D" if variant == "primary" else "#FFFFFF"
    fg = "#FFFFFF" if variant == "primary" else "#012D1D"
    border = "#012D1D" if variant == "primary" else "#C1C8C2"
    hover_bg = "#1B4332" if variant == "primary" else "#F3F4F1"

    return f"""
    <div style="margin: 2px 0;">
      <button id="{element_id}" onclick="copyBriefReady_{element_id}()"
        style="
          font-family: 'Recursive', -apple-system, BlinkMacSystemFont, sans-serif;
          font-size: 13px;
          font-weight: 600;
          padding: 8px 14px;
          border-radius: 8px;
          border: 1px solid {border};
          background: {bg};
          color: {fg};
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          gap: 6px;
          transition: background 120ms ease-out;
        "
        onmouseover="this.style.background='{hover_bg}'"
        onmouseout="this.style.background='{bg}'"
      >{html.escape(button_label)}</button>
    </div>
    <script>
      function copyBriefReady_{element_id}() {{
        const text = {payload};
        const btn = document.getElementById('{element_id}');
        const original = btn.innerText;
        navigator.clipboard.writeText(text).then(() => {{
          btn.innerText = 'Copied to clipboard';
          setTimeout(() => {{ btn.innerText = original; }}, 1800);
        }}).catch(() => {{
          const ta = document.createElement('textarea');
          ta.value = text;
          document.body.appendChild(ta);
          ta.select();
          document.execCommand('copy');
          document.body.removeChild(ta);
          btn.innerText = 'Copied to clipboard';
          setTimeout(() => {{ btn.innerText = original; }}, 1800);
        }});
      }}
    </script>
    """
