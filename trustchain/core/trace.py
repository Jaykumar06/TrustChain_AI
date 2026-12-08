"""Decision trace utilities.

Provides helpers to generate a comprehensive decision trace (machine‑readable JSON)
and to persist/retrieve traces via SQLite.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import List, Dict, Any

from .models import Evidence, Conflict, PolicyCheck, AuditResult, DecisionTrace


def generate_decision_trace(
    case_id: str,
    case: Dict[str, Any],
    decision: Dict[str, Any],
    evidence: List[Evidence],
    audit: AuditResult,
    confidence: float | None = None,
) -> str:
    """Create a JSON string representing the full decision trace.

    The JSON contains the fields required by the user request:
    ``case_id, timestamp, decision, evidence, conflicts, missing_information,
    policy_checks, confidence, evidence_quality, audit_status,
    recommended_action``.
    """
    timestamp = datetime.utcnow().isoformat()
    # Confidence may be supplied directly; otherwise attempt to read from the
    # decision dict (some future decision engines may include it).
    confidence_val = confidence if confidence is not None else decision.get("confidence", 0.0)

    # Detect missing information from the audit notes (if present) – the audit
    # itself already knows what is missing, but we expose a simple list for the
    # trace.
    missing_info: List[str] = []
    if audit.notes:
        for part in audit.notes.split("Missing required fields:"):
            if len(part.strip()) == 0:
                continue
            missing_info = [p.strip() for p in part.split(',') if p.strip()]
            break

    trace_dict: Dict[str, Any] = {
        "case_id": case_id,
        "timestamp": timestamp,
        "decision": decision["decision"],
        "confidence": confidence_val,
        "evidence": [ev.to_dict() for ev in evidence],
        "conflicts": [c.to_dict() for c in audit.conflicts],
        "missing_information": missing_info,
        "policy_checks": [pc.to_dict() for pc in audit.policy_checks],
        "evidence_quality": audit.evidence_quality_score,
        "audit_status": "COMPLIANT" if audit.compliant else "NON_COMPLIANT",
        "recommended_action": (
            "MANUAL_REVIEW" if audit.notes and "MANUAL_REVIEW" in audit.notes else decision["decision"]
        ),
        "audit_notes": audit.notes,
    }
    return json.dumps(trace_dict, indent=2)


# ---------------------------------------------------------------------------
# SQLite persistence helpers – thin wrappers around the DB connection.
# ---------------------------------------------------------------------------

def save_trace_to_db(conn, case_id: str, trace_json: str) -> None:
    """Insert a trace JSON string into the ``traces`` table.

    ``traces`` schema (see db/database.py):
    ``id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, timestamp TEXT, json TEXT``.
    """
    conn.execute(
        "INSERT INTO traces (case_id, timestamp, json) VALUES (?, ?, ?)",
        (case_id, datetime.utcnow().isoformat(), trace_json),
    )
    conn.commit()


def fetch_traces_by_case_id(conn, case_id: str) -> List[Dict[str, Any]]:
    """Return all stored trace JSON objects for *case_id* as dictionaries.
    """
    cur = conn.execute("SELECT json FROM traces WHERE case_id = ? ORDER BY id", (case_id,))
    rows = cur.fetchall()
    return [json.loads(row[0]) for row in rows]


def list_case_history(conn) -> List[Dict[str, Any]]:
    """Return a summary list of all cases recorded in the ``cases`` table.
    Each entry contains ``case_id`` and ``created_at``.
    """
    cur = conn.execute("SELECT case_id, created_at FROM cases ORDER BY created_at DESC")
    return [{"case_id": row[0], "created_at": row[1]} for row in cur.fetchall()]
