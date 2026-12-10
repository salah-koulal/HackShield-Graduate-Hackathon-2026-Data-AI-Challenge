"""Connect parsing, RAG, vision, fraud detection, EvidenceStore and decision.

The orchestrator is pure coordination glue: every extraction, retrieval, scoring
and decision is delegated to the corresponding VeriClaim module. It builds the
official EvidenceStore contract and returns the final assessment payload used by
the backend database and the frontend.
"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.core.decision import AssessmentDecision, DecisionInputs, make_decision
from backend.core.evidence_store import build_evidence_store, make_evidence_id
from backend.core.schemas import Evidence, ExtractionIssue, ExtractionResult
from backend.fraud import assess_fraud
from backend.parsing.form_parser import parse_form
from backend.parsing.pdf_parser import parse_pdf
from backend.parsing.validator import validate_attachments
from backend.rag.retriever import ClaimRAGInput
from backend.vision.detector import analyze_image
from config import settings

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SYNTHETIC_POLICY = (
    _REPO_ROOT
    / "data"
    / "synthetic-dataset"
    / "contracts"
    / "auto-policy-synthetic.md"
)

_INCIDENT_DATE_RE = re.compile(
    r"incident\s+date\s*:\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE
)
_LOCATION_RE = re.compile(r"location\s*:\s*([^|\n]+)", re.IGNORECASE)
_AMOUNT_RE = re.compile(
    r"estimated\s+amount\s*:\s*([0-9]+(?:[.,][0-9]+)?)", re.IGNORECASE
)

_RAG_MODULE: Any | None = None
_RAG_LOCK = threading.Lock()
_INDEXED_POLICIES: set[str] = set()

_DOCUMENT_SUFFIXES = {".pdf", ".txt"}
_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


@dataclass
class ClaimInput:
    claim_id: str
    policy_number: str
    claim_type: str
    description: str
    documents: list[dict[str, Any]] = field(default_factory=list)
    policy_details: dict[str, Any] = field(default_factory=dict)
    declared_at: str | None = None


@dataclass
class OrchestrationResult:
    evidence_store: Any
    decision: AssessmentDecision
    rag_result: Any
    fraud_assessment: Any
    extracted_data: dict[str, Any]
    risk_indicators: list[Any]
    evidence_json: dict[str, Any]


def _get_rag_module() -> Any:
    global _RAG_MODULE
    if _RAG_MODULE is None:
        from backend.rag import RAGModule

        _RAG_MODULE = RAGModule()
    return _RAG_MODULE


def _ensure_policy_indexed(policy_number: str, claim_type: str) -> bool:
    """Index the official synthetic contract for auto policies on first use."""
    if claim_type.lower() != "auto":
        return False
    key = str(policy_number)
    with _RAG_LOCK:
        if key in _INDEXED_POLICIES:
            return True
        if not _SYNTHETIC_POLICY.is_file():
            logger.warning(
                "Synthetic policy contract missing at %s", _SYNTHETIC_POLICY
            )
            return False
        try:
            _get_rag_module().index_file(
                str(_SYNTHETIC_POLICY),
                policy_id=key,
                document_id="auto-policy-synthetic",
            )
            _INDEXED_POLICIES.add(key)
            return True
        except Exception:  # noqa: BLE001 - retrieval must degrade to review
            logger.exception("Could not index policy %s", key)
            return False


def _parse_amount(value: str) -> float | None:
    try:
        return float(value.replace(",", "."))
    except (TypeError, ValueError):
        return None


def _build_form_payload(claim: ClaimInput) -> dict[str, Any] | None:
    description = claim.description or ""
    date_match = _INCIDENT_DATE_RE.search(description)
    if date_match is None:
        return None

    payload: dict[str, Any] = {
        "claim_id": claim.claim_id,
        "policy_id": claim.policy_number,
        "incident": {
            "date": date_match.group(1),
            "description": description,
            "type": claim.claim_type,
        },
        "attachments": [
            Path(str(document.get("file_path", ""))).name
            for document in claim.documents
            if document.get("file_path")
        ],
    }

    location_match = _LOCATION_RE.search(description)
    if location_match:
        payload["incident"]["location"] = location_match.group(1).strip()

    amount_match = _AMOUNT_RE.search(description)
    if amount_match:
        amount = _parse_amount(amount_match.group(1))
        if amount is not None:
            payload["estimated_amount_eur"] = amount

    if claim.declared_at:
        payload["declared_at"] = claim.declared_at
    payload["reported_by"] = "policyholder"
    return payload


def _contract_evidence(rag_result: Any) -> ExtractionResult:
    result = ExtractionResult()
    seen_references: set[str] = set()
    for clause in getattr(rag_result, "relevant_clauses", []) or []:
        clause_id = getattr(clause, "clause_id", None)
        category = getattr(clause, "category", "general")
        if not clause_id and category == "general":
            continue
        reference = str(getattr(clause, "reference", "") or clause_id or getattr(clause, "chunk_id", ""))
        if reference and reference in seen_references:
            continue
        seen_references.add(reference)
        raw_score = getattr(clause, "similarity_score", 0.0) or 0.0
        confidence = max(0.0, min(1.0, float(raw_score)))
        result.evidences.append(
            Evidence(
                evidence_id=make_evidence_id(
                    "contract", str(getattr(clause, "chunk_id", reference)), "clause"
                ),
                source_type="contract",
                source_ref=str(reference),
                claim=(
                    f"{getattr(clause, 'clause_id', None) or 'Policy clause'}: "
                    f"{str(getattr(clause, 'content', ''))[:280]}"
                ),
                confidence=confidence,
                attributes={
                    "clause_id": getattr(clause, "clause_id", None),
                    "section": getattr(clause, "section", None),
                    "category": getattr(clause, "category", None),
                    "policy_id": getattr(clause, "policy_id", None),
                    "reference": reference,
                },
            )
        )
    return result


def _extraction_information(
    claim: ClaimInput, evidences: list[Evidence]
) -> dict[str, Any]:
    information: dict[str, Any] = {
        "claim_type": claim.claim_type,
        "description": claim.description,
        "policy_number": claim.policy_number,
    }
    ignored = {"source_excerpt", "occurrence_refs", "prompts", "scores"}
    for evidence in evidences:
        for key, value in evidence.attributes.items():
            if key in ignored or value is None:
                continue
            information.setdefault(key, value)
    return information


def _extract_document(document: dict[str, Any], claim_id: str) -> ExtractionResult:
    file_path = Path(str(document.get("file_path", "")))
    original = str(document.get("original_filename") or file_path.name)
    source_key = f"{claim_id}/{original}"
    suffix = file_path.suffix.lower()
    if suffix in _DOCUMENT_SUFFIXES:
        return parse_pdf(file_path, source_key=source_key)
    if suffix in _IMAGE_SUFFIXES:
        return analyze_image(file_path, source_key=source_key)
    return ExtractionResult(
        issues=[
            ExtractionIssue(
                source_ref=source_key,
                code="invalid_input",
                message=f"Unsupported attachment extension '{suffix}'",
            )
        ]
    )


def analyze_claim(claim: ClaimInput) -> OrchestrationResult:
    """Run every module for one claim and return the integrated assessment."""
    results: list[ExtractionResult] = []

    form_payload = _build_form_payload(claim)
    if form_payload is None:
        results.append(
            ExtractionResult(
                issues=[
                    ExtractionIssue(
                        source_ref="form.json#/incident/date",
                        code="invalid_input",
                        message=(
                            "No YYYY-MM-DD incident date was provided in the claim "
                            "description; form evidence was not extracted."
                        ),
                    )
                ]
            )
        )
    else:
        form_result = parse_form(form_payload)
        validation = None
        try:
            from backend.parsing.validator import validate_form

            validation = validate_form(form_payload)
        except Exception:  # noqa: BLE001 - validation issues are non-fatal
            validation = None
        if validation is not None and validation.claim is not None:
            try:
                form_result.issues.extend(
                    validate_attachments(
                        validation.claim,
                        base_dir=settings.upload_path,
                        allowed_root=settings.upload_path,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Attachment validation failed: %s", exc)
        results.append(form_result)

    for document in claim.documents:
        try:
            results.append(_extract_document(document, claim.claim_id))
        except Exception as exc:  # noqa: BLE001 - one bad file must not stop others
            logger.exception("Document extraction failed")
            results.append(
                ExtractionResult(
                    issues=[
                        ExtractionIssue(
                            source_ref=str(document.get("original_filename", "document")),
                            code="extraction_failed",
                            message=f"Extraction failed: {exc}",
                        )
                    ]
                )
            )

    _ensure_policy_indexed(claim.policy_number, claim.claim_type)
    rag_result = None
    try:
        rag = _get_rag_module()
        rag_result = rag.analyze(
            ClaimRAGInput(
                claim_id=claim.claim_id,
                policy_id=claim.policy_number,
                claim_type=claim.claim_type,
                extracted_information=_extraction_information(
                    claim,
                    [evidence for result in results for evidence in result.evidences],
                ),
            )
        )
        results.append(_contract_evidence(rag_result))
    except Exception:  # noqa: BLE001 - retrieval failure becomes review evidence
        logger.exception("RAG analysis failed")
        results.append(
            ExtractionResult(
                issues=[
                    ExtractionIssue(
                        source_ref="policy",
                        code="extraction_failed",
                        message="Policy retrieval could not be completed.",
                    )
                ]
            )
        )

    all_evidences = [evidence for result in results for evidence in result.evidences]
    all_issues = [issue for result in results for issue in result.issues]

    fraud_assessment = assess_fraud(
        all_evidences,
        all_issues,
        policy_details=claim.policy_details,
    )
    evidence_store = build_evidence_store(
        claim.claim_id,
        results,
        fraud=fraud_assessment.fraud,
        consistency=fraud_assessment.consistency,
    )

    clause_ids = [
        str(clause.clause_id)
        for clause in getattr(rag_result, "relevant_clauses", []) or []
        if getattr(clause, "clause_id", None)
    ]
    references = list(getattr(rag_result, "policy_references", []) or [])
    citations = clause_ids or references
    decision = make_decision(
        DecisionInputs(
            claim_type=claim.claim_type,
            description=claim.description,
            coverage_status=getattr(rag_result, "coverage_status", "manual_review"),
            citations=citations,
            clause_ids=clause_ids,
            coverage_explanation=getattr(rag_result, "explanation", ""),
            fraud_score=fraud_assessment.fraud.score,
            risk_level=fraud_assessment.risk_level,
            consistency_status=fraud_assessment.consistency.status,
            consistency_issues=list(fraud_assessment.consistency.issues),
            has_repair_estimate=any(
                evidence.source_type == "pdf" and "amount_eur" in evidence.attributes
                for evidence in all_evidences
            ),
            has_vehicle_image=any(
                evidence.source_type == "image" for evidence in all_evidences
            ),
            has_contract_evidence=any(
                evidence.source_type == "contract" for evidence in all_evidences
            ),
        )
    )

    extracted_data = _build_extracted_data(claim, evidence_store, rag_result, decision)
    return OrchestrationResult(
        evidence_store=evidence_store,
        decision=decision,
        rag_result=rag_result,
        fraud_assessment=fraud_assessment,
        extracted_data=extracted_data,
        risk_indicators=fraud_assessment.risk_indicators,
        evidence_json=evidence_store.model_dump(mode="json"),
    )


def _build_extracted_data(
    claim: ClaimInput,
    evidence_store: Any,
    rag_result: Any,
    decision: AssessmentDecision,
) -> dict[str, Any]:
    evidences = list(evidence_store.evidences)
    events: dict[str, Any] = {}
    ignored_events = {
        "clause_id",
        "section",
        "category",
        "reference",
        "policy_id",
        "source_excerpt",
        "occurrence_refs",
        "prompts",
        "scores",
        "confidence_basis",
        "reported",
    }
    for evidence in evidences:
        for key, value in evidence.attributes.items():
            if key in ignored_events or value is None:
                continue
            if key not in events:
                events[key] = value

    data: dict[str, Any] = {
        "claim_id": claim.claim_id,
        "policy_id": claim.policy_number,
        "claim_type": claim.claim_type,
        "coverage_status": decision.coverage_decision,
        "rag_coverage_status": getattr(rag_result, "coverage_status", "manual_review"),
        "coverage_decision": decision.coverage_decision,
        "policy_references": decision.citations,
        "coverage_explanation": decision.reason,
        "rag_explanation": getattr(rag_result, "explanation", ""),
        "fraud_score": evidence_store.fraud.score,
        "fraud_risk": decision.fraud_risk,
        "consistency_status": evidence_store.consistency.status,
        "evidences": [
            {
                "evidence_id": evidence.evidence_id,
                "source_type": evidence.source_type,
                "source_ref": evidence.source_ref,
                "claim": evidence.claim,
                "confidence": evidence.confidence,
                "attributes": dict(evidence.attributes),
            }
            for evidence in evidences
        ],
        "extraction_issues": [
            issue.model_dump(mode="json")
            for issue in evidence_store.extraction_issues
        ],
    }
    data.update(events)
    return data
