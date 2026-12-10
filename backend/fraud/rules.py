"""Explicit, deterministic fraud-indicator rules over extracted Evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Mapping

from backend.core.schemas import Evidence, ExtractionIssue


@dataclass
class RuleSignal:
    """Single explainable rule finding."""

    code: str
    label: str
    severity: str
    weight: float
    detail: str
    evidence_id: str | None = None

    def to_indicator(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "signal": self.code,
            "label": self.label,
            "severity": self.severity,
            "detail": self.detail,
        }
        if self.evidence_id:
            payload["evidence_id"] = self.evidence_id
        return payload


@dataclass
class RuleEvaluation:
    """Aggregated rule-based signals (never a final claim decision)."""

    score: float = 0.0
    signals: list[str] = field(default_factory=list)
    indicators: list[dict[str, Any]] = field(default_factory=list)
    rule_hits: list[RuleSignal] = field(default_factory=list)


def _parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if "T" in text:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _find_attr(
    evidences: list[Evidence],
    attr_key: str,
    *,
    source_type: str | None = None,
) -> tuple[Any, Evidence | None]:
    for ev in evidences:
        if source_type is not None and ev.source_type != source_type:
            continue
        if attr_key in ev.attributes and ev.attributes[attr_key] is not None:
            return ev.attributes[attr_key], ev
    return None, None


def evaluate_fraud_rules(
    evidences: list[Evidence],
    issues: list[ExtractionIssue] | None = None,
    *,
    policy_details: Mapping[str, Any] | None = None,
) -> RuleEvaluation:
    """Evaluate deterministic fraud rules from structured evidences and policy metadata."""
    hits: list[RuleSignal] = []
    policy = dict(policy_details or {})

    incident_raw, incident_ev = _find_attr(evidences, "incident_date", source_type="form")
    incident_dt = _parse_iso_date(incident_raw)

    declared_raw, declared_ev = _find_attr(evidences, "declared_at", source_type="form")
    declared_dt = _parse_iso_date(declared_raw)

    effective_from = _parse_iso_date(policy.get("effective_from"))
    effective_to = _parse_iso_date(policy.get("effective_to"))

    if incident_dt is not None:
        if (effective_from is not None and incident_dt < effective_from) or (
            effective_to is not None and incident_dt > effective_to
        ):
            hits.append(
                RuleSignal(
                    code="incident_outside_policy_period",
                    label="Incident date outside policy effective period",
                    severity="high",
                    weight=0.50,
                    detail=(
                        f"Declared incident date {incident_dt.isoformat()} falls outside "
                        f"policy coverage window ({policy.get('effective_from', '?')} to "
                        f"{policy.get('effective_to', '?')})."
                    ),
                    evidence_id=incident_ev.evidence_id if incident_ev else None,
                )
            )
        elif declared_dt is not None:
            delta_days = (declared_dt - incident_dt).days
            if delta_days < 0:
                hits.append(
                    RuleSignal(
                        code="declaration_before_incident",
                        label="Declaration timestamp precedes incident date",
                        severity="high",
                        weight=0.45,
                        detail=(
                            f"Claim was declared on {declared_dt.isoformat()}, before "
                            f"the reported incident date {incident_dt.isoformat()}."
                        ),
                        evidence_id=declared_ev.evidence_id if declared_ev else None,
                    )
                )
            elif delta_days > 30:
                hits.append(
                    RuleSignal(
                        code="late_declaration",
                        label="Late claim declaration (>30 days)",
                        severity="medium",
                        weight=0.20,
                        detail=f"Claim was declared {delta_days} days after the incident.",
                        evidence_id=declared_ev.evidence_id if declared_ev else None,
                    )
                )

    form_amount, form_amount_ev = _find_attr(evidences, "amount_eur", source_type="form")
    pdf_amount, pdf_amount_ev = _find_attr(evidences, "amount_eur", source_type="pdf")
    amounts = [
        (float(val), ev)
        for val, ev in ((pdf_amount, pdf_amount_ev), (form_amount, form_amount_ev))
        if isinstance(val, (int, float)) and not isinstance(val, bool)
    ]
    if amounts:
        max_amount, max_ev = max(amounts, key=lambda item: item[0])
        limit_val = policy.get("liability_limit") or policy.get("annual_limit")
        if isinstance(limit_val, (int, float)) and max_amount > float(limit_val):
            hits.append(
                RuleSignal(
                    code="amount_exceeds_policy_limit",
                    label="Claim amount exceeds policy limit",
                    severity="high",
                    weight=0.35,
                    detail=f"Claimed amount {max_amount:.2f} EUR exceeds limit {float(limit_val):.2f} EUR.",
                    evidence_id=max_ev.evidence_id if max_ev else None,
                )
            )
        elif max_amount >= 8000:
            hits.append(
                RuleSignal(
                    code="high_claim_amount",
                    label="High-value repair claim requiring verification",
                    severity="medium",
                    weight=0.28,
                    detail=f"Claimed repair amount ({max_amount:.2f} EUR) exceeds standard threshold (8000 EUR).",
                    evidence_id=max_ev.evidence_id if max_ev else None,
                )
            )

    # Low-speed / minor narrative vs very high estimate check.
    desc_raw, desc_ev = _find_attr(evidences, "description", source_type="form")
    if isinstance(desc_raw, str) and amounts:
        max_amount, max_ev = max(amounts, key=lambda item: item[0])
        lowered = desc_raw.lower()
        if any(tok in lowered for tok in ("low speed", "low-speed", "parking", "minor", "stationnement")) and max_amount >= 5000:
            hits.append(
                RuleSignal(
                    code="severity_cost_discrepancy",
                    label="High repair estimate for low-speed/minor narrative",
                    severity="high",
                    weight=0.32,
                    detail=(
                        f"Incident narrative describes low-speed/minor circumstances, "
                        f"but estimated amount is {max_amount:.2f} EUR."
                    ),
                    evidence_id=max_ev.evidence_id if max_ev else (desc_ev.evidence_id if desc_ev else None),
                )
            )

    # Overnight / vague uncorroborated major claim signal.
    if isinstance(desc_raw, str) and amounts:
        max_amount, max_ev = max(amounts, key=lambda item: item[0])
        if "overnight" in desc_raw.lower() and max_amount >= 7500:
            hits.append(
                RuleSignal(
                    code="unwitnessed_high_severity_claim",
                    label="Major damage reported from overnight incident",
                    severity="medium",
                    weight=0.25,
                    detail="High-value damage reported as occurring overnight requires corroboration.",
                    evidence_id=desc_ev.evidence_id if desc_ev else None,
                )
            )

    # Missing/failed extraction is NOT proof of fraud; record low-severity review signal only.
    for iss in issues or []:
        if iss.code in {"low_quality", "extraction_failed"}:
            hits.append(
                RuleSignal(
                    code=f"evidence_{iss.code}",
                    label=f"Evidence issue ({iss.code})",
                    severity="low",
                    weight=0.05,
                    detail=f"{iss.source_ref}: {iss.message}",
                    evidence_id=None,
                )
            )

    raw_score = sum(h.weight for h in hits)
    bounded_score = round(min(1.0, max(0.0, raw_score)), 4)
    return RuleEvaluation(
        score=bounded_score,
        signals=[h.detail for h in hits],
        indicators=[h.to_indicator() for h in hits],
        rule_hits=hits,
    )
