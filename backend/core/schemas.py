"""Typed counterpart of contracts/evidence-store.schema.json."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class ContractModel(BaseModel):
    # The official schema permits extra properties. Preserve those extensions.
    model_config = ConfigDict(extra="allow", strict=True, allow_inf_nan=False)
    __pydantic_extra__: dict[str, JsonValue] = Field(init=False)


Score = Annotated[float, Field(ge=0, le=1)]
EvidenceId = Annotated[str, Field(pattern=r"^ev-[a-z0-9-]+$")]


class Evidence(ContractModel):
    evidence_id: EvidenceId
    source_type: Literal["form", "image", "pdf", "audio", "contract"]
    claim: str
    confidence: Score
    source_ref: str = ""
    attributes: dict[str, JsonValue] = Field(default_factory=dict)


class ExtractionIssue(ContractModel):
    source_ref: str
    code: Literal["invalid_input", "low_quality", "extraction_failed"]
    message: str


def require_unique_ids(evidences: list[Evidence]) -> None:
    seen: set[str] = set()
    for evidence in evidences:
        if evidence.evidence_id in seen:
            raise ValueError(f"Duplicate evidence_id: {evidence.evidence_id}")
        seen.add(evidence.evidence_id)


class ExtractionResult(ContractModel):
    evidences: list[Evidence] = Field(default_factory=list)
    issues: list[ExtractionIssue] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_evidence_ids(self) -> "ExtractionResult":
        require_unique_ids(self.evidences)
        return self


class Fraud(ContractModel):
    score: Score
    signals: list[str]


class Consistency(ContractModel):
    status: Literal["consistent", "ambiguous", "inconsistent"]
    issues: list[str]


class EvidenceStore(ContractModel):
    claim_id: str
    domain: Literal["auto"]
    evidences: list[Evidence]
    fraud: Fraud
    consistency: Consistency
    # Official schema allows this extension; do not discard extraction failures.
    extraction_issues: list[ExtractionIssue] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_evidence_ids(self) -> "EvidenceStore":
        require_unique_ids(self.evidences)
        return self
