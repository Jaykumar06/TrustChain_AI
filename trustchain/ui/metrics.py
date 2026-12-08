"""Read-only SQLite queries and metric aggregations for the UI layer."""

from __future__ import annotations

import json
from typing import Any, Dict, List

MAX_HISTORY_RESULTS = 5


def prune_case_history(conn, max_results: int = MAX_HISTORY_RESULTS) -> int:
    """Keep only the newest *max_results* cases (cascading to traces and outcomes)."""
    cur = conn.execute(
        """
        DELETE FROM cases
        WHERE id NOT IN (
            SELECT id
            FROM cases
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        )
        """,
        (max_results,),
    )
    conn.commit()
    return cur.rowcount


def fetch_case_timeline(conn, limit: int = MAX_HISTORY_RESULTS) -> List[Dict[str, Any]]:
    """Return the most recent *limit* cases joined with latest trace and outcome."""
    cur = conn.execute(
        """
        SELECT
            c.case_id,
            c.created_at,
            c.payload,
            (
                SELECT t.json
                FROM traces t
                WHERE t.case_id = c.case_id
                ORDER BY t.id DESC
                LIMIT 1
            ) AS trace_json,
            (
                SELECT o.outcome
                FROM outcomes o
                WHERE o.case_id = c.case_id
                ORDER BY o.id DESC
                LIMIT 1
            ) AS latest_outcome,
            (
                SELECT o.recorded_at
                FROM outcomes o
                WHERE o.case_id = c.case_id
                ORDER BY o.id DESC
                LIMIT 1
            ) AS outcome_recorded_at
        FROM cases c
        ORDER BY c.created_at DESC, c.id DESC
        LIMIT ?
        """,
        (limit,),
    )

    records: List[Dict[str, Any]] = []
    for case_id, created_at, payload_str, trace_str, outcome, outcome_at in cur.fetchall():
        trace = json.loads(trace_str) if trace_str else {}
        payload = json.loads(payload_str) if payload_str else {}
        records.append(
            {
                "case_id": case_id,
                "created_at": created_at,
                "payload": payload,
                "trace": trace,
                "decision": trace.get("decision", "UNKNOWN"),
                "recommended_action": trace.get("recommended_action", trace.get("decision", "UNKNOWN")),
                "evidence_quality": trace.get("evidence_quality"),
                "audit_status": trace.get("audit_status", "UNKNOWN"),
                "conflicts_count": len(trace.get("conflicts", [])),
                "missing_count": len(trace.get("missing_information", [])),
                "outcome": outcome,
                "outcome_recorded_at": outcome_at,
            }
        )
    return records


def compute_outcome_metrics(timeline: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute portfolio & audit performance metrics from historical traces and outcomes."""
    total_cases = len(timeline)
    if total_cases == 0:
        return {
            "total_cases": 0,
            "evaluated_count": 0,
            "accuracy": None,
            "fpr": None,
            "fnr": None,
            "conflict_freq": 0.0,
            "manual_review_pct": 0.0,
            "decision_counts": {"APPROVE": 0, "MANUAL_REVIEW": 0, "REJECT": 0},
            "outcome_counts": {"Repaid": 0, "Defaulted": 0, "Active": 0},
            "confusion": {"tp": 0, "fp": 0, "tn": 0, "fn": 0},
        }

    conflict_cases = sum(1 for item in timeline if item["conflicts_count"] > 0)
    manual_review_cases = sum(1 for item in timeline if item["recommended_action"] == "MANUAL_REVIEW")

    decision_counts = {"APPROVE": 0, "MANUAL_REVIEW": 0, "REJECT": 0}
    outcome_counts = {"Repaid": 0, "Defaulted": 0, "Active": 0}

    tp = fp = tn = fn = 0
    for item in timeline:
        action = item["recommended_action"]
        if action in decision_counts:
            decision_counts[action] += 1

        outcome = item["outcome"]
        if outcome in outcome_counts:
            outcome_counts[outcome] += 1

        # Binary evaluation on finalized outcomes (Repaid vs Defaulted) for clear APPROVE/REJECT decisions.
        if outcome in {"Repaid", "Defaulted"} and action in {"APPROVE", "REJECT"}:
            if action == "APPROVE" and outcome == "Repaid":
                tp += 1
            elif action == "APPROVE" and outcome == "Defaulted":
                fp += 1
            elif action == "REJECT" and outcome == "Defaulted":
                tn += 1
            elif action == "REJECT" and outcome == "Repaid":
                fn += 1

    evaluated = tp + fp + tn + fn
    accuracy = ((tp + tn) / evaluated) if evaluated > 0 else None
    fpr = (fp / (fp + tn)) if (fp + tn) > 0 else None
    fnr = (fn / (fn + tp)) if (fn + tp) > 0 else None

    return {
        "total_cases": total_cases,
        "evaluated_count": evaluated,
        "accuracy": accuracy,
        "fpr": fpr,
        "fnr": fnr,
        "conflict_freq": conflict_cases / total_cases,
        "manual_review_pct": manual_review_cases / total_cases,
        "decision_counts": decision_counts,
        "outcome_counts": outcome_counts,
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
    }
