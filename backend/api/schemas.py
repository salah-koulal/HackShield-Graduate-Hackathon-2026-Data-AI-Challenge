from typing import Any

from pydantic import BaseModel, Field


class ClaimCreateResponse(BaseModel):
    claim_id: str
    status: str
    message: str


class ClaimStatusResponse(BaseModel):
    claim_id: str
    status: str
    progress: int
    current_step: str | None = None


class AssessmentDecision(BaseModel):
    decision: str
    confidence: float | None = None
    reason: str
    route: str | None = None


class ClaimAssessmentResponse(BaseModel):
    claim_id: str
    status: str
    extracted_data: dict[str, Any] = Field(default_factory=dict)
    risk_indicators: list[Any] = Field(default_factory=list)
    assessment: AssessmentDecision


class ClaimListItem(BaseModel):
    claim_id: str
    claim_type: str
    status: str
    decision: str | None = None
    created_at: str


class ClaimListResponse(BaseModel):
    claims: list[ClaimListItem]
    total: int
    skip: int
    limit: int
