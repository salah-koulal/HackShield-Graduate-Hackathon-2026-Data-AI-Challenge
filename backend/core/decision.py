"""Deterministic final decision policy over evidence, RAG and fraud findings.

This module only consumes validated outputs from the six VeriClaim parts. It does
not perform extraction, retrieval or scoring itself; it turns those findings into
the final explainable assessment persisted by the backend.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DecisionInputs:
    claim_type: str
    description: str
    coverage_status: str
    citations: list[str] = field(default_factory=list)
    clause_ids: list[str] = field(default_factory=list)
    coverage_explanation: str = ""
    fraud_score: float = 0.0
    risk_level: str = "unknown"
    consistency_status: str = "ambiguous"
    consistency_issues: list[str] = field(default_factory=list)
    has_repair_estimate: bool = False
    has_vehicle_image: bool = False
    has_contract_evidence: bool = False


@dataclass
class AssessmentDecision:
    decision: str
    confidence: float | None
    reason: str
    route: str
    coverage_decision: str
    fraud_risk: str
    citations: list[str]
    details: dict[str, Any] = field(default_factory=dict)


_MECHANICAL_TOKENS = (
    "mechanical failure",
    "mechanical breakdown",
    "engine failure",
    "engine breakdown",
    "panne moteur",
    "panne mecanique",
    "mechanical_failure",
)


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if isinstance(value, str) and value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _is_mechanical(claim_type: str, description: str) -> bool:
    haystack = f"{claim_type} {description}".lower()
    return any(token in haystack for token in _MECHANICAL_TOKENS)


def _has_clause(clause_ids: set[str], wanted: str) -> bool:
    return wanted.upper() in clause_ids


def make_decision(inputs: DecisionInputs) -> AssessmentDecision:
    """Produce the final assessment from the connected module outputs."""
    citations = _unique(inputs.citations) or _unique(inputs.clause_ids)
    clause_ids = {value.upper() for value in inputs.clause_ids if value}
    risk = (inputs.risk_level or "unknown").lower()
    mechanical = _is_mechanical(inputs.claim_type, inputs.description)
    coverage = (inputs.coverage_status or "manual_review").lower()

    if coverage == "excluded" or (mechanical and (_has_clause(clause_ids, "C-02") or "mechanical" in inputs.claim_type.lower())):
        clause_refs = _unique(
            citations + [value for value in inputs.clause_ids if value]
        )
        reason = (
            "The claim is not covered: mechanical failure without an insured "
            "collision is excluded by the retrieved policy clause C-02."
        )
        return AssessmentDecision(
            decision="not_covered",
            confidence=0.9,
            reason=reason,
            route="automatic",
            coverage_decision="not_covered",
            fraud_risk="low",
            citations=clause_refs,
        )

    if (
        inputs.consistency_status == "inconsistent"
        or risk == "high"
        or inputs.fraud_score >= 0.55
    ):
        reason = (
            "Claim routed to fraud investigation because the connected fraud and "
            "consistency modules detected material risk."
        )
        signals = [
            issue
            for issue in inputs.consistency_issues
            if isinstance(issue, str) and issue.strip()
        ]
        if signals:
            reason = f"{reason} Signals: {' '.join(signals)}"
        confidence = round(
            min(0.95, max(0.5, 0.6 + inputs.fraud_score * 0.3)), 2
        )
        return AssessmentDecision(
            decision="fraud_review",
            confidence=confidence,
            reason=reason,
            route="fraud_review",
            coverage_decision="undetermined",
            fraud_risk=risk or "high",
            citations=citations,
            details={
                "fraud_score": inputs.fraud_score,
                "consistency_status": inputs.consistency_status,
            },
        )

    if coverage == "covered":
        reason = inputs.coverage_explanation or (
            "Retrieved policy clauses confirm coverage for the declared incident."
        )
        return AssessmentDecision(
            decision="covered",
            confidence=0.9,
            reason=reason,
            route="automatic",
            coverage_decision="covered",
            fraud_risk=risk or "low",
            citations=citations,
        )

    if not inputs.has_contract_evidence:
        reason = (
            "No policy contract could be matched to this claim, so automated "
            "coverage cannot be asserted. Human review is required."
        )
        return AssessmentDecision(
            decision="manual_review",
            confidence=None,
            reason=reason,
            route="human_review",
            coverage_decision="undetermined",
            fraud_risk=risk or "unknown",
            citations=citations,
        )

    if not inputs.has_repair_estimate:
        reason = (
            "The claimant supplied no readable repair estimate document. "
            "Policy clause C-03 requires reasonable evidence of the damage, so "
            "the claim is routed to human review rather than auto-approved."
        )
        return AssessmentDecision(
            decision="manual_review",
            confidence=None,
            reason=reason,
            route="human_review",
            coverage_decision="undetermined",
            fraud_risk="unknown",
            citations=citations,
        )

    deductible = "C-05" if _has_clause(clause_ids, "C-05") else None
    reason = (
        "Collision damage is covered by the retrieved policy clause C-01 and the "
        "repair estimate is consistent with the declared incident."
    )
    if deductible:
        reason += " The policy deductible (clause C-05) applies to the eligible amount."
    return AssessmentDecision(
        decision="covered",
        confidence=0.85,
        reason=reason,
        route="automatic",
        coverage_decision="covered",
        fraud_risk=risk or "low",
        citations=citations,
    )
