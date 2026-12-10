"""Combine fraud rules and cross-modal consistency checks into a Fraud contract object."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from backend.core.schemas import Consistency, Evidence, ExtractionIssue, Fraud
from backend.fraud.consistency import ConsistencyAssessment, check_consistency
from backend.fraud.rules import RuleEvaluation, evaluate_fraud_rules


@dataclass
class FraudAssessment:
    """Combined fraud + consistency output for EvidenceStore and Decision Engine."""

    fraud: Fraud
    consistency: Consistency
    risk_level: str
    risk_indicators: list[dict[str, Any]] = field(default_factory=list)
    rule_evaluation: RuleEvaluation | None = None
    consistency_assessment: ConsistencyAssessment | None = None


def assess_fraud(
    evidences: list[Evidence],
    issues: list[ExtractionIssue] | None = None,
    *,
    policy_details: Mapping[str, Any] | None = None,
) -> FraudAssessment:
    """Score fraud risk and cross-modal consistency without asserting fraud guilt."""
    rule_eval = evaluate_fraud_rules(
        evidences, issues, policy_details=policy_details
    )
    cons_eval = check_consistency(evidences, issues)

    contradiction_score = 0.0
    for item in cons_eval.contradictions:
        severity = item.get("severity", "medium")
        contradiction_score += 0.35 if severity == "high" else 0.20

    total_score = round(min(1.0, rule_eval.score + contradiction_score), 4)

    signals = list(rule_eval.signals)
    for item in cons_eval.contradictions:
        detail = item.get("detail")
        if isinstance(detail, str) and detail not in signals:
            signals.append(detail)

    indicators = list(rule_eval.indicators)
    indicators.extend(cons_eval.contradictions)

    if total_score >= 0.55 or cons_eval.consistency.status == "inconsistent":
        risk_level = "high"
    elif total_score >= 0.25:
        risk_level = "medium"
    else:
        risk_level = "low"

    return FraudAssessment(
        fraud=Fraud(score=total_score, signals=signals),
        consistency=cons_eval.consistency,
        risk_level=risk_level,
        risk_indicators=indicators,
        rule_evaluation=rule_eval,
        consistency_assessment=cons_eval,
    )
