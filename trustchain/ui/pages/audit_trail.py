"""Audit Trail page — case history timeline, compliance details, and downloadable JSON trace."""

from __future__ import annotations

import html
import json
import re
import streamlit as st

from trustchain.core.audit import check_missing_information, run_audit
from trustchain.core.decision_engine import make_decision
from trustchain.core.evidence import build_evidence
from trustchain.ui.components import (
    callout_box,
    empty_state,
    format_case_id,
    format_field_name,
    format_timestamp,
    page_header,
    status_badge,
)
from trustchain.ui.metrics import MAX_HISTORY_RESULTS, fetch_case_timeline

REQUIRED_FIELDS = [
    "monthly_income",
    "existing_emi",
    "credit_score",
    "employment_years",
    "income_document_uploaded",
]


def render_audit_trail(conn) -> None:
    """Render the Audit Trail, raw JSON trace download, and case history timeline."""
    audit = st.session_state.get("audit")
    header_status = ("compliant" if audit.compliant else "non_compliant") if audit else None

    page_header(
        "Audit Trail",
        "Complete policy verification log, case history timeline, and downloadable JSON decision traces.",
        status=header_status,
    )

    # ---- Active Case Audit Details & Trace Download ----
    if "audit" in st.session_state and "case_id" in st.session_state:
        case_id = st.session_state.case_id
        evidence = st.session_state.evidence
        trace_json = st.session_state.get("trace_json", "{}")
        missing_info = check_missing_information(evidence, REQUIRED_FIELDS)

        st.markdown("### Active Case Audit Summary")
        left_col, right_col = st.columns([1.4, 1], gap="large")

        with left_col:
            with st.container(border=True):
                st.markdown('<div class="tc-section-label">Policy Checks</div>', unsafe_allow_html=True)
                for pc in audit.policy_checks:
                    badge = status_badge("passed" if pc.passed else "failed", size="sm")
                    details = f" — {html.escape(pc.details)}" if pc.details else ""
                    st.markdown(
                        f"<div style='display:flex;justify-content:space-between;align-items:center;padding:0.45rem 0;border-bottom:1px solid var(--tc-border);'>"
                        f"<span><strong>{html.escape(format_field_name(pc.rule_name))}</strong>"
                        f"<span style='color:var(--tc-text-muted);font-size:0.86rem;'>{details}</span></span>"
                        f"<span>{badge}</span>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

        with right_col:
            with st.container(border=True):
                st.markdown('<div class="tc-section-label">Missing Fields & Notes</div>', unsafe_allow_html=True)
                if missing_info:
                    badges = " ".join(
                        status_badge("missing", label=format_field_name(f), size="sm")
                        for f in missing_info
                    )
                    st.markdown(badges, unsafe_allow_html=True)
                else:
                    st.markdown(status_badge("verified", label="NO MISSING FIELDS", size="sm"), unsafe_allow_html=True)

                st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
                if audit.notes:
                    callout_box("Audit Notes", audit.notes, status="amber")
                else:
                    callout_box("Audit Notes", "No audit warnings or overrides recorded.", status="green")

        with st.expander("Raw JSON Decision Trace & Download"):
            safe_active_id = re.sub(r"[^A-Za-z0-9._-]+", "_", format_case_id(case_id).rstrip("…")) or "case"
            st.download_button(
                label="Download JSON Trace",
                data=trace_json,
                file_name=f"trustchain_trace_{safe_active_id}.json",
                mime="application/json",
                type="primary",
            )
            st.code(trace_json, language="json")
    else:
        empty_state(
            "No active case in session",
            "Run a case on New Case to inspect its live audit summary here. Historical cases are shown below.",
            icon="○",
        )

    # ---- Case History Timeline (Last 5 Results) ----
    st.markdown(f"### Case History Timeline (Last {MAX_HISTORY_RESULTS} Results)")
    st.caption(f"Only the {MAX_HISTORY_RESULTS} most recent evaluated results are retained in history.")
    timeline = fetch_case_timeline(conn, limit=MAX_HISTORY_RESULTS)
    if not timeline:
        empty_state(
            "No historical cases found",
            "Evaluated cases and their JSON traces will appear on this timeline automatically.",
            icon="○",
        )
        return

    st.markdown('<div class="tc-timeline">', unsafe_allow_html=True)
    for item in timeline:
        cid_label = format_case_id(item["case_id"])
        safe_cid = re.sub(r"[^A-Za-z0-9._-]+", "_", cid_label.rstrip("…")) or "case"
        ts = format_timestamp(item["created_at"])
        action_badge = status_badge(item["recommended_action"], size="sm")
        audit_badge = status_badge(item["audit_status"], size="sm")
        outcome_badge = (
            status_badge(item["outcome"], size="sm")
            if item["outcome"]
            else status_badge("pending", label="NO OUTCOME", size="sm")
        )
        eq = item["evidence_quality"]
        eq_str = f"{eq * 100:.1f}%" if isinstance(eq, (int, float)) else "N/A"

        st.markdown(
            '<div class="tc-timeline-item">'
            '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.4rem;">'
            f'<div><strong>Case <code>{html.escape(cid_label)}</code></strong>'
            f'<span style="color:var(--tc-text-muted);font-size:0.85rem;margin-left:0.5rem;">{html.escape(ts)}</span></div>'
            f'<div style="display:flex;gap:0.4rem;flex-wrap:wrap;">{action_badge}{audit_badge}{outcome_badge}</div>'
            "</div>"
            '<div style="font-size:0.88rem;color:var(--tc-text-muted);">'
            f"Trust Score: <strong>{html.escape(eq_str)}</strong> • "
            f"Conflicts: <strong>{item['conflicts_count']}</strong> • "
            f"Missing Fields: <strong>{item['missing_count']}</strong>"
            "</div></div>",
            unsafe_allow_html=True,
        )

        col_exp, col_load = st.columns([4, 1])
        with col_load:
            if item["payload"] and st.button("Load Result", key=f"load_hist_{item['case_id']}", use_container_width=True):
                raw_case = dict(item["payload"])
                case_for_decision = dict(raw_case)
                if isinstance(raw_case.get("monthly_income"), list):
                    vals = [float(v["value"]) for v in raw_case["monthly_income"]]
                    case_for_decision["monthly_income"] = sum(vals) / len(vals) if vals else 0.0
                decision = make_decision(case_for_decision)
                evidence = build_evidence(raw_case)
                audit_obj = run_audit(case_for_decision, evidence, decision)
                st.session_state.update(
                    {
                        "case_id": item["case_id"],
                        "case": raw_case,
                        "decision": decision,
                        "evidence": evidence,
                        "audit": audit_obj,
                        "trace_json": json.dumps(item["trace"], indent=2) if item["trace"] else "{}",
                    }
                )
                st.rerun()

        if item["trace"]:
            with col_exp:
                with st.expander(f"Inspect & Download Trace ({cid_label})"):
                    pretty = json.dumps(item["trace"], indent=2)
                    st.download_button(
                        label=f"Download {safe_cid}.json",
                        data=pretty,
                        file_name=f"trustchain_trace_{safe_cid}.json",
                        mime="application/json",
                        key=f"dl_trace_{item['case_id']}",
                    )
                    st.code(pretty, language="json")
    st.markdown("</div>", unsafe_allow_html=True)
