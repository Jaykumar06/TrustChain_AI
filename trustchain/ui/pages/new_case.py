"""New Case page — demo loader, optional income document upload, validation & conflict entry."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import streamlit as st

from trustchain.ui.components import callout_box, format_case_id, page_header, status_badge
from trustchain.ui.doc_extractor import extract_fields_from_document

DEMO_CASES_PATH = Path(__file__).resolve().parents[2] / "data" / "demo_cases.json"


def _load_demo_cases() -> List[Dict[str, Any]]:
    try:
        with open(DEMO_CASES_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        st.error(f"Could not read demo cases file: {exc}")
        return []


def _init_form_state() -> None:
    """Initialize form widget state keys cleanly without default-value conflicts."""
    st.session_state.setdefault("nc_monthly_income", None)
    st.session_state.setdefault("nc_income_source", "income_document")
    st.session_state.setdefault("nc_existing_emi", None)
    st.session_state.setdefault("nc_credit_score", None)
    st.session_state.setdefault("nc_employment_years", None)
    st.session_state.setdefault("nc_doc_uploaded", True)


def _apply_extracted_fields(fields: Dict[str, Any]) -> None:
    if "monthly_income" in fields:
        st.session_state["nc_monthly_income"] = float(fields["monthly_income"])
        st.session_state["nc_income_source"] = "income_document"
    if "existing_emi" in fields:
        st.session_state["nc_existing_emi"] = float(fields["existing_emi"])
    if "employment_years" in fields:
        st.session_state["nc_employment_years"] = float(fields["employment_years"])
    if "credit_score" in fields:
        st.session_state["nc_credit_score"] = int(fields["credit_score"])
    st.session_state["nc_doc_uploaded"] = True


def render_new_case(conn, process_case_fn: Callable[[Any, Dict[str, Any], Optional[str]], None]) -> None:
    """Render the New Loan Eligibility Case intake page."""
    _init_form_state()

    page_header(
        "New Loan Eligibility Case",
        "Submit applicant data, upload an income document to auto-fill, or load a demo scenario.",
    )

    # ---- Optional Custom Reference Name / Case ID ----
    with st.container(border=True):
        st.markdown('<div class="tc-section-label">Case Reference Name / ID (Optional)</div>', unsafe_allow_html=True)
        reference_name = st.text_input(
            "Reference Name (used instead of a random Case ID)",
            placeholder="e.g. Rahul-HomeLoan-01 (leave blank to auto-generate a UUID)",
            help="Enter a custom label or reference ID to identify this case across Audit Trail, Graph, and Outcome Metrics.",
            max_chars=60,
        )

    # ---- Quick Demo Loader Bar ----
    demo_data = _load_demo_cases()
    if demo_data:
        with st.container(border=True):
            st.markdown('<div class="tc-section-label">Quick Demo Scenarios</div>', unsafe_allow_html=True)
            demo_options = {item["name"]: item["case"] for item in demo_data}
            col_sel, col_btn = st.columns([3, 1], vertical_alignment="bottom")
            with col_sel:
                selected_name = st.selectbox(
                    "Choose a predefined scenario",
                    list(demo_options.keys()),
                    help="Select a preset case to populate and evaluate the full audit pipeline immediately.",
                )
            with col_btn:
                load_clicked = st.button(
                    "Load demo case",
                    type="primary",
                    use_container_width=True,
                )

            if load_clicked:
                with st.spinner(f"Evaluating '{selected_name}'..."):
                    process_case_fn(conn, dict(demo_options[selected_name]), reference_name)
                st.rerun()

    # Show active case confirmation banner if a case was just evaluated
    if "decision" in st.session_state and "audit" in st.session_state:
        audit = st.session_state.audit
        decision = st.session_state.decision
        overridden = bool(audit.notes and "MANUAL_REVIEW" in audit.notes)
        final_status = "MANUAL_REVIEW" if overridden else decision.get("decision", "UNKNOWN")
        st.markdown(
            '<div class="tc-callout tc-callout-accent" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.75rem;">'
            '<div><div class="tc-callout-title">Active Case Ready</div>'
            f'<div class="tc-callout-body">Case Reference: <code>{html.escape(format_case_id(st.session_state.case_id))}</code> • Trust Score: <strong>{audit.evidence_quality_score * 100:.1f}%</strong></div></div>'
            f'<div>{status_badge(final_status, size="md")}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

    # ---- Optional Income Document Upload (Auto-Fill) ----
    with st.container(border=True):
        st.markdown('<div class="tc-section-label">Optional: Upload Income Document (Auto-Fill Income, EMI & Tenure)</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Upload payslip, salary statement, or case file (PDF, PNG, JPG, TXT, CSV, JSON)",
            type=["pdf", "png", "jpg", "jpeg", "webp", "txt", "csv", "json"],
            help="Automatically extracts Monthly Income, Existing EMI, and Employment Tenure to pre-fill the form below.",
        )

        if uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            doc_sig = f"{uploaded_file.name}:{len(file_bytes)}"
            if st.session_state.get("tc_last_doc_sig") != doc_sig:
                with st.spinner(f"Extracting fields from {uploaded_file.name}..."):
                    res = extract_fields_from_document(file_bytes, uploaded_file.name)
                st.session_state["tc_last_doc_sig"] = doc_sig
                st.session_state["tc_last_doc_result"] = res
                if res.get("ok") and res.get("fields"):
                    _apply_extracted_fields(res["fields"])

            doc_res = st.session_state.get("tc_last_doc_result", {})
            if doc_res.get("ok"):
                fields = doc_res.get("fields", {})
                if fields:
                    parts = []
                    if "monthly_income" in fields:
                        parts.append(f"Income: ₹{fields['monthly_income']:,.0f}")
                    if "existing_emi" in fields:
                        parts.append(f"EMI: ₹{fields['existing_emi']:,.0f}")
                    if "employment_years" in fields:
                        parts.append(f"Tenure: {fields['employment_years']:g} yrs")
                    if "credit_score" in fields:
                        parts.append(f"Credit Score: {fields['credit_score']}")
                    callout_box(
                        f"Auto-Filled from {uploaded_file.name} ({doc_res.get('method', 'Parser')})",
                        " • ".join(parts) + " — review or enter any remaining fields below, then click Evaluate Case.",
                        status="green",
                    )
                else:
                    callout_box(
                        "No Financial Fields Found in Document",
                        "Could not detect income, EMI, or tenure values automatically. Please enter them manually below.",
                        status="amber",
                    )
            else:
                st.error(doc_res.get("error", "Could not extract data from the uploaded document."))

    st.markdown("### Case Details (Auto-Filled or Manual)")

    # ---- Section 1 & 2: Financials + Credit & Employment ----
    col_fin, col_cred = st.columns(2, gap="large")

    with col_fin:
        with st.container(border=True):
            st.markdown('<div class="tc-section-label">1. Applicant Financials</div>', unsafe_allow_html=True)
            monthly_income = st.number_input(
                "Primary Monthly Income (₹)",
                min_value=0.0,
                step=1000.0,
                placeholder="e.g. 50000",
                help="Monthly gross or net income verified from the primary source.",
                key="nc_monthly_income",
            )
            income_source = st.selectbox(
                "Primary Income Source",
                ["income_document", "user_declaration"],
                help="Documented sources carry higher reliability (0.90) than declarations (0.50).",
                key="nc_income_source",
            )
            existing_emi = st.number_input(
                "Existing Monthly EMI (₹)",
                min_value=0.0,
                step=500.0,
                placeholder="e.g. 15000",
                help="Total monthly debt obligations; policy cap is 40% of monthly income.",
                key="nc_existing_emi",
            )

            if monthly_income is not None and monthly_income > 0 and existing_emi is not None:
                ratio = (existing_emi / monthly_income) * 100.0
                ratio_note = "Within 40% policy limit" if ratio <= 40.0 else "Exceeds 40% policy limit"
                st.caption(f"Live EMI-to-Income ratio: **{ratio:.1f}%** ({ratio_note})")

    with col_cred:
        with st.container(border=True):
            st.markdown('<div class="tc-section-label">2. Credit & Employment Profile</div>', unsafe_allow_html=True)
            credit_score = st.number_input(
                "Credit Score",
                min_value=300,
                max_value=900,
                step=10,
                placeholder="e.g. 720 (minimum 650)",
                help="Bureau credit score between 300 and 900. Policy minimum is 650.",
                key="nc_credit_score",
            )
            employment_years = st.number_input(
                "Employment Tenure (Years)",
                min_value=0.0,
                max_value=60.0,
                step=0.5,
                placeholder="e.g. 3.0",
                help="Total years in current or continuous employment.",
                key="nc_employment_years",
            )
            income_document_uploaded = st.checkbox(
                "Income Document Uploaded",
                help="Unchecking this simulates missing mandatory income documentation.",
                key="nc_doc_uploaded",
            )

    # ---- Section 3: Highlighted Conflict Input ----
    with st.container(border=True):
        st.markdown('<div class="tc-section-label">3. Evidence Verification & Conflict Simulation</div>', unsafe_allow_html=True)
        callout_box(
            "Conflicting Income Detection",
            "Enable this to submit a second monthly income figure from another source (e.g., user declaration vs. payslip) and test TrustChain's conflict audit.",
            status="amber",
        )
        add_conflict = st.toggle(
            "Enter a second, conflicting monthly income value",
            value=False,
        )

        second_income = None
        second_source = "user_declaration"
        if add_conflict:
            c_val, c_src = st.columns(2)
            with c_val:
                second_income = st.number_input(
                    "Conflicting Monthly Income (₹)",
                    min_value=0.0,
                    value=None,
                    step=1000.0,
                    placeholder="e.g. 35000",
                    help="Enter a differing income value to trigger a side-by-side conflict check.",
                )
            with c_src:
                default_second_idx = 1 if income_source == "user_declaration" else 0
                second_source = st.selectbox(
                    "Second Income Source",
                    ["user_declaration", "income_document"],
                    index=default_second_idx,
                )

    # ---- Validation & Submit ----
    submit_col, _ = st.columns([1, 2])
    with submit_col:
        submitted = st.button("Evaluate Case", type="primary", use_container_width=True)

    if submitted:
        errors: List[str] = []
        if monthly_income is None or monthly_income <= 0:
            errors.append("Primary Monthly Income must be greater than ₹0.")
        if existing_emi is None or existing_emi < 0:
            errors.append("Existing Monthly EMI is required (enter 0 if none).")
        if credit_score is None or not (300 <= credit_score <= 900):
            errors.append("Credit Score must be between 300 and 900.")
        if employment_years is None or employment_years < 0:
            errors.append("Employment Tenure (Years) is required (0 or more).")
        if add_conflict:
            if second_income is None or second_income <= 0:
                errors.append("Conflicting Monthly Income must be greater than ₹0 when enabled.")
            elif second_source == income_source:
                errors.append("Choose two distinct sources (e.g. income_document vs. user_declaration) for a conflict check.")

        if errors:
            for err in errors:
                st.error(err)
            return

        case_payload: Dict[str, Any] = {
            "existing_emi": float(existing_emi),
            "credit_score": int(credit_score),
            "employment_years": float(employment_years),
            "income_document_uploaded": bool(income_document_uploaded),
        }
        if add_conflict:
            case_payload["monthly_income"] = [
                {"value": float(monthly_income), "source": income_source},
                {"value": float(second_income), "source": second_source},
            ]
        else:
            case_payload["monthly_income"] = float(monthly_income)
            case_payload["monthly_income_source"] = income_source

        with st.spinner("Running decision engine, evidence builder, and audit rules..."):
            process_case_fn(conn, case_payload, reference_name)

        st.success("Case evaluated and saved. Inspect the results in Decision Result or Audit Trail.")
        st.rerun()
