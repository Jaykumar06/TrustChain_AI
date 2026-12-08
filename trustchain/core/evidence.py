"""Evidence handling utilities.

This module converts raw input dictionaries into a list of :class:`Evidence`
objects defined in ``trustchain.core.models``.

The function ``build_evidence`` expects a *case* mapping where each field can be
provided in one of two ways:

1. **Simple value** – ``case["monthly_income"] = 5000``.  In this case the
   source is inferred from a companion ``_<field>_source`` entry if present;
   otherwise a default source is used (see ``DEFAULT_SOURCE_MAP``).
2. **Multiple sources** – ``case["monthly_income"] = [
       {"value": 5000, "source": "income_document"},
       {"value": 4800, "source": "user_declaration"},
   ]``.  Each dict yields a separate :class:`Evidence` instance.

The source reliability table is configurable via ``SOURCE_RELIABILITY``.
If a source is unknown, a fallback reliability of ``0.5`` is used.

The ``status`` field follows these rules:
* ``verified``   – reliability ≥ 0.7 and *only one* source for the field.
* ``unverified`` – reliability < 0.7 and a single source.
* ``conflicting`` – the field appears from two or more distinct sources.

All evidence objects receive the current UTC timestamp.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from .models import Evidence

# ---------------------------------------------------------------------------
# Configuration tables
# ---------------------------------------------------------------------------

# Default source for each field when the caller does not explicitly provide a
# ``_<field>_source`` key.  These defaults map the domain‑specific fields to the
# most likely evidence source.
DEFAULT_SOURCE_MAP: Dict[str, str] = {
    "monthly_income": "income_document",
    "existing_emi": "user_declaration",
    "credit_score": "credit_report",
    "employment_years": "employment_document",
    "income_document_uploaded": "user_declaration",
}

# Reliability scores for known sources (0‑1 range).  Values are taken from the
# specification.
SOURCE_RELIABILITY: Dict[str, float] = {
    "credit_report": 0.95,
    "income_document": 0.9,
    "employment_document": 0.85,
    "user_declaration": 0.5,
}

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _reliability_for(source: str) -> float:
    """Return the reliability score for *source*.

    If the source is not known, a conservative default of ``0.5`` is used.
    """
    return SOURCE_RELIABILITY.get(source, 0.5)


def _status_for(reliability: float, source_count: int) -> str:
    """Derive the *status* string from reliability and source count.

    * ``source_count`` > 1 → ``"conflicting"``
    * otherwise → ``"verified"`` if reliability ≥ 0.7 else ``"unverified"``
    """
    if source_count > 1:
        return "conflicting"
    return "verified" if reliability >= 0.7 else "unverified"


def _extract_field_entries(case: Dict[str, Any], field: str) -> List[Dict[str, Any]]:
    """Return a list of ``{"value": ..., "source": ...}`` dicts for *field*.

    The *case* dict may encode the data in two ways:

    1. ``case[field]`` is a scalar – a single entry is created.  The source is
       taken from ``case.get(f"{field}_source")`` or the default mapping.
    2. ``case[field]`` is a list of mapping objects each containing ``value``
       and ``source`` keys – every item becomes a separate entry.
    """
    raw = case.get(field)
    if raw is None:
        return []
    if isinstance(raw, list):
        entries = []
        for entry in raw:
            if isinstance(entry, dict) and "value" in entry and "source" in entry:
                entries.append({"value": entry["value"], "source": entry["source"]})
        return entries
    # Simple scalar value
    source = case.get(f"{field}_source", DEFAULT_SOURCE_MAP.get(field, "user_declaration"))
    return [{"value": raw, "source": source}]

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_evidence(case: Dict[str, Any]) -> List[Evidence]:
    """Convert a raw *case* dict into a list of :class:`Evidence` objects.

    Parameters
    ----------
    case:
        Mapping containing raw input data.  Fields that are recognised are
        converted; unknown fields are ignored.

    Returns
    -------
    list[Evidence]
        One ``Evidence`` per field‑source combination.
    """
    relevant_fields = [
        "monthly_income",
        "existing_emi",
        "credit_score",
        "employment_years",
        "income_document_uploaded",
    ]

    # Track distinct source counts per field for status calculation.
    source_counts: Dict[str, int] = {}
    field_entries: Dict[str, List[Dict[str, Any]]] = {}

    for field in relevant_fields:
        entries = _extract_field_entries(case, field)
        if not entries:
            continue
        field_entries[field] = entries
        source_counts[field] = len({e["source"] for e in entries})

    evidences: List[Evidence] = []
    now = datetime.utcnow()
    for field, entries in field_entries.items():
        for entry in entries:
            source = entry["source"]
            reliability = _reliability_for(source)
            status = _status_for(reliability, source_counts[field])
            evidences.append(
                Evidence(
                    field=field,
                    value=entry["value"],
                    source=source,
                    timestamp=now,
                    status=status,
                    reliability_score=reliability,
                )
            )
    return evidences
