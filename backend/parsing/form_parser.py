"""Extract reported facts, never coverage conclusions, from validated forms."""

from backend.core.evidence_store import make_evidence_id
from backend.core.schemas import Evidence, ExtractionResult
from backend.parsing.validator import validate_form


def parse_form(form_data: dict) -> ExtractionResult:
    validation = validate_form(form_data)
    if validation.claim is None:
        return ExtractionResult(issues=validation.issues)
    claim = validation.claim
    fields = [
        ("incident-date", "incident_date", claim.incident.date, "/incident/date", "Reported incident date"),
        ("incident-description", "description", claim.incident.description, "/incident/description", "Reported incident description"),
        ("incident-type", "incident_type", claim.incident.type, "/incident/type", "Reported incident type"),
        ("incident-location", "location", claim.incident.location, "/incident/location", "Reported incident location"),
        ("policy-id", "policy_id", claim.policy_id, claim.field_sources["policy_id"], "Reported policy ID"),
        ("estimated-amount", "amount_eur", claim.estimated_amount_eur,
         claim.field_sources.get("estimated_amount_eur", "/estimated_amount_eur"), "Claimant's estimated repair amount (EUR)"),
        ("declared-at", "declared_at", claim.declared_at, "/declared_at", "Reported declaration timestamp"),
        ("reported-by", "reported_by", claim.reported_by, "/reported_by", "Reported submitter role"),
    ]
    return ExtractionResult(evidences=[
        Evidence(
            evidence_id=make_evidence_id("form", claim.claim_id + "/form.json", field),
            source_type="form", source_ref=f"form.json#{pointer}",
            claim=f"{label}: {value}", confidence=1.0,
            attributes={attribute: value, "reported": True,
                        "confidence_basis": "direct_structured_field"},
        )
        for field, attribute, value, pointer, label in fields if value is not None
    ])
