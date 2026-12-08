"""Streamlit UI for TrustChain AI Demo."""

from __future__ import annotations

import uuid
from typing import Any, Dict

import streamlit as st
from streamlit_option_menu import option_menu

from trustchain.core.audit import run_audit
from trustchain.core.decision_engine import make_decision
from trustchain.core.evidence import build_evidence
from trustchain.core.trace import generate_decision_trace, save_trace_to_db
from trustchain.db.database import get_connection, init_schema, insert_case
from trustchain.ui.components import format_case_id, status_badge
from trustchain.ui.metrics import MAX_HISTORY_RESULTS, prune_case_history
from trustchain.ui.pages.audit_trail import render_audit_trail
from trustchain.ui.pages.conflicts import render_conflicts
from trustchain.ui.pages.decision_result import render_decision_result
from trustchain.ui.pages.evidence_graph import render_evidence_graph
from trustchain.ui.pages.evidence_viewer import render_evidence_viewer
from trustchain.ui.pages.new_case import render_new_case
from trustchain.ui.pages.outcome_metrics import render_outcome_metrics
from trustchain.ui.theme import apply_theme, get_palette

st.set_page_config(
    page_title="TrustChain AI — Self-Auditing Decision Engine",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

NAV_ITEMS = [
    ("New Case", "plus-circle"),
    ("Decision Result", "shield-check"),
    ("Evidence Viewer", "card-checklist"),
    ("Conflicts", "exclamation-triangle"),
    ("Evidence Graph", "diagram-3"),
    ("Audit Trail", "clock-history"),
    ("Outcome & Metrics", "bar-chart-line"),
]


def _init_db():
    conn = get_connection()
    init_schema(conn)
    prune_case_history(conn, MAX_HISTORY_RESULTS)
    return conn


def _resolve_unique_case_id(conn, reference_name: str | None) -> str:
    """Use a custom reference name when given (disambiguating duplicates) or a UUID."""
    cleaned = (reference_name or "").strip()
    if not cleaned:
        return str(uuid.uuid4())
    candidate = cleaned
    suffix = 2
    while conn.execute("SELECT 1 FROM cases WHERE case_id = ?", (candidate,)).fetchone():
        candidate = f"{cleaned}-{suffix}"
        suffix += 1
    return candidate


def _process_case(conn, raw_case: Dict[str, Any], reference_name: str | None = None) -> None:
    """Run decision, evidence, audit, and trace pipeline and keep last 5 results."""
    case_for_decision = dict(raw_case)
    if isinstance(raw_case.get("monthly_income"), list):
        values = [float(item["value"]) for item in raw_case["monthly_income"]]
        case_for_decision["monthly_income"] = sum(values) / len(values) if values else 0.0

    case_id = _resolve_unique_case_id(conn, reference_name)
    insert_case(conn, case_id, raw_case)
    decision = make_decision(case_for_decision)
    evidence = build_evidence(raw_case)
    audit = run_audit(case_for_decision, evidence, decision)
    trace_json = generate_decision_trace(
        case_id=case_id,
        case=raw_case,
        decision=decision,
        evidence=evidence,
        audit=audit,
    )
    save_trace_to_db(conn, case_id, trace_json)
    prune_case_history(conn, MAX_HISTORY_RESULTS)

    snapshot = {
        "case_id": case_id,
        "case": raw_case,
        "decision": decision,
        "evidence": evidence,
        "audit": audit,
        "trace_json": trace_json,
    }
    history = [item for item in st.session_state.get("result_history", []) if item.get("case_id") != case_id]
    history.insert(0, snapshot)
    st.session_state["result_history"] = history[:MAX_HISTORY_RESULTS]
    st.session_state.update(snapshot)


def _render_header(theme_mode: str) -> str:
    palette = get_palette(theme_mode)
    col_brand, col_case, col_theme = st.columns([2.2, 1.5, 0.75], vertical_alignment="center")

    with col_brand:
        st.markdown(
            '<div class="tc-brand">'
            '<div class="tc-brand-mark">TC</div>'
            '<div><div class="tc-brand-title">TrustChain AI</div>'
            '<div class="tc-brand-sub">Self-Auditing Decision Engine</div></div>'
            "</div>",
            unsafe_allow_html=True,
        )

    with col_case:
        if "case_id" in st.session_state and "audit" in st.session_state:
            audit = st.session_state.audit
            decision = st.session_state.decision
            overridden = bool(audit.notes and "MANUAL_REVIEW" in audit.notes)
            final_status = "MANUAL_REVIEW" if overridden else decision.get("decision", "UNKNOWN")
            st.markdown(
                '<div class="tc-case-pill">'
                '<span class="tc-case-pill-label">Active:</span>'
                f'<span class="tc-case-pill-id">{format_case_id(st.session_state.case_id)}</span>'
                f"{status_badge(final_status, size='sm')}"
                "</div>",
                unsafe_allow_html=True,
            )

    with col_theme:
        use_light = st.toggle("Light theme", value=(theme_mode == "light"), key="tc_light_toggle")
        new_mode = "light" if use_light else "dark"
        if new_mode != theme_mode:
            st.session_state["tc_theme"] = new_mode
            st.rerun()

    selected = option_menu(
        menu_title=None,
        options=[item[0] for item in NAV_ITEMS],
        icons=[item[1] for item in NAV_ITEMS],
        default_index=0,
        orientation="horizontal",
        key="tc_nav",
        styles={
            "container": {
                "padding": "4px!important",
                "background-color": palette["surface"],
                "border-radius": "10px",
                "border": f"1px solid {palette['border']}",
                "margin-bottom": "0.5rem",
            },
            "icon": {"color": palette["accent"], "font-size": "0.85rem"},
            "nav-link": {
                "font-size": "0.79rem",
                "text-align": "center",
                "margin": "0 1px",
                "padding": "0.45rem 0.40rem",
                "border-radius": "8px",
                "background-color": palette["surface"],
                "color": palette["text"],
                "white-space": "nowrap",
            },
            "nav-link-selected": {
                "background-color": palette["accent"],
                "color": "#FFFFFF",
                "font-weight": "600",
            },
        },
    )

    return selected


def main() -> None:
    theme_mode = st.session_state.get("tc_theme", "dark")
    apply_theme(theme_mode)

    conn = _init_db()
    try:
        page = _render_header(theme_mode)

        if page == "New Case":
            render_new_case(conn, _process_case)
        elif page == "Decision Result":
            render_decision_result(theme_mode=theme_mode)
        elif page == "Evidence Viewer":
            render_evidence_viewer()
        elif page == "Conflicts":
            render_conflicts()
        elif page == "Evidence Graph":
            render_evidence_graph(theme_mode=theme_mode)
        elif page == "Audit Trail":
            render_audit_trail(conn)
        elif page == "Outcome & Metrics":
            render_outcome_metrics(conn, theme_mode=theme_mode)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
