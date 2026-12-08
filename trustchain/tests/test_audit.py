"""Tests for the audit engine.

We cover three scenarios:
1. **Clean case** – all evidence present, no conflicts, policies pass.
   Expected: ``compliant`` is ``True`` and no notes.
2. **Income conflict** – the same field (`monthly_income`) comes from two
   sources with differing values.
   Expected: a ``Conflict`` is reported, ``compliant`` is ``False`` and the
   audit notes mention the conflict.
3. **Missing income document** – the required ``income_document_uploaded``
   field is absent.
   Expected: the missing‑field check reports the omission, ``compliant`` is
   ``False`` and the notes mention the missing field.
"""

import pytest
from trustchain.core.decision_engine import make_decision
from trustchain.core.evidence import build_evidence
from trustchain.core.audit import run_audit


@pytest.fixture
def base_case():
    """A fully valid, policy‑compliant case.

    All fields are provided from a single, reliable source.
    """
    return {
        "monthly_income": 5000,
        "existing_emi": 1500,  # 30% ratio
        "credit_score": 720,
        "employment_years": 3,
        "income_document_uploaded": True,
    }


def test_clean_audit(base_case):
    decision = make_decision(base_case)
    evidence = build_evidence(base_case)
    audit = run_audit(base_case, evidence, decision)
    assert audit.compliant is True
    assert audit.conflicts == []
    assert audit.notes is None
    # All policy checks should have passed.
    assert all(pc.passed for pc in audit.policy_checks)


def test_income_conflict():
    case = {
        "monthly_income": [
            {"value": 5000, "source": "income_document"},
            {"value": 4800, "source": "user_declaration"},
        ],
        "existing_emi": 1500,
        "credit_score": 720,
        "employment_years": 3,
        "income_document_uploaded": True,
    }
    # Decision engine expects a scalar, so provide the average income for decision.
    avg_income = (5000 + 4800) / 2
    case_for_decision = {**case, "monthly_income": avg_income}
    decision = make_decision(case_for_decision)
    evidence = build_evidence(case)
    audit = run_audit(case_for_decision, evidence, decision)
    # Expect a conflict on monthly_income.
    assert any(c.field == "monthly_income" for c in audit.conflicts)
    assert audit.compliant is False
    assert audit.notes is not None
    assert "Conflicting evidence" in audit.notes


def test_missing_income_document():
    case = {
        "monthly_income": 5000,
        "existing_emi": 1500,
        "credit_score": 720,
        "employment_years": 3,
        # income_document_uploaded omitted on purpose
    }
    decision = make_decision(case)
    evidence = build_evidence(case)
    audit = run_audit(case, evidence, decision)
    # Missing field should be reported in notes.
    assert audit.compliant is False
    assert audit.notes is not None
    assert "Missing required fields" in audit.notes
    assert "income_document_uploaded" in audit.notes
