"""Small validation boundary; no extraction, routing or decision policy."""

import hashlib
import re
from collections.abc import Iterable

from backend.core.schemas import Consistency, EvidenceStore, ExtractionResult, Fraud


def make_evidence_id(source_type: str, source_key: str, field: str) -> str:
    """Use a claim-relative attachment key, not just a basename or absolute path."""
    if source_type not in {"form", "image", "pdf", "audio", "contract"}:
        raise ValueError("Unsupported source_type")
    if not source_key or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", field):
        raise ValueError("Provide a source key and a lowercase hyphenated field")
    digest = hashlib.sha256(source_key.encode("utf-8")).hexdigest()[:16]
    return f"ev-{source_type}-{digest}-{field}"


def validate_evidence_store(payload: dict) -> EvidenceStore:
    """Reject invalid data; callers must record validation failures in run logs."""
    return EvidenceStore.model_validate(payload)


def build_evidence_store(
    claim_id: str,
    results: Iterable[ExtractionResult],
    *,
    fraud: Fraud,
    consistency: Consistency,
) -> EvidenceStore:
    """Combine findings without inventing a fraud score or consistency outcome."""
    results = list(results)
    # Revalidate a plain payload, including any models modified by callers.
    return validate_evidence_store({
        "claim_id": claim_id,
        "domain": "auto",
        "evidences": [e.model_dump() for r in results for e in r.evidences],
        "extraction_issues": [i.model_dump() for r in results for i in r.issues],
        "fraud": fraud.model_dump(),
        "consistency": consistency.model_dump(),
    })


class InvalidCitationError(ValueError):
    code = "citation_invalid"


def validate_citations(citations: list[str], store: EvidenceStore) -> None:
    """Check one assertion's nonempty evidence references, not semantic support."""
    validated = validate_evidence_store(store.model_dump())
    known = {e.evidence_id for e in validated.evidences}
    if not citations or any(not isinstance(c, str) or c not in known for c in citations):
        raise InvalidCitationError("Each assertion must cite existing evidence IDs")
