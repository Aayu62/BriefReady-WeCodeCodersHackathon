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
    label: str


def _subtract_intervals(
    start: int,
    end: int,
    blockers: list[HighlightSpan],
    raw_text: str,
) -> list[tuple[int, int]]:
    """Split `[start, end)` around any overlapping blocker spans."""
    pieces: list[tuple[int, int]] = [(start, end)]
    for blk in blockers:
        next_pieces: list[tuple[int, int]] = []
        for p_start, p_end in pieces:
            # No overlap
            if blk.end <= p_start or blk.start >= p_end:
                next_pieces.append((p_start, p_end))
                continue
            if p_start < blk.start:
                next_pieces.append((p_start, blk.start))
            if blk.end < p_end:
                next_pieces.append((blk.end, p_end))
        pieces = next_pieces

    # Trim pure-whitespace edges so split Confirmed segments look clean
    cleaned: list[tuple[int, int]] = []
    for p_start, p_end in pieces:
        slice_str = raw_text[p_start:p_end]
        if not slice_str.strip():
            continue
        lead = len(slice_str) - len(slice_str.lstrip())
        trail = len(slice_str) - len(slice_str.rstrip())
        cleaned.append((p_start + lead, p_end - trail))
    return cleaned


def _collect_non_overlapping_spans(
    raw_text: str,
    requirements: list[VerifiedRequirement],
    vague_findings: list[VagueTermFinding],
) -> list[HighlightSpan]:
    """
    Collect labeled character spans (`REQ-01`, `V1`, ...) from verified
    requirements and vague-term hits.

    Unclear/vague spans always take visual precedence, and wider Confirmed spans
    are split cleanly around any embedded Unclear span so vague alerts never vanish.
    """
    raw_len = len(raw_text)
    unclear_candidates: list[HighlightSpan] = []
    confirmed_candidates: list[HighlightSpan] = []

    for req in requirements:
        if req.span_start is None or req.span_end is None:
            continue
        if not (0 <= req.span_start < req.span_end <= raw_len):
            continue
        if req.classification == "Unclear":
            tip = f"[Unclear] {req.id}: {req.title} (chars {req.span_start}:{req.span_end})"
            unclear_candidates.append(
                HighlightSpan(req.span_start, req.span_end, "unclear", tip, req.id)
            )
        elif req.classification == "Confirmed":
            tip = f"[Confirmed] {req.id}: {req.title} (chars {req.span_start}:{req.span_end})"
            confirmed_candidates.append(
                HighlightSpan(req.span_start, req.span_end, "confirmed", tip, req.id)
            )

    for i, vf in enumerate(vague_findings, start=1):
        if not (0 <= vf.span_start < vf.span_end <= raw_len):
            continue
        v_label = f"V{i}"
        tip = f"[Unclear / {v_label}] {vf.term}: {vf.reason} (chars {vf.span_start}:{vf.span_end})"
        unclear_candidates.append(
            HighlightSpan(vf.span_start, vf.span_end, "unclear", tip, v_label)
        )

    # Sort unclear spans: earliest first, shorter/more specific first on tie
    unclear_candidates.sort(key=lambda s: (s.start, s.end - s.start))
    accepted_unclear: list[HighlightSpan] = []
    for cand in unclear_candidates:
        # If exact duplicate span (e.g. REQ-03 and V1 on "modern"), merge labels & tooltips
        merged = False
        for idx, existing in enumerate(accepted_unclear):
            if existing.start == cand.start and existing.end == cand.end:
                if cand.label not in existing.label.split("·"):
                    accepted_unclear[idx] = HighlightSpan(
                        start=existing.start,
                        end=existing.end,
                        kind="unclear",
                        tooltip=f"{existing.tooltip} | {cand.tooltip}",
                        label=f"{existing.label}·{cand.label}",
                    )
                merged = True
                break
        if merged:
            continue

        if any(not (cand.end <= ex.start or cand.start >= ex.end) for ex in accepted_unclear):
            continue
        accepted_unclear.append(cand)

    # Split Confirmed spans around all accepted Unclear spans
    confirmed_candidates.sort(key=lambda s: (s.start, -(s.end - s.start)))
    accepted_confirmed: list[HighlightSpan] = []
    for cand in confirmed_candidates:
        blockers = accepted_unclear + accepted_confirmed
        for p_start, p_end in _subtract_intervals(cand.start, cand.end, blockers, raw_text):
            accepted_confirmed.append(
                HighlightSpan(p_start, p_end, "confirmed", cand.tooltip, cand.label)
            )

    combined = accepted_unclear + accepted_confirmed
    combined.sort(key=lambda s: s.start)
    return combined


def render_annotated_source_html(
    raw_text: str,
    requirements: list[VerifiedRequirement],
    vague_findings: list[VagueTermFinding],
) -> str:
    """
    Render immutable `raw_text` as safe HTML with inline Editorial Workbench
    highlights (`#E6F2EC` for Confirmed, `#FEF3C7` for Unclear) and superscript
    cross-reference badges (`REQ-01`, `V1`). Preserves every character of `raw_text`.
    """
    spans = _collect_non_overlapping_spans(raw_text, requirements, vague_findings)
    parts: list[str] = []
    pos = 0

    for span in spans:
        if span.start > pos:
            parts.append(html.escape(raw_text[pos : span.start]))

        segment = html.escape(raw_text[span.start : span.end])
        tip = html.escape(span.tooltip, quote=True)
        css_class = "br-span-confirmed" if span.kind == "confirmed" else "br-span-unclear"
        parts.append(
            f'<mark class="{css_class}" title="{tip}">{segment}'
            f'<sup class="br-ref">{html.escape(span.label)}</sup></mark>'
        )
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
    include_sources: bool = False,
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
    return render_brief_markdown(
        edited_brief,
        questions=questions,
        include_sources=include_sources,
    )


def copy_button_html(
    text_to_copy: str,
    button_label: str,
    element_id: str,
    variant: str = "primary",
) -> str:
    """Return a DOMPurify-safe responsive clipboard copy button using addEventListener."""
    payload = (
        json.dumps(text_to_copy)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    extra_cls = "" if variant == "primary" else " br-copy-btn-secondary"

    return f"""
    <div style="margin: 2px 0; width: 100%;">
      <button id="{element_id}" type="button" class="br-copy-btn{extra_cls}">
        {html.escape(button_label)}
      </button>
    </div>
    <script>
      (function() {{
        const btn = document.getElementById("{element_id}");
        if (!btn) return;
        const text = {payload};
        const original = {json.dumps(button_label)};
        btn.addEventListener("click", function() {{
          const finish = function() {{
            btn.textContent = "✓ Copied to clipboard";
            btn.classList.add("br-copy-btn-copied");
            setTimeout(function() {{
              btn.textContent = original;
              btn.classList.remove("br-copy-btn-copied");
            }}, 1800);
          }};
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(text).then(finish).catch(function() {{
              const ta = document.createElement("textarea");
              ta.value = text;
              ta.style.position = "fixed";
              ta.style.opacity = "0";
              document.body.appendChild(ta);
              ta.focus();
              ta.select();
              document.execCommand("copy");
              document.body.removeChild(ta);
              finish();
            }});
          }} else {{
            const ta = document.createElement("textarea");
            ta.value = text;
            ta.style.position = "fixed";
            ta.style.opacity = "0";
            document.body.appendChild(ta);
            ta.focus();
            ta.select();
            document.execCommand("copy");
            document.body.removeChild(ta);
            finish();
          }}
        }});
      }})();
    </script>
    """
