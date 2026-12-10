"""Decision-engine and risk-level regression tests for the synthetic scenarios."""

from core.decision import DecisionInputs, make_decision
from fraud.scorer import assess_fraud


def test_covered_collision_with_deductible():
    decision = make_decision(
        DecisionInputs(
            claim_type="auto",
            description="Lateral impact while parking.",
            coverage_status="manual_review",
            clause_ids=["C-01", "C-05"],
            has_repair_estimate=True,
            has_contract_evidence=True,
            consistency_status="ambiguous",
            risk_level="low",
        )
    )
    assert decision.decision == "covered"
    assert decision.route == "automatic"
    assert "C-01" in decision.citations
    assert "C-05" in decision.citations


def test_missing_repair_estimate_routes_to_human_review():
    decision = make_decision(
        DecisionInputs(
            claim_type="auto",
            description="Front impact at low speed.",
            coverage_status="manual_review",
            clause_ids=["C-03"],
            has_repair_estimate=False,
            has_contract_evidence=True,
            consistency_status="ambiguous",
            risk_level="low",
        )
    )
    assert decision.decision == "manual_review"
    assert decision.route == "human_review"
    assert decision.fraud_risk == "unknown"


def test_mechanical_exclusion_wins_over_fraud_signals():
    decision = make_decision(
        DecisionInputs(
            claim_type="auto",
            description="Engine failure without a collision.",
            coverage_status="manual_review",
            clause_ids=["C-02"],
            has_repair_estimate=True,
            has_contract_evidence=True,
            consistency_status="inconsistent",
            fraud_score=1.0,
            risk_level="high",
        )
    )
    assert decision.decision == "not_covered"
    assert decision.route == "automatic"
    assert decision.fraud_risk == "low"
    assert "C-02" in decision.citations


def test_inconsistent_claim_routes_to_fraud_review():
    decision = make_decision(
        DecisionInputs(
            claim_type="auto",
            description="Major damage reported after an alleged overnight incident.",
            coverage_status="manual_review",
            clause_ids=["C-01", "C-04"],
            has_repair_estimate=True,
            has_contract_evidence=True,
            consistency_status="inconsistent",
            fraud_score=0.7,
            risk_level="high",
        )
    )
    assert decision.decision == "fraud_review"
    assert decision.route == "fraud_review"
    assert decision.fraud_risk == "high"


def test_missing_modalities_alone_do_not_raise_fraud_risk():
    assessment = assess_fraud([], [])
    assert assessment.consistency.status == "ambiguous"
    assert assessment.risk_level == "low"
