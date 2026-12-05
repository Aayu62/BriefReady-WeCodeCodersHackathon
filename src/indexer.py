"""Stage 1 & 2: Immutable request indexing, sentence segmentation, and offset-preserving normalization."""

from __future__ import annotations

import re
from src.schemas import IndexedRequest, SentenceSegment, TextSpanMapping


_CHAR_REPLACEMENTS: dict[str, str] = {
    "\u201c": '"',  # left double smart quote
    "\u201d": '"',  # right double smart quote
    "\u201e": '"',
    "\u2018": "'",  # left single smart quote
    "\u2019": "'",  # right single smart quote
    "\u2013": "-",  # en dash
    "\u2014": "-",  # em dash
    "\u00a0": " ",  # non-breaking space
    "\u200b": "",   # zero-width space
}


def normalize_with_offsets(raw_text: str) -> tuple[str, list[TextSpanMapping]]:
    """
    Normalize whitespace and typographic punctuation while preserving exact
    character-span mappings back to `raw_text`.
    """
    norm_chars: list[str] = []
    norm_to_raw: list[TextSpanMapping] = []

    i = 0
    n = len(raw_text)
    in_whitespace = False

    while i < n:
        ch = raw_text[i]
        mapped = _CHAR_REPLACEMENTS.get(ch, ch)

        # Skip zero-width removals
        if mapped == "":
            i += 1
            continue

        if mapped.isspace():
            if not norm_chars:
                # Trim leading whitespace in normalized form
                i += 1
                continue
            if not in_whitespace:
                start = i
                while i + 1 < n and _CHAR_REPLACEMENTS.get(raw_text[i + 1], raw_text[i + 1]).isspace():
                    i += 1
                norm_chars.append(" ")
                norm_to_raw.append(TextSpanMapping(raw_start=start, raw_end=i + 1))
                in_whitespace = True
        else:
            norm_chars.append(mapped)
            norm_to_raw.append(TextSpanMapping(raw_start=i, raw_end=i + 1))
            in_whitespace = False

        i += 1

    # Trim trailing space if present
    if norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        norm_to_raw.pop()

    return "".join(norm_chars), norm_to_raw


def segment_sentences(raw_text: str) -> list[SentenceSegment]:
    """
    Split `raw_text` into sentence/line segments while preserving exact character
    offsets (`start_char`, `end_char`) into `raw_text`.
    """
    if not raw_text or not raw_text.strip():
        return []

    segments: list[SentenceSegment] = []
    # Split on line breaks or sentence-ending punctuation followed by whitespace.
    boundary_pattern = re.compile(r"(?:\r?\n)+|(?<=[.!?])\s+")

    cursor = 0
    seg_idx = 0
    for match in boundary_pattern.finditer(raw_text):
        chunk = raw_text[cursor : match.start()]
        if chunk.strip():
            leading = len(chunk) - len(chunk.lstrip())
            trailing = len(chunk) - len(chunk.rstrip())
            start_char = cursor + leading
            end_char = match.start() - trailing
            segments.append(
                SentenceSegment(
                    index=seg_idx,
                    text=raw_text[start_char:end_char],
                    start_char=start_char,
                    end_char=end_char,
                )
            )
            seg_idx += 1
        cursor = match.end()

    # Handle final trailing chunk
    if cursor < len(raw_text):
        chunk = raw_text[cursor:]
        if chunk.strip():
            leading = len(chunk) - len(chunk.lstrip())
            trailing = len(chunk) - len(chunk.rstrip())
            start_char = cursor + leading
            end_char = len(raw_text) - trailing
            segments.append(
                SentenceSegment(
                    index=seg_idx,
                    text=raw_text[start_char:end_char],
                    start_char=start_char,
                    end_char=end_char,
                )
            )

    return segments


def index_request(raw_text: str) -> IndexedRequest:
    """Create an immutable `IndexedRequest` with normalized offset maps and sentence spans."""
    normalized_text, norm_to_raw = normalize_with_offsets(raw_text)
    segments = segment_sentences(raw_text)
    words = re.findall(r"\S+", raw_text)

    return IndexedRequest(
        raw_text=raw_text,
        normalized_text=normalized_text,
        norm_to_raw=norm_to_raw,
        segments=segments,
        char_count=len(raw_text),
        word_count=len(words),
    )
