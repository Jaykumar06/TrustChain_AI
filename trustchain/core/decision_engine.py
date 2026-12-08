"""Decision engine implementation.

The decision logic is rule‑based and configurable via a dictionary so that the
thresholds can be changed without altering code.

The function ``make_decision`` receives a ``case`` dictionary with the keys:

* ``monthly_income`` – numeric (float/int)
* ``existing_emi`` – numeric (float/int)
* ``credit_score`` – numeric (float/int)
* ``employment_years`` – numeric (unused for now but kept for future rules)
* ``income_document_uploaded`` – boolean

It returns a ``dict`` with two keys:

* ``decision`` – one of ``"APPROVE"``, ``"REJECT"`` or ``"MANUAL_REVIEW"``
* ``reasons`` – list of strings explaining the outcome

If any required field is missing, the engine returns ``MANUAL_REVIEW`` with a
reason for each missing field. Otherwise it evaluates three policy checks:

1. Credit‑score must be at least ``config["min_credit_score"]``.
2. EMI‑to‑income ratio must be **≤** ``config["max_emi_ratio"]``.
   The ratio is computed as ``existing_emi / monthly_income``.
3. Income documentation must be uploaded when ``config["require_income_doc"]``
   is ``True``.

If **all** checks pass the decision is ``APPROVE``; if one or more checks
fail the decision is ``REJECT`` and the ``reasons`` list includes a description
of each failing rule.
"""

from __future__ import annotations

from typing import Dict, List, Any

# Default configuration – can be overridden by the caller.
DEFAULT_CONFIG: Dict[str, Any] = {
    "min_credit_score": 650,
    "max_emi_ratio": 0.40,
    "require_income_doc": True,
}


def _missing_fields(case: Dict[str, Any]) -> List[str]:
    """Return a list of required keys that are absent from *case*.

    The required keys are the ones the decision engine expects at minimum.
    """
    required_keys = [
        "monthly_income",
        "existing_emi",
        "credit_score",
        "employment_years",
        "income_document_uploaded",
    ]
    return [k for k in required_keys if k not in case]


def make_decision(case: Dict[str, Any], config: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Return a decision dict for the supplied *case*.

    Parameters
    ----------
    case:
        Mapping containing the input fields described in the module docstring.
    config:
        Optional overrides for policy thresholds. If omitted the
        ``DEFAULT_CONFIG`` is used.

    Returns
    -------
    dict
        ``{"decision": <str>, "reasons": <list[str]>}``
    """
    cfg = DEFAULT_CONFIG if config is None else {**DEFAULT_CONFIG, **config}

    # 1. Validate required fields.
    missing = _missing_fields(case)
    if missing:
        return {
            "decision": "MANUAL_REVIEW",
            "reasons": [f"Missing required field: {field}" for field in missing],
        }

    # Extract values – we know they exist now.
    monthly_income = float(case["monthly_income"])
    existing_emi = float(case["existing_emi"])
    credit_score = float(case["credit_score"])
    income_doc = bool(case["income_document_uploaded"])

    # 2. Compute derived metric.
    emi_ratio = existing_emi / monthly_income if monthly_income != 0 else float("inf")

    # 3. Apply policy checks.
    reasons: List[str] = []

    if credit_score < cfg["min_credit_score"]:
        reasons.append(
            f"Credit score {credit_score:.0f} below minimum {cfg['min_credit_score']}"
        )
    if emi_ratio > cfg["max_emi_ratio"]:
        reasons.append(
            f"EMI ratio {emi_ratio:.2%} exceeds maximum {cfg['max_emi_ratio']:.2%}"
        )
    if cfg["require_income_doc"] and not income_doc:
        reasons.append("Income documentation not uploaded")

    decision = "APPROVE" if not reasons else "REJECT"

    return {"decision": decision, "reasons": reasons}
