"""Machine‑learning model utilities.

A small synthetic loan‑eligibility dataset is generated on first import and a
scikit‑learn classifier (Logistic Regression) is trained. The public API
consists of a single ``predict`` function that accepts a *case* dictionary with
the same keys used by the rule‑based engine and returns a tuple ``(label,
probability)`` where ``label`` is ``"APPROVE"`` or ``"REJECT"`` and ``probability``
is the model’s predicted probability for the *APPROVE* class.
"""

from __future__ import annotations

import numpy as np
from typing import Dict, Any, Tuple

from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

# ---------------------------------------------------------------------------
# Synthetic data generation
# ---------------------------------------------------------------------------

def _generate_synthetic_data(n_samples: int = 2000, random_state: int = 42):
    rng = np.random.default_rng(random_state)
    # Features similar to the loan use‑case
    monthly_income = rng.integers(2000, 15000, size=n_samples)
    existing_emi = rng.integers(0, 5000, size=n_samples)
    credit_score = rng.integers(300, 850, size=n_samples)
    employment_years = rng.integers(0, 20, size=n_samples)
    income_doc = rng.choice([0, 1], size=n_samples, p=[0.2, 0.8])
    # Simple rule to generate a label – gives a realistic signal for the classifier.
    emi_ratio = existing_emi / monthly_income
    label = (
        (credit_score >= 650)
        & (emi_ratio <= 0.40)
        & (income_doc == 1)
    ).astype(int)
    X = np.column_stack(
        [monthly_income, existing_emi, credit_score, employment_years, income_doc]
    )
    y = label
    return X, y

# Train once at import time
_X, _y = _generate_synthetic_data()
X_train, X_test, y_train, y_test = train_test_split(_X, _y, test_size=0.2, random_state=0)
_model = LogisticRegression(max_iter=1000)
_model.fit(X_train, y_train)
_accuracy = accuracy_score(y_test, model.predict(X_test))  # sanity check

# ---------------------------------------------------------------------------
# Public prediction API
# ---------------------------------------------------------------------------

def _case_to_features(case: Dict[str, Any]) -> np.ndarray:
    """Convert a case dict to a feature vector expected by the classifier.

    Missing numeric fields are filled with 0. ``income_document_uploaded`` is cast to 0/1.
    """
    monthly_income = float(case.get("monthly_income", 0))
    existing_emi = float(case.get("existing_emi", 0))
    credit_score = float(case.get("credit_score", 0))
    employment_years = float(case.get("employment_years", 0))
    income_doc = 1 if case.get("income_document_uploaded", False) else 0
    return np.array([monthly_income, existing_emi, credit_score, employment_years, income_doc]).reshape(1, -1)


def predict(case: Dict[str, Any]) -> Tuple[str, float]:
    """Predict loan eligibility for *case* using the trained model.

    Returns ``("APPROVE"|"REJECT", probability)`` where probability is the model
    confidence for the APPROVE class.
    """
    X = _case_to_features(case)
    prob = float(model.predict_proba(X)[0, 1])
    label = "APPROVE" if prob >= 0.5 else "REJECT"
    return label, prob
