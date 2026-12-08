"""Centralized theme loader and palette tokens for TrustChain AI."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import streamlit as st

CSS_PATH = Path(__file__).resolve().parent / "styles.css"

THEME_PALETTES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg": "#0B1120",
        "surface": "#111827",
        "surface_elevated": "#182235",
        "border": "#243247",
        "text": "#F1F5F9",
        "text_muted": "#94A3B8",
        "accent": "#14B8A6",
        "green": "#10B981",
        "amber": "#F59E0B",
        "red": "#EF4444",
        "grey": "#94A3B8",
    },
    "light": {
        "bg": "#F8FAFC",
        "surface": "#FFFFFF",
        "surface_elevated": "#F1F5F9",
        "border": "#E2E8F0",
        "text": "#0F172A",
        "text_muted": "#475569",
        "accent": "#0F766E",
        "green": "#059669",
        "amber": "#B45309",
        "red": "#DC2626",
        "grey": "#475569",
    },
}


def get_palette(theme_mode: str) -> Dict[str, str]:
    """Return active color palette dictionary for Plotly/Matplotlib charts."""
    return THEME_PALETTES["light" if theme_mode == "light" else "dark"]


def apply_theme(theme_mode: str = "dark") -> None:
    """Inject the centralized stylesheet and optional light-theme marker."""
    css_text = CSS_PATH.read_text(encoding="utf-8")
    marker = '<div class="tc-light-marker" style="display:none"></div>' if theme_mode == "light" else ""
    st.markdown(f"<style>{css_text}</style>{marker}", unsafe_allow_html=True)
