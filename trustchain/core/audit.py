"""Audit engine implementation.

The audit layer is deterministic and rule‑based. It examines the collected
evidence, detects missing information or conflicting evidence, checks policy
compliance, and computes an overall *evidence quality* (trust) score.

If any conflict or missing required field is found, the audit *overrides* an
earlier ``APPROVE`` decision to ``MANUAL_REVIEW`` – the caller can replace the
original decision with the audit's recommendation.
"""

from __future__ import annotations

from typing import List, Dict, Any

from .models import Evidence, Conflict, PolicyCheck, AuditResult

# ---------------------------------------------------------------------------
# Helper / check functions
# ---------------------------------------------------------------------------

def check_missing_information(evidence: List[Evidence], required_fields: List[str]) -> List[str]:
    """Return a list of required field names that are *not* present in ``evidence``.

    Parameters
    ----------
    evidence:
        List of :class:`Evidence` objects collected for a case.
    required_fields:
        Fields that must be present for a complete review.
    """
    present = {ev.field for ev in evidence}
    return [field for field in required_fields if field not in present]


def detect_conflicts(evidence: List[Evidence], tolerance: float = 0.0) -> List[Conflict]:
    """Detect conflicting evidence for the same field.

    Two evidence items for the same ``field`` are considered conflicting when
    their ``value`` differs more than *tolerance*.

    Returns a list of :class:`Conflict` objects, each containing the divergent
    evidence items. ``resolved`` is left ``False`` – resolution is a manual step.
    """
    conflicts: List[Conflict] = []
    # Group evidence by field.
    field_map: Dict[str, List[Evidence]] = {}
    for ev in evidence:
        field_map.setdefault(ev.field, []).append(ev)

    for field, ev_list in field_map.items():
        if len(ev_list) < 2:
            continue
        divergent: List[Evidence] = []
        for i, ev_i in enumerate(ev_list):
            for ev_j in ev_list[i + 1 :]:
                val_i, val_j = ev_i.value, ev_j.value
                if isinstance(val_i, (int, float)) and isinstance(val_j, (int, float)):
                    if abs(val_i - val_j) > tolerance:
                        divergent.extend([ev_i, ev_j])
                else:
                    if val_i != val_j:
                        divergent.extend([ev_i, ev_j])
        if divergent:
            # Deduplicate while preserving order.
            seen = set()
            unique = []
            for ev in divergent:
                if id(ev) not in seen:
                    seen.add(id(ev))
                    unique.append(ev)
            conflicts.append(Conflict(field=field, evidences=unique, resolved=False))
    return conflicts


def verify_policy_compliance(case: Dict[str, Any], config: Dict[str, Any]) -> List[PolicyCheck]:
    """Check the three loan‑eligibility policies against *case*.

    Returns a list of :class:`PolicyCheck` objects – one per rule.
    """
    checks: List[PolicyCheck] = []
    # 1. Credit score
    credit_score = float(case.get("credit_score", 0))
    min_score = config.get("min_credit_score", 650)
    passed = credit_score >= min_score
    checks.append(
        PolicyCheck(
            rule_name="credit_score_min",
            passed=passed,
            details=None if passed else f"Score {credit_score:.0f} < {min_score}",
        )
    )
    # 2. EMI ratio
    monthly_income = float(case.get("monthly_income", 0))
    existing_emi = float(case.get("existing_emi", 0))
    emi_ratio = existing_emi / monthly_income if monthly_income != 0 else float("inf")
    max_ratio = config.get("max_emi_ratio", 0.40)
    passed = emi_ratio <= max_ratio
    checks.append(
        PolicyCheck(
            rule_name="emi_ratio_max",
            passed=passed,
            details=None if passed else f"Ratio {emi_ratio:.2%} > {max_ratio:.2%}",
        )
    )
    # 3. Income document
    require_doc = config.get("require_income_doc", True)
    doc_present = bool(case.get("income_document_uploaded", False))
    passed = (not require_doc) or doc_present
    checks.append(
        PolicyCheck(
            rule_name="income_document_required",
            passed=passed,
            details=None if passed else "Income document not uploaded",
        )
    )
    return checks


def calculate_evidence_quality(
    evidence: List[Evidence], conflicts: List[Conflict], missing: List[str]
) -> float:
    """Calculate a trust / quality score for the provided evidence.

    The formula (shown in comments) combines three factors:

    * **Completeness** – proportion of required fields that are present.
    * **Average reliability** – mean of ``reliability_score`` across all evidence.
    * **Conflict penalty** – fraction of fields that have conflicts.

    ``trust_score = completeness * avg_reliability * (1 - conflict_fraction)``

    The result is clamped to the range ``[0.0, 1.0]``.
    """
    total_required = len(set(ev.field for ev in evidence).union(set(missing)))
    if total_required == 0:
        completeness = 0.0
    else:
        completeness = (total_required - len(missing)) / total_required

    if evidence:
        avg_reliability = sum(ev.reliability_score for ev in evidence) / len(evidence)
    else:
        avg_reliability = 0.0

    distinct_fields = {ev.field for ev in evidence}
    conflict_fields = {c.field for c in conflicts}
    conflict_fraction = (len(conflict_fields) / len(distinct_fields)) if distinct_fields else 0.0

    trust_score = completeness * avg_reliability * (1 - conflict_fraction)
    return max(0.0, min(1.0, trust_score))

# ---------------------------------------------------------------------------
# Main audit orchestration
# ---------------------------------------------------------------------------

def run_audit(
    case: Dict[str, Any],
    evidence: List[Evidence],
    decision: Dict[str, Any],
    config: Dict[str, Any] | None = None,
) -> AuditResult:
    """Execute the full audit pipeline and return an :class:`AuditResult`.

    Parameters
    ----------
    case:
        Original input mapping used for the decision.
    evidence:
        List of :class:`Evidence` objects built by ``build_evidence``.
    decision:
        Result from ``make_decision`` – a dict with ``decision`` and ``reasons``.
    config:
        Optional overrides for policy thresholds; defaults to the same values
        used by the decision engine.
    """
    cfg = config if config is not None else {
        "min_credit_score": 650,
        "max_emi_ratio": 0.40,
        "require_income_doc": True,
    }

    required_fields = [
        "monthly_income",
        "existing_emi",
        "credit_score",
        "employment_years",
        "income_document_uploaded",
    ]
    missing = check_missing_information(evidence, required_fields)
    conflicts = detect_conflicts(evidence, tolerance=0.0)
    policy_checks = verify_policy_compliance(case, cfg)
    evidence_quality = calculate_evidence_quality(evidence, conflicts, missing)

    # ---- New rule: overconfident on weak evidence ----
    # If the ML model (or any decision source) reports a high confidence (>0.8)
    # but the computed evidence quality score is low (<0.5), we treat this as a
    # policy failure.
    confidence = float(decision.get("confidence", 0.0))
    overconfident = confidence > 0.8 and evidence_quality < 0.5
    policy_checks.append(
        PolicyCheck(
            rule_name="overconfident_on_weak_evidence",
            passed=not overconfident,
            details=(
                None
                if not overconfident
                else f"High confidence ({confidence:.2f}) with low evidence quality ({evidence_quality:.2f})"
            ),
        )
    )
    # ---------------------------------------------------

    policies_passed = all(pc.passed for pc in policy_checks)
    compliant = policies_passed and not missing and not conflicts

    notes: List[str] = []
    if decision.get("decision") == "APPROVE" and (missing or conflicts):
        notes.append("Decision overridden to MANUAL_REVIEW due to audit findings.")
    if missing:
        notes.append(f"Missing required fields: {', '.join(missing)}")
    if conflicts:
        notes.append(f"Conflicting evidence on fields: {', '.join(c.field for c in conflicts)}")
    if overconfident:
        notes.append(
            f"Flagged overconfident on weak evidence: confidence {confidence:.2f}, quality {evidence_quality:.2f}"
        )
    notes_str = " ".join(notes) if notes else None

    return AuditResult(
        compliant=compliant,
        conflicts=conflicts,
        policy_checks=policy_checks,
        evidence_quality_score=evidence_quality,
        notes=notes_str,
    )
