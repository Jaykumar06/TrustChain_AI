"""Conflicts page — side-by-side comparison cards and Recommended Action callout."""

from __future__ import annotations

import html
import streamlit as st

from trustchain.ui.components import (
    callout_box,
    empty_state,
    format_evidence_value,
    format_field_name,
    format_timestamp,
    page_header,
    status_badge,
)


def _recommended_action_text(conflict) -> str:
    evidences = sorted(conflict.evidences, key=lambda e: e.reliability_score, reverse=True)
    field_label = format_field_name(conflict.field)
    if len(evidences) >= 2:
        best = evidences[0]
        other = evidences[1]
        best_src = format_field_name(best.source)
        other_src = format_field_name(other.source)
        best_val = format_evidence_value(conflict.field, best.value)
        other_val = format_evidence_value(conflict.field, other.value)

        delta_note = ""
        if isinstance(best.value, (int, float)) and isinstance(other.value, (int, float)):
            diff = abs(best.value - other.value)
            delta_note = f" (discrepancy of {format_evidence_value(conflict.field, diff)})"

        return (
            f"Route case to Manual Review. Prioritize {best_src} ({best_val}, "
            f"{best.reliability_score * 100:.0f}% reliability) over {other_src} ({other_val}, "
            f"{other.reliability_score * 100:.0f}% reliability){delta_note}, and request a verified "
            f"supporting statement for {field_label} before final approval."
        )
    return f"Hold for Manual Review and verify {field_label} against primary documentation."


def render_conflicts() -> None:
    """Render side-by-side conflict comparisons and recommended actions."""
    audit = st.session_state.get("audit")
    conflicts = audit.conflicts if audit else []
    header_status = "conflict" if conflicts else ("verified" if audit else None)
    header_label = f"{len(conflicts)} CONFLICT(S)" if conflicts else ("CLEAR" if audit else None)

    page_header(
        "Conflicts",
        "Side-by-side reconciliation of contradictory evidence across data sources.",
        status=header_status,
        badge_label=header_label,
    )

    if "audit" not in st.session_state:
        empty_state(
            "No case loaded",
            "Evaluate a case on New Case (try the 'Income conflict' demo) to inspect source conflicts.",
            icon="○",
        )
        return

    if not conflicts:
        callout_box(
            "No Conflicts Detected",
            "All collected evidence sources are mutually consistent. No manual reconciliation is required.",
            status="green",
        )
        return

    for idx, conflict in enumerate(conflicts, start=1):
        field_label = format_field_name(conflict.field)
        res_status = "verified" if conflict.resolved else "conflict"
        res_label = "RESOLVED" if conflict.resolved else "UNRESOLVED CONFLICT"

        st.markdown(
            f"<div style='display:flex;align-items:center;justify-content:space-between;margin:0.75rem 0 0.25rem 0;'>"
            f"<h3 style='margin:0;'>Conflict #{idx}: {html.escape(field_label)}</h3>"
            f"{status_badge(res_status, label=res_label, size='md')}"
            f"</div>",
            unsafe_allow_html=True,
        )

        evidences = sorted(conflict.evidences, key=lambda e: e.reliability_score, reverse=True)
        if len(evidences) == 2:
            left_ev, right_ev = evidences[0], evidences[1]
            left_rel = left_ev.reliability_score * 100.0
            right_rel = right_ev.reliability_score * 100.0

            st.markdown(
                '<div class="tc-compare-grid">'
                '<div class="tc-compare-card">'
                '<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">'
                f'<span class="tc-kv-label">{html.escape(format_field_name(left_ev.source))} (Higher Reliability)</span>'
                f"{status_badge(left_ev.status, size='sm')}"
                "</div>"
                f'<div class="tc-compare-amount">{html.escape(format_evidence_value(left_ev.field, left_ev.value))}</div>'
                f'<div class="tc-kv-label" style="margin-top:0.4rem;">Source Reliability: {left_rel:.0f}% • {html.escape(format_timestamp(left_ev.timestamp))}</div>'
                f'<div class="tc-bar-track" style="margin-top:0.3rem;"><div class="tc-bar-fill tc-bar-green" style="width:{left_rel:.0f}%;"></div></div>'
                "</div>"
                '<div class="tc-compare-vs">VS</div>'
                '<div class="tc-compare-card">'
                '<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">'
                f'<span class="tc-kv-label">{html.escape(format_field_name(right_ev.source))}</span>'
                f"{status_badge(right_ev.status, size='sm')}"
                "</div>"
                f'<div class="tc-compare-amount">{html.escape(format_evidence_value(right_ev.field, right_ev.value))}</div>'
                f'<div class="tc-kv-label" style="margin-top:0.4rem;">Source Reliability: {right_rel:.0f}% • {html.escape(format_timestamp(right_ev.timestamp))}</div>'
                f'<div class="tc-bar-track" style="margin-top:0.3rem;"><div class="tc-bar-fill tc-bar-amber" style="width:{right_rel:.0f}%;"></div></div>'
                "</div>"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            cols = st.columns(min(len(evidences), 3))
            for i, ev in enumerate(evidences):
                with cols[i % len(cols)]:
                    rel = ev.reliability_score * 100.0
                    st.markdown(
                        '<div class="tc-compare-card">'
                        f'<div class="tc-kv-label">{html.escape(format_field_name(ev.source))}</div>'
                        f'<div class="tc-compare-amount">{html.escape(format_evidence_value(ev.field, ev.value))}</div>'
                        f"{status_badge(ev.status, size='sm')}"
                        f'<div class="tc-kv-label" style="margin-top:0.4rem;">Reliability: {rel:.0f}%</div>'
                        "</div>",
                        unsafe_allow_html=True,
                    )

        callout_box(
            "Recommended Action",
            _recommended_action_text(conflict),
            status="amber",
        )
