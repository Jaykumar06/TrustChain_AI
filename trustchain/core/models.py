'''Data models for TrustChain AI'''

from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class Evidence:
    """A single piece of evidence.

    Attributes:
        field: Name of the data field (e.g., 'monthly_income').
        value: The observed value.
        source: Identifier of the source (e.g., 'user_input', 'uploaded_doc').
        timestamp: When the evidence was collected.
        status: Status of the evidence (e.g., 'valid', 'invalid').
        reliability_score: Float between 0 and 1 indicating trustworthiness.
    """
    field: str
    value: Any
    source: str
    timestamp: datetime
    status: str
    reliability_score: float

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        # Convert datetime to ISO string for JSON friendliness
        data["timestamp"] = self.timestamp.isoformat()
        return data


@dataclass
class Conflict:
    """Represents a conflict between multiple evidence items for the same field."""
    field: str
    evidences: List[Evidence]
    resolved: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "field": self.field,
            "evidences": [e.to_dict() for e in self.evidences],
            "resolved": self.resolved,
        }


@dataclass
class PolicyCheck:
    """Result of evaluating a single policy rule."""
    rule_name: str
    passed: bool
    details: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AuditResult:
    """Overall audit outcome for a decision request."""
    compliant: bool
    conflicts: List[Conflict]
    policy_checks: List[PolicyCheck]
    evidence_quality_score: float
    notes: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "compliant": self.compliant,
            "conflicts": [c.to_dict() for c in self.conflicts],
            "policy_checks": [p.to_dict() for p in self.policy_checks],
            "evidence_quality_score": self.evidence_quality_score,
            "notes": self.notes,
        }


@dataclass
class DecisionTrace:
    """Machine‑readable trace of a decision request and its processing steps."""
    request_id: str
    input_data: Dict[str, Any]
    evidences: List[Evidence]
    decision: str
    confidence: float
    audit: AuditResult
    timestamp: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "input_data": self.input_data,
            "evidences": [e.to_dict() for e in self.evidences],
            "decision": self.decision,
            "confidence": self.confidence,
            "audit": self.audit.to_dict(),
            "timestamp": self.timestamp.isoformat(),
        }
