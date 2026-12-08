"""Tests for the decision engine.

We cover:
* A fully compliant case – expect ``APPROVE`` and no reasons.
* Credit‑score too low – expect ``REJECT`` with a credit‑score reason.
* EMI ratio too high – expect ``REJECT`` with an EMI‑ratio reason.
* Missing income documentation – expect ``REJECT`` with that reason.
* Multiple failures – ensure all applicable reasons are returned.
* Missing required fields – expect ``MANUAL_REVIEW`` with a missing‑field
  reason for each absent key.
"""

import pytest
from trustchain.core.decision_engine import make_decision, DEFAULT_CONFIG


@pytest.fixture
def base_case():
    """A valid case that satisfies all default policies."""
    return {
        "monthly_income": 5000,
        "existing_emi": 1500,  # 30% ratio
        "credit_score": 700,
        "employment_years": 3,
        "income_document_uploaded": True,
    }


def test_approve(base_case):
    result = make_decision(base_case)
    assert result["decision"] == "APPROVE"
    assert result["reasons"] == []


def test_reject_credit_score(base_case):
    case = {**base_case, "credit_score": 600}
    result = make_decision(case)
    assert result["decision"] == "REJECT"
    assert any("Credit score" in r for r in result["reasons"])


def test_reject_emi_ratio(base_case):
    case = {**base_case, "existing_emi": 2500}  # 50% ratio > 40%
    result = make_decision(case)
    assert result["decision"] == "REJECT"
    assert any("EMI ratio" in r for r in result["reasons"])


def test_reject_missing_income_doc(base_case):
    case = {**base_case, "income_document_uploaded": False}
    result = make_decision(case)
    assert result["decision"] == "REJECT"
    assert "Income documentation not uploaded" in result["reasons"]


def test_reject_multiple_issues(base_case):
    case = {**base_case, "credit_score": 600, "existing_emi": 2500, "income_document_uploaded": False}
    result = make_decision(case)
    assert result["decision"] == "REJECT"
    # All three reasons should appear
    assert len(result["reasons"]) == 3
    assert any("Credit score" in r for r in result["reasons"])
    assert any("EMI ratio" in r for r in result["reasons"])
    assert "Income documentation not uploaded" in result["reasons"]


def test_manual_review_missing_fields():
    incomplete_case = {
        "monthly_income": 5000,
        # "existing_emi" missing
        "credit_score": 700,
        "employment_years": 2,
        # "income_document_uploaded" missing
    }
    result = make_decision(incomplete_case)
    assert result["decision"] == "MANUAL_REVIEW"
    # Two missing fields should be reported
    assert len(result["reasons"]) == 2
    assert any("existing_emi" in r for r in result["reasons"])
    assert any("income_document_uploaded" in r for r in result["reasons"])


def test_custom_config_override(base_case):
    # Override the credit‑score threshold to a higher value to force rejection.
    custom_cfg = {"min_credit_score": 750}
    case = {**base_case, "credit_score": 720}
    result = make_decision(case, config=custom_cfg)
    assert result["decision"] == "REJECT"
    assert any("Credit score" in r for r in result["reasons"])
