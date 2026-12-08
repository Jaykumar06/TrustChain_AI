"""Decision Result page — hero decision badge, trust score ring, and 3 distinct metric cards."""

from __future__ import annotations

import html
import streamlit as st

from trustchain.ui.components import (
    callout_box,
    empty_state,
    metric_card,
    page_header,
    status_badge,
    trust_gauge,
)
from trustchain.ui.llm_explainer import (
    generate_audit_explanation,
    get_active_llm_config,
)


def render_decision_result(theme_mode: str = "dark") -> None:
    """Render the Decision Result & Trust Score summary page."""
    page_header(
        "Decision Result",
        "Final audited recommendation, heuristic trust gauge, and policy breakdown.",
    )

    if "decision" not in st.session_state or "audit" not in st.session_state:
        empty_state(
            "No case evaluated yet",
            "Submit a manual application or load a demo scenario on the New Case page to view the decision and trust score.",
            icon="○",
        )
        return

    decision = st.session_state.decision
    audit = st.session_state.audit
    evidence = st.session_state.get("evidence", [])

    engine_status = decision.get("decision", "UNKNOWN")
    reasons = decision.get("reasons", [])
    overridden = bool(audit.notes and "MANUAL_REVIEW" in audit.notes)
    final_status = "MANUAL_REVIEW" if overridden else engine_status

    # ---- Top Hero Row: Final Decision + Trust Score Gauge ----
    hero_left, hero_right = st.columns([1.25, 1], gap="large")

    with hero_left:
        override_note_html = ""
        if overridden and engine_status != final_status:
            override_note_html = (
                f"<div class='tc-hero-meta'>Initial engine output: "
                f"{status_badge(engine_status, size='sm')} &rarr; overridden by self-audit.</div>"
            )
        elif engine_status == final_status:
            override_note_html = (
                "<div class='tc-hero-meta'>Audit checks agree with the decision engine output.</div>"
            )

        summary_line = (
            "All policy and evidence checks passed."
            if final_status == "APPROVE"
            else (
                "Human review required before disbursement due to audit findings or missing data."
                if final_status == "MANUAL_REVIEW"
                else "Application rejected based on policy thresholds."
            )
        )

        st.markdown(
            '<div class="tc-hero-panel">'
            '<div class="tc-hero-kicker">Final Audited Decision</div>'
            f'<div>{status_badge(final_status, size="lg")}</div>'
            f"{override_note_html}"
            f'<div class="tc-hero-meta">{html.escape(summary_line)}</div>'
            "</div>",
            unsafe_allow_html=True,
        )

        if audit.notes:
            callout_status = "amber" if final_status == "MANUAL_REVIEW" else "red"
            callout_box("Audit Findings", audit.notes, status=callout_status)

    with hero_right:
        with st.container(border=True):
            trust_gauge(audit.evidence_quality_score, theme_mode=theme_mode)

    # ---- Three Visually Distinct KPI Cards ----
    st.markdown("### Key Evaluation Pillars")
    c_conf, c_qual, c_pol = st.columns(3, gap="medium")

    # 1. Decision Confidence
    raw_conf = decision.get("confidence")
    if raw_conf is not None:
        conf_val = f"{float(raw_conf) * 100:.0f}%"
        overconfident_check = next(
            (pc for pc in audit.policy_checks if pc.rule_name == "overconfident_on_weak_evidence"),
            None,
        )
        conf_status = "failed" if (overconfident_check and not overconfident_check.passed) else "verified"
        conf_label = "OVERCONFIDENT" if conf_status == "failed" else "CALIBRATED"
        conf_sub = "Model confidence reported by classifier."
    else:
        conf_val = "Rule-Based"
        conf_status = "approve" if final_status == "APPROVE" else ("manual_review" if final_status == "MANUAL_REVIEW" else "reject")
        conf_label = "DETERMINISTIC"
        conf_sub = "Evaluated via explicit policy thresholds (no probabilistic score emitted)."

    with c_conf:
        metric_card(
            title="Decision Confidence",
            value=conf_val,
            subtitle=conf_sub,
            status=conf_status,
            badge_label=conf_label,
            tooltip="Indicates whether the decision comes from deterministic policy rules or a model probability.",
            accent="teal",
        )

    # 2. Evidence Quality
    eq_pct = audit.evidence_quality_score * 100.0
    if eq_pct >= 75:
        eq_status, eq_label = "verified", "STRONG"
    elif eq_pct >= 50:
        eq_status, eq_label = "warning", "MODERATE"
    else:
        eq_status, eq_label = "failed", "WEAK"

    with c_qual:
        metric_card(
            title="Evidence Quality",
            value=f"{eq_pct:.1f}%",
            subtitle=f"{len(evidence)} evidence item(s) • {len(audit.conflicts)} conflict(s)",
            status=eq_status,
            badge_label=eq_label,
            tooltip="Evidence Quality = completeness × average source reliability × (1 − conflict fraction).",
            accent="amber" if eq_status == "warning" else ("green" if eq_status == "verified" else "red"),
        )

    # 3. Policy Compliance
    total_checks = len(audit.policy_checks)
    passed_checks = sum(1 for pc in audit.policy_checks if pc.passed)
    comp_status = "compliant" if audit.compliant else "non_compliant"
    failed_names = [pc.rule_name.replace("_", " ") for pc in audit.policy_checks if not pc.passed]
    comp_sub = (
        "All policy rules and evidence checks satisfied."
        if audit.compliant
        else (
            "Failed: " + ", ".join(failed_names)
            if failed_names
            else "Blocked by missing information or unresolved conflicts."
        )
    )

    with c_pol:
        metric_card(
            title="Policy Compliance",
            value=f"{passed_checks}/{total_checks}",
            subtitle=comp_sub,
            status=comp_status,
            tooltip="Tracks credit score, EMI ratio, income documentation, and overconfidence checks.",
            accent="green" if audit.compliant else "red",
        )

    # ---- Policy & Decision Reasons Breakdown ----
    st.markdown("### Policy Checks & Decision Reasons")
    left_det, right_det = st.columns(2, gap="large")

    with left_det:
        with st.container(border=True):
            st.markdown('<div class="tc-section-label">Policy Rule Outcomes</div>', unsafe_allow_html=True)
            for pc in audit.policy_checks:
                rule_title = pc.rule_name.replace("_", " ").title()
                badge = status_badge("passed" if pc.passed else "failed", size="sm")
                detail = f" — {html.escape(pc.details)}" if pc.details else ""
                st.markdown(
                    f"<div style='display:flex;justify-content:space-between;align-items:center;padding:0.45rem 0;border-bottom:1px solid var(--tc-border);'>"
                    f"<span><strong>{html.escape(rule_title)}</strong><span style='color:var(--tc-text-muted);font-size:0.86rem;'>{detail}</span></span>"
                    f"<span>{badge}</span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

    with right_det:
        with st.container(border=True):
            st.markdown('<div class="tc-section-label">Engine Decision Reasons</div>', unsafe_allow_html=True)
            if reasons:
                for reason in reasons:
                    st.markdown(f"- {reason}")
            else:
                st.markdown("All decision-engine policy thresholds passed with no blocking reasons.")

    # ---- AI Underwriter Brief (Free LLM Tier) ----
    st.markdown("### AI Underwriter Brief")
    provider, model_name, api_key = get_active_llm_config()
    provider_label = "Groq Free Tier" if provider == "groq" else ("Google Gemini API" if provider == "gemini" else "Not Configured")
    case_id = st.session_state.get("case_id", "active")
    cache_key = f"{case_id}:{provider}:{model_name}"
    ai_cache = st.session_state.setdefault("tc_ai_briefs", {})

    with st.container(border=True):
        top_l, top_r = st.columns([2.2, 1], vertical_alignment="center")
        with top_l:
            st.markdown(
                f'<div class="tc-section-label">Grounded Explanation • {html.escape(provider_label)} • Model: <code>{html.escape(model_name)}</code></div>',
                unsafe_allow_html=True,
            )
            st.caption("Generates a concise underwriter summary strictly from verified audit findings—never overrides policy rules.")
        with top_r:
            gen_clicked = st.button(
                "Generate AI Audit Brief",
                type="primary",
                use_container_width=True,
                disabled=not bool(api_key),
            )

        if not api_key:
            callout_box(
                "Free LLM API Key Not Configured",
                "Paste a free GROQ_API_KEY (https://console.groq.com/keys, no credit card needed) or a free-tier GEMINI_API_KEY into your .env file, then refresh this page.",
                status="amber",
            )
        elif gen_clicked:
            with st.spinner(f"Generating underwriter brief with {model_name}..."):
                ai_cache[cache_key] = generate_audit_explanation(
                    case_id=case_id,
                    final_status=final_status,
                    decision=decision,
                    evidence=evidence,
                    audit=audit,
                )

        cached_res = ai_cache.get(cache_key)
        if cached_res:
            if cached_res.get("ok"):
                st.markdown(cached_res["text"])
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Model", cached_res.get("model", model_name))
                m2.metric("Latency", f"{cached_res.get('latency_ms', 0)} ms")
                in_tok = cached_res.get("input_tokens")
                out_tok = cached_res.get("output_tokens")
                tot_tok = cached_res.get("total_tokens")
                m3.metric("Input / Output Tokens", f"{in_tok or 0} / {out_tok or 0}")
                m4.metric("Total Tokens", str(tot_tok if tot_tok is not None else "N/A"))
            else:
                err_msg = cached_res.get("error", "Unknown error")
                st.error(f"LLM API request failed: {err_msg}")
                if "free tier is not available for this project" in err_msg.lower():
                    callout_box(
                        "Switch to Groq Free Tier (No Credit Card Needed)",
                        "Google blocked the free tier on this Google Cloud project. Get a free Groq API key at https://console.groq.com/keys and paste it into GROQ_API_KEY= in your .env file—TrustChain AI will automatically switch to Groq.",
                        status="amber",
                    )
