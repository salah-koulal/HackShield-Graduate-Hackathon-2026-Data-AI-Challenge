"""Run the integrated VeriClaim pipeline for a stored claim and persist results."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy.orm import Session

from core.orchestrator import ClaimInput, analyze_claim
from database.connection import SessionLocal
from database.models.analysis import AnalysisResult
from database.models.claim import Claim
from database.models.decision_history import DecisionHistory
from database.models.policy import Policy

logger = logging.getLogger(__name__)


def _set_progress(
    db: Session,
    claim: Claim,
    progress: int,
    step: str,
    status_value: str = "processing",
) -> None:
    claim.progress = progress
    claim.current_step = step
    claim.status = status_value
    db.commit()


def _rag_payload(rag_result: Any) -> dict[str, Any]:
    if rag_result is None:
        return {}
    try:
        return rag_result.model_dump(mode="json")
    except AttributeError:
        return {}


def _fraud_payload(fraud_assessment: Any) -> dict[str, Any]:
    return {
        "score": fraud_assessment.fraud.score,
        "signals": list(fraud_assessment.fraud.signals),
        "risk_level": fraud_assessment.risk_level,
        "risk_indicators": fraud_assessment.risk_indicators,
        "consistency": fraud_assessment.consistency.model_dump(mode="json"),
    }


def run_claim_analysis(claim_db_id: uuid.UUID) -> None:
    """Background entry point used by POST /api/claims."""
    db = SessionLocal()
    try:
        claim = db.get(Claim, claim_db_id)
        if claim is None:
            logger.warning("Claim %s disappeared before analysis", claim_db_id)
            return

        policy = db.get(Policy, claim.policy_id)
        if policy is None:
            _set_progress(db, claim, 100, "Analysis failed: policy not found", "failed")
            return

        documents = [
            {
                "original_filename": document.original_filename,
                "file_path": document.file_path,
                "file_type": document.file_type,
            }
            for document in claim.documents
        ]
        declared_at = None
        if claim.created_at is not None:
            declared_at = claim.created_at.isoformat()
            if claim.created_at.tzinfo is None:
                declared_at += "+00:00"
        claim_input = ClaimInput(
            claim_id=claim.claim_id,
            policy_number=policy.policy_number,
            claim_type=claim.claim_type,
            description=claim.description,
            documents=documents,
            policy_details=dict(policy.coverage_details or {}),
            declared_at=declared_at,
        )

        _set_progress(db, claim, 30, "Extracting documents and images")
        result = analyze_claim(claim_input)

        _set_progress(db, claim, 75, "Applying policy and decision engine")
        analysis = AnalysisResult(
            claim_id=claim.id,
            module_name="orchestrator",
            extracted_data=result.extracted_data,
            result={
                "evidence_store": result.evidence_json,
                "rag": _rag_payload(result.rag_result),
                "fraud": _fraud_payload(result.fraud_assessment),
                "decision": {
                    "decision": result.decision.decision,
                    "confidence": result.decision.confidence,
                    "route": result.decision.route,
                    "coverage_decision": result.decision.coverage_decision,
                    "fraud_risk": result.decision.fraud_risk,
                    "citations": result.decision.citations,
                    "details": result.decision.details,
                },
                "risk_indicators": result.risk_indicators,
            },
        )
        db.add(analysis)
        db.add(
            DecisionHistory(
                claim_id=claim.id,
                decision=result.decision.decision,
                confidence=result.decision.confidence,
                reason=result.decision.reason,
            )
        )
        claim.status = "completed"
        claim.progress = 100
        claim.current_step = "Assessment completed"
        db.commit()
    except Exception:  # noqa: BLE001 - background failure must be recorded
        logger.exception("Claim analysis failed")
        db.rollback()
        try:
            claim = db.get(Claim, claim_db_id)
            if claim is not None:
                claim.status = "failed"
                claim.progress = 100
                claim.current_step = "Analysis failed"
                db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("Could not mark claim as failed")
            db.rollback()
    finally:
        db.close()
