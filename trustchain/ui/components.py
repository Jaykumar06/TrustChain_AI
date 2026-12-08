"""Reusable UI components for TrustChain AI."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any, Optional, Tuple

import plotly.graph_objects as go
import streamlit as st

from .theme import get_palette

_STATUS_MAP: dict[str, Tuple[str, str, str]] = {
    # Green = verified / passed / APPROVE
    "approve": ("green", "✓", "APPROVE"),
    "verified": ("green", "✓", "VERIFIED"),
    "passed": ("green", "✓", "PASSED"),
    "pass": ("green", "✓", "PASSED"),
    "compliant": ("green", "✓", "COMPLIANT"),
    "repaid": ("green", "✓", "REPAID"),
    # Amber = warning / conflict / MANUAL_REVIEW
    "manual_review": ("amber", "⚠", "MANUAL REVIEW"),
    "warning": ("amber", "⚠", "WARNING"),
    "warn": ("amber", "⚠", "WARNING"),
    "amber": ("amber", "⚠", "WARNING"),
    "conflict": ("amber", "⚠", "CONFLICT"),
    "conflicting": ("amber", "⚠", "CONFLICTING"),
    "unverified": ("amber", "⚠", "UNVERIFIED"),
    "active": ("amber", "⚠", "ACTIVE"),
    # Red = failed / REJECT
    "reject": ("red", "✕", "REJECT"),
    "failed": ("red", "✕", "FAILED"),
    "fail": ("red", "✕", "FAILED"),
    "red": ("red", "✕", "FAILED"),
    "non_compliant": ("red", "✕", "NON-COMPLIANT"),
    "defaulted": ("red", "✕", "DEFAULTED"),
    # Green aliases
    "green": ("green", "✓", "VERIFIED"),
    # Grey = missing / unknown
    "missing": ("grey", "○", "MISSING"),
    "unknown": ("grey", "○", "UNKNOWN"),
    "pending": ("grey", "○", "PENDING"),
}


def resolve_status(status: Optional[str]) -> Tuple[str, str, str]:
    """Return ``(color_key, icon, default_label)`` for a status token."""
    key = (status or "unknown").strip().lower().replace(" ", "_")
    return _STATUS_MAP.get(key, ("grey", "○", (status or "UNKNOWN").upper()))


def status_badge(
    status: Optional[str],
    label: Optional[str] = None,
    size: str = "md",
    render: bool = False,
) -> str:
    """Return (and optionally render) a semantic status chip with icon + label."""
    color_key, icon, default_label = resolve_status(status)
    text = html.escape(label if label is not None else default_label)
    size_cls = f"tc-badge-{size}" if size in {"sm", "md", "lg"} else "tc-badge-md"
    markup = (
        f'<span class="tc-badge {size_cls} tc-status-{color_key}">'
        f'<span aria-hidden="true">{icon}</span>'
        f"<span>{text}</span>"
        f"</span>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
    return markup


def page_header(
    title: str,
    subtitle: str,
    status: Optional[str] = None,
    badge_label: Optional[str] = None,
) -> None:
    """Render a consistent top page header with optional right-aligned status chip."""
    badge_html = status_badge(status, label=badge_label, size="md") if status else ""
    markup = (
        '<div class="tc-page-header">'
        f'<div><h1 class="tc-page-title">{html.escape(title)}</h1>'
        f'<div class="tc-page-subtitle">{html.escape(subtitle)}</div></div>'
        f"<div>{badge_html}</div>"
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def metric_card(
    title: str,
    value: Any,
    subtitle: Optional[str] = None,
    status: Optional[str] = None,
    tooltip: Optional[str] = None,
    badge_label: Optional[str] = None,
    accent: Optional[str] = None,
) -> None:
    """Render a styled KPI / summary card with optional tooltip and status badge."""
    color_key = accent or (resolve_status(status)[0] if status else "teal")
    tooltip_html = (
        f'<span class="tc-tooltip" title="{html.escape(tooltip)}">i</span>'
        if tooltip
        else ""
    )
    badge_block = (
        f'<div class="tc-card-badge-row">{status_badge(status, label=badge_label, size="sm")}</div>'
        if status
        else ""
    )
    subtitle_html = (
        f'<div class="tc-card-subtitle">{html.escape(subtitle)}</div>'
        if subtitle
        else ""
    )
    markup = (
        f'<div class="tc-card tc-card-accent-{color_key}">'
        '<div class="tc-card-header">'
        f'<span class="tc-card-title">{html.escape(title)}</span>'
        f"{tooltip_html}"
        "</div>"
        f'<div class="tc-card-value">{html.escape(str(value))}</div>'
        f"{badge_block}"
        f"{subtitle_html}"
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def format_field_name(field: str) -> str:
    """Turn snake_case field identifiers into readable labels."""
    return field.replace("_", " ").title()


def format_case_id(case_id: str, max_len: int = 28) -> str:
    """Display full custom reference names cleanly, while shortening raw UUIDs."""
    text = str(case_id or "").strip()
    if len(text) == 36 and text.count("-") == 4:
        return f"{text[:8]}…"
    if len(text) > max_len:
        return f"{text[: max_len - 1]}…"
    return text


def format_evidence_value(field: str, value: Any) -> str:
    """Format monetary, score, duration, and boolean values cleanly."""
    if isinstance(value, bool):
        return "Uploaded (Yes)" if value else "Not Uploaded (No)"
    if field in {"monthly_income", "existing_emi"} and isinstance(value, (int, float)):
        return f"₹{value:,.0f}"
    if field == "employment_years" and isinstance(value, (int, float)):
        return f"{value:g} yrs"
    if field == "credit_score" and isinstance(value, (int, float)):
        return f"{int(value)}"
    return str(value)


def format_timestamp(ts: Any) -> str:
    """Format a datetime or ISO timestamp string for display."""
    if isinstance(ts, datetime):
        return ts.strftime("%Y-%m-%d %H:%M UTC")
    if isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return dt.strftime("%Y-%m-%d %H:%M UTC")
        except ValueError:
            return ts
    return str(ts)


def evidence_card(
    field: str,
    value: Any,
    source: str,
    timestamp: Any,
    reliability: float,
    status: str,
) -> None:
    """Render an evidence item card with source, timestamp, reliability bar & badge."""
    pct = max(0.0, min(100.0, float(reliability) * 100.0))
    bar_cls = "tc-bar-green" if pct >= 70 else ("tc-bar-amber" if pct >= 50 else "tc-bar-red")
    badge_html = status_badge(status, size="sm")

    markup = (
        '<div class="tc-evidence-card">'
        '<div class="tc-evidence-top">'
        f'<div class="tc-evidence-field">{html.escape(format_field_name(field))}</div>'
        f"{badge_html}"
        "</div>"
        '<div class="tc-evidence-grid">'
        '<div><div class="tc-kv-label">Observed Value</div>'
        f'<div class="tc-kv-val">{html.escape(format_evidence_value(field, value))}</div></div>'
        '<div><div class="tc-kv-label">Source</div>'
        f'<div class="tc-kv-val">{html.escape(format_field_name(source))}</div></div>'
        '<div><div class="tc-kv-label">Timestamp</div>'
        f'<div class="tc-kv-val">{html.escape(format_timestamp(timestamp))}</div></div>'
        f'<div><div class="tc-kv-label">Reliability ({pct:.0f}%)</div>'
        f'<div class="tc-bar-track"><div class="tc-bar-fill {bar_cls}" style="width:{pct:.0f}%;"></div></div></div>'
        "</div></div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def callout_box(title: str, body: str, status: str = "amber") -> None:
    """Render a semantic callout box with icon and clear hierarchy."""
    color_key, icon, _ = resolve_status(status)
    cls_key = color_key if color_key in {"amber", "green", "red"} else "accent"
    markup = (
        f'<div class="tc-callout tc-callout-{cls_key}">'
        f'<div class="tc-callout-title">{icon} {html.escape(title)}</div>'
        f'<div class="tc-callout-body">{html.escape(body)}</div>'
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def empty_state(title: str, message: str, icon: str = "○") -> None:
    """Render a friendly empty state container."""
    markup = (
        '<div class="tc-empty">'
        f'<div class="tc-empty-icon">{html.escape(icon)}</div>'
        f'<div class="tc-empty-title">{html.escape(title)}</div>'
        f'<div class="tc-empty-body">{html.escape(message)}</div>'
        "</div>"
    )
    st.markdown(markup, unsafe_allow_html=True)


def trust_gauge(score: float, theme_mode: str = "dark") -> None:
    """Render a Plotly radial gauge for the heuristic trust score + disclaimer."""
    palette = get_palette(theme_mode)
    pct = max(0.0, min(100.0, float(score) * 100.0))
    if pct >= 75:
        bar_color = palette["green"]
    elif pct >= 50:
        bar_color = palette["amber"]
    else:
        bar_color = palette["red"]

    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=pct,
            number={"suffix": "%", "valueformat": ".1f", "font": {"size": 28, "color": palette["text"]}},
            title={
                "text": "Trust Score",
                "font": {"size": 15, "color": palette["text_muted"]},
            },
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": palette["border"]},
                "bar": {"color": bar_color, "thickness": 0.68},
                "bgcolor": palette["surface_elevated"],
                "borderwidth": 1,
                "bordercolor": palette["border"],
                "steps": [
                    {"range": [0, 50], "color": "rgba(239, 68, 68, 0.10)"},
                    {"range": [50, 75], "color": "rgba(245, 158, 11, 0.10)"},
                    {"range": [75, 100], "color": "rgba(16, 185, 129, 0.10)"},
                ],
            },
        )
    )
    fig.update_layout(
        height=230,
        margin=dict(l=38, r=38, t=52, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": palette["text"]},
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.markdown(
        '<div class="tc-disclaimer">'
        "<strong>Note:</strong> The trust score is a deterministic heuristic "
        "(completeness × average source reliability × conflict factor), not a calibrated probability."
        "</div>",
        unsafe_allow_html=True,
    )
