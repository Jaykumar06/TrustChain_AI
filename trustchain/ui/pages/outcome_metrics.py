"""Outcome Feedback & Metrics page — outcome recording and audit analytics charts."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from trustchain.db.database import insert_outcome
from trustchain.ui.components import (
    callout_box,
    empty_state,
    format_case_id,
    format_timestamp,
    metric_card,
    page_header,
)
from trustchain.ui.metrics import compute_outcome_metrics, fetch_case_timeline
from trustchain.ui.theme import get_palette


def _render_rates_chart(metrics: dict, theme_mode: str) -> None:
    palette = get_palette(theme_mode)
    labels = [
        "Accuracy",
        "False Positive Rate",
        "False Negative Rate",
        "Conflict Frequency",
        "Manual Review %",
    ]
    raw_values = [
        metrics["accuracy"],
        metrics["fpr"],
        metrics["fnr"],
        metrics["conflict_freq"],
        metrics["manual_review_pct"],
    ]
    pct_values = [round((v * 100.0) if v is not None else 0.0, 1) for v in raw_values]
    text_labels = [
        f"{(v * 100.0):.1f}%" if v is not None else "N/A"
        for v in raw_values
    ]
    colors = [
        palette["green"],
        palette["red"],
        palette["amber"],
        palette["amber"],
        palette["accent"],
    ]

    fig = go.Figure(
        go.Bar(
            x=labels,
            y=pct_values,
            text=text_labels,
            textposition="outside",
            marker_color=colors,
            hovertemplate="%{x}: %{text}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Decision & Audit Rate Metrics (%)",
        height=340,
        margin=dict(l=20, r=20, t=50, b=35),
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        font=dict(color=palette["text"]),
        yaxis=dict(
            range=[0, 115],
            title="Percentage (%)",
            gridcolor=palette["border"],
            zerolinecolor=palette["border"],
        ),
        xaxis=dict(tickfont=dict(size=12)),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def _render_distribution_charts(metrics: dict, theme_mode: str) -> None:
    palette = get_palette(theme_mode)
    c1, c2 = st.columns(2, gap="large")

    with c1:
        dec_counts = metrics["decision_counts"]
        fig_dec = go.Figure(
            go.Bar(
                x=["APPROVE", "MANUAL REVIEW", "REJECT"],
                y=[
                    dec_counts["APPROVE"],
                    dec_counts["MANUAL_REVIEW"],
                    dec_counts["REJECT"],
                ],
                marker_color=[palette["green"], palette["amber"], palette["red"]],
                text=[
                    dec_counts["APPROVE"],
                    dec_counts["MANUAL_REVIEW"],
                    dec_counts["REJECT"],
                ],
                textposition="outside",
            )
        )
        fig_dec.update_layout(
            title="Audited Action Distribution",
            height=300,
            margin=dict(l=20, r=20, t=48, b=30),
            paper_bgcolor=palette["surface"],
            plot_bgcolor=palette["surface"],
            font=dict(color=palette["text"]),
            yaxis=dict(title="Cases", gridcolor=palette["border"], dtick=1),
        )
        st.plotly_chart(fig_dec, use_container_width=True, config={"displayModeBar": False})

    with c2:
        out_counts = metrics["outcome_counts"]
        total_outcomes = sum(out_counts.values())
        if total_outcomes == 0:
            with st.container(border=True):
                empty_state(
                    "No outcomes recorded yet",
                    "Record an outcome (Repaid, Defaulted, or Active) above to populate the outcome chart.",
                    icon="○",
                )
        else:
            fig_out = go.Figure(
                go.Pie(
                    labels=["Repaid", "Defaulted", "Active"],
                    values=[
                        out_counts["Repaid"],
                        out_counts["Defaulted"],
                        out_counts["Active"],
                    ],
                    hole=0.52,
                    marker=dict(colors=[palette["green"], palette["red"], palette["amber"]]),
                    textinfo="label+value",
                )
            )
            fig_out.update_layout(
                title="Recorded Loan Outcomes",
                height=300,
                margin=dict(l=20, r=20, t=48, b=20),
                paper_bgcolor=palette["surface"],
                plot_bgcolor=palette["surface"],
                font=dict(color=palette["text"]),
                showlegend=False,
            )
            st.plotly_chart(fig_out, use_container_width=True, config={"displayModeBar": False})


def render_outcome_metrics(conn, theme_mode: str = "dark") -> None:
    """Render Outcome Feedback submission and portfolio/audit metrics charts."""
    page_header(
        "Outcome Feedback & Metrics",
        "Record real-world repayment outcomes and monitor decision accuracy, error rates, and audit frequency.",
    )

    timeline = fetch_case_timeline(conn)
    if not timeline:
        empty_state(
            "No cases available yet",
            "Evaluate at least one case on New Case before recording outcomes or viewing portfolio metrics.",
            icon="○",
        )
        return

    # ---- Record Outcome Form ----
    with st.container(border=True):
        st.markdown('<div class="tc-section-label">Record Real-World Outcome</div>', unsafe_allow_html=True)
        case_labels = {
            item["case_id"]: (
                f"{format_case_id(item['case_id'])} • {item['recommended_action']} • "
                f"{format_timestamp(item['created_at'])}"
                + (f" (Current: {item['outcome']})" if item["outcome"] else "")
            )
            for item in timeline
        }
        case_ids = list(case_labels.keys())
        active_id = st.session_state.get("case_id")
        default_idx = case_ids.index(active_id) if active_id in case_ids else 0

        col_case, col_out, col_btn = st.columns([2, 1.1, 1.2], vertical_alignment="bottom")
        with col_case:
            selected_case_id = st.selectbox(
                "Target Case",
                case_ids,
                index=default_idx,
                format_func=lambda cid: case_labels[cid],
            )
        with col_out:
            outcome = st.selectbox("Actual Outcome", ("Repaid", "Defaulted", "Active"))
        with col_btn:
            save_clicked = st.button("Record Outcome", type="primary", use_container_width=True)

        if save_clicked:
            with st.spinner("Saving outcome feedback..."):
                insert_outcome(conn, selected_case_id, outcome)
            st.success(f"Recorded '{outcome}' for case {format_case_id(selected_case_id)}")
            st.rerun()

    # Re-fetch after potential insert
    timeline = fetch_case_timeline(conn)
    metrics = compute_outcome_metrics(timeline)

    # ---- Metric KPI Cards ----
    st.markdown("### Audit & Model Performance Metrics")
    k1, k2, k3 = st.columns(3, gap="medium")

    with k1:
        acc_str = f"{metrics['accuracy'] * 100:.1f}%" if metrics["accuracy"] is not None else "N/A"
        metric_card(
            "Accuracy",
            acc_str,
            f"Based on {metrics['evaluated_count']} finalized case(s)",
            status="verified" if (metrics["accuracy"] or 0) >= 0.7 else "unknown",
            badge_label="GOOD" if (metrics["accuracy"] is not None and metrics["accuracy"] >= 0.7) else ("LOW" if metrics["accuracy"] is not None else "PENDING"),
            tooltip="Share of finalized APPROVE/REJECT decisions matching Repaid/Defaulted outcomes.",
        )
    with k2:
        fpr_str = f"{metrics['fpr'] * 100:.1f}%" if metrics["fpr"] is not None else "N/A"
        metric_card(
            "False Positive Rate",
            fpr_str,
            "Approved loans that defaulted",
            status="failed" if (metrics["fpr"] or 0) > 0.2 else ("verified" if metrics["fpr"] is not None else "unknown"),
            badge_label="HIGH" if (metrics["fpr"] is not None and metrics["fpr"] > 0.2) else ("OK" if metrics["fpr"] is not None else "PENDING"),
            tooltip="FP / (FP + TN): approved cases that ended in Defaulted.",
        )
    with k3:
        fnr_str = f"{metrics['fnr'] * 100:.1f}%" if metrics["fnr"] is not None else "N/A"
        metric_card(
            "False Negative Rate",
            fnr_str,
            "Rejected loans that would repay",
            status="warning" if (metrics["fnr"] or 0) > 0.2 else ("verified" if metrics["fnr"] is not None else "unknown"),
            badge_label="WATCH" if (metrics["fnr"] is not None and metrics["fnr"] > 0.2) else ("OK" if metrics["fnr"] is not None else "PENDING"),
            tooltip="FN / (FN + TP): rejected cases recorded as Repaid.",
        )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
    k4, k5 = st.columns(2, gap="medium")
    with k4:
        cf_pct = metrics["conflict_freq"] * 100.0
        metric_card(
            "Conflict Frequency",
            f"{cf_pct:.1f}%",
            f"Across {metrics['total_cases']} total case(s)",
            status="conflict" if cf_pct > 0 else "verified",
            badge_label="CONFLICTS" if cf_pct > 0 else "NONE",
            tooltip="Percentage of evaluated cases where two sources disagreed.",
        )
    with k5:
        mr_pct = metrics["manual_review_pct"] * 100.0
        metric_card(
            "Manual Review %",
            f"{mr_pct:.1f}%",
            "Cases routed to human review",
            status="manual_review" if mr_pct > 0 else "verified",
            badge_label="ESCALATED" if mr_pct > 0 else "AUTO",
            tooltip="Percentage of cases whose final audited action was MANUAL_REVIEW.",
        )

    if metrics["evaluated_count"] == 0:
        callout_box(
            "Finalized Outcomes Needed for Accuracy / Error Rates",
            "Accuracy, False Positive Rate, and False Negative Rate populate once at least one APPROVE or REJECT case has a recorded 'Repaid' or 'Defaulted' outcome.",
            status="amber",
        )

    # ---- Charts ----
    with st.container(border=True):
        _render_rates_chart(metrics, theme_mode=theme_mode)

    _render_distribution_charts(metrics, theme_mode=theme_mode)
