import uuid
from typing import Any

from fastapi import HTTPException, status as http_status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.models.analysis import AnalysisResult
from database.models.claim import Claim
from database.models.decision_history import DecisionHistory
from database.models.document import Document
from database.models.policy import Policy
from database.models.user import User
from api.services.file_service import SavedFile

VALID_STATUSES = {"pending", "processing", "completed", "failed"}
INITIAL_STATUS = "processing"
INITIAL_PROGRESS = 10
INITIAL_STEP = "Claim Submitted"


def parse_uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field}; a valid UUID is required",
        )


def validate_status_filter(status_value: str) -> str:
    if status_value not in VALID_STATUSES:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid status '{status_value}'. "
                f"Allowed values: {', '.join(sorted(VALID_STATUSES))}"
            ),
        )
    return status_value


def generate_claim_id(db: Session) -> str:
    existing = db.execute(select(Claim.claim_id)).scalars().all()
    highest = 0
    for claim_id in existing:
        if not claim_id or not claim_id.startswith("CLM-"):
            continue
        try:
            highest = max(highest, int(claim_id[4:]))
        except ValueError:
            continue
    return f"CLM-{highest + 1:03d}"


def create_claim(
    db: Session,
    *,
    user_id: uuid.UUID,
    policy_id: uuid.UUID,
    claim_type: str,
    description: str,
    saved_files: list[SavedFile],
) -> Claim:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Policy not found",
        )

    if policy.user_id != user.id:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail="Policy does not belong to the provided user",
        )

    last_error: Exception | None = None
    for _ in range(5):
        claim = Claim(
            claim_id=generate_claim_id(db),
            user_id=user.id,
            policy_id=policy.id,
            claim_type=claim_type,
            description=description,
            status=INITIAL_STATUS,
            progress=INITIAL_PROGRESS,
            current_step=INITIAL_STEP,
        )
        for saved in saved_files:
            claim.documents.append(
                Document(
                    original_filename=saved.original_filename,
                    stored_filename=saved.stored_filename,
                    file_path=saved.file_path,
                    file_type=saved.file_type,
                    file_size=saved.file_size,
                )
            )
        db.add(claim)
        try:
            db.commit()
            db.refresh(claim)
            return claim
        except IntegrityError as exc:
            db.rollback()
            last_error = exc
            continue

    raise HTTPException(
        status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not generate a unique claim identifier",
    ) from last_error


def get_claim(db: Session, claim_id: str) -> Claim:
    claim = db.execute(
        select(Claim).where(Claim.claim_id == claim_id)
    ).scalar_one_or_none()
    if claim is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Claim '{claim_id}' not found",
        )
    return claim


def get_status(claim: Claim) -> dict[str, Any]:
    return {
        "claim_id": claim.claim_id,
        "status": claim.status,
        "progress": claim.progress,
        "current_step": claim.current_step,
    }


def get_assessment(db: Session, claim: Claim) -> dict[str, Any]:
    analyses = (
        db.execute(
            select(AnalysisResult)
            .where(AnalysisResult.claim_id == claim.id)
            .order_by(AnalysisResult.created_at)
        )
        .scalars()
        .all()
    )

    extracted_data: dict[str, Any] = {}
    risk_indicators: list[Any] = []
    for analysis in analyses:
        if isinstance(analysis.extracted_data, dict):
            extracted_data.update(analysis.extracted_data)
        if isinstance(analysis.result, dict):
            indicators = analysis.result.get("risk_indicators")
            if isinstance(indicators, list):
                risk_indicators.extend(indicators)

    latest_decision = db.execute(
        select(DecisionHistory)
        .where(DecisionHistory.claim_id == claim.id)
        .order_by(DecisionHistory.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if latest_decision is None:
        assessment = {
            "decision": "manual_review",
            "confidence": None,
            "reason": "Assessment is not yet available",
            "route": "human_review",
        }
    else:
        decision_value = latest_decision.decision
        route = {
            "covered": "automatic",
            "not_covered": "automatic",
            "fraud_review": "fraud_review",
        }.get(decision_value, "human_review")
        assessment = {
            "decision": decision_value,
            "confidence": latest_decision.confidence,
            "reason": latest_decision.reason or "",
            "route": route,
        }

    return {
        "claim_id": claim.claim_id,
        "status": claim.status,
        "extracted_data": extracted_data,
        "risk_indicators": risk_indicators,
        "assessment": assessment,
    }


def latest_decision_for_claim(db: Session, claim_id: uuid.UUID) -> str | None:
    decision = db.execute(
        select(DecisionHistory.decision)
        .where(DecisionHistory.claim_id == claim_id)
        .order_by(DecisionHistory.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return decision


def list_claims(
    db: Session,
    *,
    user_id: uuid.UUID | None = None,
    status_value: str | None = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[dict[str, Any]], int]:
    filters = []
    if user_id is not None:
        filters.append(Claim.user_id == user_id)
    if status_value is not None:
        filters.append(Claim.status == status_value)

    total = db.execute(
        select(func.count()).select_from(Claim).where(*filters)
    ).scalar_one()

    claims = (
        db.execute(
            select(Claim)
            .where(*filters)
            .order_by(Claim.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        .scalars()
        .all()
    )

    items = [
        {
            "claim_id": claim.claim_id,
            "claim_type": claim.claim_type,
            "status": claim.status,
            "decision": latest_decision_for_claim(db, claim.id),
            "created_at": claim.created_at.date().isoformat(),
        }
        for claim in claims
    ]
    return items, total
