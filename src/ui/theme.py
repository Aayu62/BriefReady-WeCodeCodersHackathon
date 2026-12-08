"""Theme loader for BriefReady Editorial Workbench."""

from __future__ import annotations

from pathlib import Path
import streamlit as st


_CSS_PATH = Path(__file__).resolve().parents[2] / "assets" / "theme.css"


def load_editorial_theme() -> None:
    """Inject BriefReady Editorial Workbench CSS via st.html."""
    css = _CSS_PATH.read_text(encoding="utf-8")
    st.html(f"<style>\n{css}\n</style>")
