"""Evidence Viewer page — structured evidence cards & enriched reliability table."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from trustchain.ui.components import (
    empty_state,
    evidence_card,
    format_evidence_value,
    format_field_name,
    format_timestamp,
    metric_card,
    page_header,
    resolve_status,
)


def render_evidence_viewer() -> None:
    """Render the Evidence Viewer page with reliability bars and status chips."""
    page_header(
        "Evidence Viewer",
        "Inspect every extracted data point, its provenance, reliability score, and verification status.",
    )

    if "evidence" not in st.session_state:
        empty_state(
            "No evidence collected yet",
            "Run a manual case or load a demo scenario on the New Case page first.",
            icon="○",
        )
        return

    evidence = st.session_state.evidence
    if not evidence:
        empty_state(
            "Evidence list is empty",
            "No recognizable fields were extracted from the submitted case payload.",
            icon="○",
        )
        return

    # ---- Summary Strip ----
    verified_cnt = sum(1 for ev in evidence if ev.status == "verified")
    conflict_cnt = sum(1 for ev in evidence if ev.status == "conflicting")
    unverified_cnt = sum(1 for ev in evidence if ev.status == "unverified")
    avg_rel = (sum(ev.reliability_score for ev in evidence) / len(evidence)) * 100.0

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        metric_card("Total Items", len(evidence), "Collected evidence records", accent="teal")
    with c2:
        metric_card("Verified", verified_cnt, "Reliability ≥ 70%, single source", status="verified")
    with c3:
        metric_card(
            "Warnings",
            conflict_cnt + unverified_cnt,
            f"{conflict_cnt} conflicting • {unverified_cnt} unverified",
            status="conflict" if (conflict_cnt + unverified_cnt) > 0 else "verified",
            badge_label="ATTENTION" if (conflict_cnt + unverified_cnt) > 0 else "CLEAR",
        )
    with c4:
        metric_card(
            "Avg Reliability",
            f"{avg_rel:.1f}%",
            "Mean source reliability weight",
            tooltip="Weighted by source type (credit report 95%, income doc 90%, employment doc 85%, declaration 50%).",
            accent="green" if avg_rel >= 75 else "amber",
        )

    # ---- Structured Evidence Table with Reliability Bar & Status Chips ----
    st.markdown("### Evidence Table")
    table_rows = []
    for ev in evidence:
        _, icon, label = resolve_status(ev.status)
        table_rows.append(
            {
                "Field": format_field_name(ev.field),
                "Value": format_evidence_value(ev.field, ev.value),
                "Source": format_field_name(ev.source),
                "Timestamp": format_timestamp(ev.timestamp),
                "Reliability": round(ev.reliability_score * 100.0, 1),
                "Status": f"{icon} {label}",
            }
        )

    st.dataframe(
        pd.DataFrame(table_rows),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Reliability": st.column_config.ProgressColumn(
                "Reliability",
                help="Source reliability score (0–100%)",
                format="%.0f%%",
                min_value=0,
                max_value=100,
            ),
        },
    )

    # ---- Detailed Evidence Cards ----
    st.markdown("### Detailed Evidence Cards")
    status_filter = st.selectbox(
        "Filter by status",
        ["All", "verified", "conflicting", "unverified"],
        index=0,
    )
    filtered = [
        ev for ev in evidence if status_filter == "All" or ev.status == status_filter
    ]
    if not filtered:
        empty_state("No matching evidence", f"No items have status '{status_filter}'.")
        return

    for ev in filtered:
        evidence_card(
            field=ev.field,
            value=ev.value,
            source=ev.source,
            timestamp=ev.timestamp,
            reliability=ev.reliability_score,
            status=ev.status,
        )
