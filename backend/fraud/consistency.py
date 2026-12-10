"""Cross-modal consistency checks across form, document, vision, and contract evidences."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from backend.core.schemas import Consistency, Evidence, ExtractionIssue


@dataclass
class ConsistencyAssessment:
    """Structured consistency evaluation with structured contradiction details."""

    consistency: Consistency
    contradictions: list[dict[str, Any]] = field(default_factory=list)
    missing_modalities: list[str] = field(default_factory=list)


def _find_all(evidences: list[Evidence], attr_key: str, source_type: str | None = None) -> list[Evidence]:
    return [
        ev
        for ev in evidences
        if (source_type is None or ev.source_type == source_type)
        and attr_key in ev.attributes
        and ev.attributes[attr_key] is not None
    ]


def _parse_date(val: Any) -> date | None:
    if not isinstance(val, str) or not val.strip():
        return None
    try:
        return date.fromisoformat(val.strip()[:10])
    except ValueError:
        return None


def _extract_zone_tokens(text: str) -> set[str]:
    lowered = text.lower()
    mapping = {
        "front": ("front", "avant", "bumper", "pare-chocs"),
        "rear": ("rear", "arriere", "arrière", "tail", "trunk"),
        "left": ("left", "gauche", "lateral", "latéral"),
        "right": ("right", "droite", "droit"),
    }
    found: set[str] = set()
    for canonical, keywords in mapping.items():
        if any(k in lowered for k in keywords):
            found.add(canonical)
    return found


def check_consistency(
    evidences: list[Evidence],
    issues: list[ExtractionIssue] | None = None,
) -> ConsistencyAssessment:
    """Compare extracted evidences across modalities for contradictions or gaps."""
    contradictions: list[dict[str, Any]] = []
    issue_messages: list[str] = []
    missing_modalities: list[str] = []

    # 1. Compare form estimated amount vs PDF repair estimate amount.
    form_amounts = _find_all(evidences, "amount_eur", "form")
    pdf_amounts = _find_all(evidences, "amount_eur", "pdf")
    if form_amounts and pdf_amounts:
        f_val = float(form_amounts[0].attributes["amount_eur"])  # type: ignore[arg-type]
        p_val = float(pdf_amounts[0].attributes["amount_eur"])  # type: ignore[arg-type]
        diff = abs(f_val - p_val)
        threshold = max(100.0, 0.15 * max(f_val, p_val, 1.0))
        if diff > threshold:
            msg = (
                f"Declared estimate ({f_val:.2f} EUR) materially contradicts "
                f"repair quote total ({p_val:.2f} EUR)."
            )
            issue_messages.append(msg)
            contradictions.append({
                "signal": "estimate_quote_mismatch",
                "label": "Declared estimate vs repair quote mismatch",
                "severity": "high",
                "detail": msg,
                "evidence_id": pdf_amounts[0].evidence_id,
            })

    # 2. Compare incident date vs repair quote date.
    incident_dates = _find_all(evidences, "incident_date", "form")
    estimate_dates = _find_all(evidences, "estimate_date", "pdf")
    if incident_dates and estimate_dates:
        inc_dt = _parse_date(incident_dates[0].attributes["incident_date"])
        est_dt = _parse_date(estimate_dates[0].attributes["estimate_date"])
        if inc_dt is not None and est_dt is not None and est_dt < inc_dt:
            msg = (
                f"Repair quote date ({est_dt.isoformat()}) is earlier than "
                f"declared incident date ({inc_dt.isoformat()})."
            )
            issue_messages.append(msg)
            contradictions.append({
                "signal": "quote_predates_incident",
                "label": "Repair quote predates incident",
                "severity": "high",
                "detail": msg,
                "evidence_id": estimate_dates[0].evidence_id,
            })

    # 3. Compare declared incident description/zone vs PDF damage zone & vision findings.
    desc_evs = _find_all(evidences, "description", "form")
    zone_evs = _find_all(evidences, "damage_zone", "pdf")
    if desc_evs and zone_evs:
        desc_zones = _extract_zone_tokens(str(desc_evs[0].attributes["description"]))
        pdf_zones = _extract_zone_tokens(str(zone_evs[0].attributes["damage_zone"]))
        if desc_zones and pdf_zones:
            # Explicit opposite-side contradiction (left vs right, or front vs rear without overlap)
            if ({"left", "right"} <= (desc_zones | pdf_zones) and not (desc_zones & pdf_zones)) or (
                {"front", "rear"} <= (desc_zones | pdf_zones) and not (desc_zones & pdf_zones)
            ):
                msg = (
                    f"Declared incident zone ({sorted(desc_zones)}) conflicts with "
                    f"repair quote zone ({sorted(pdf_zones)})."
                )
                issue_messages.append(msg)
                contradictions.append({
                    "signal": "damage_zone_contradiction",
                    "label": "Declared vs repair quote damage zone conflict",
                    "severity": "high",
                    "detail": msg,
                    "evidence_id": zone_evs[0].evidence_id,
                })

    # 4. Vision damage hypothesis vs high repair estimate.
    vision_hyps = _find_all(evidences, "damage_hypothesis", "image")
    if vision_hyps:
        for v_ev in vision_hyps:
            hyp = v_ev.attributes.get("damage_hypothesis")
            if hyp == "no_clear_damage" and (pdf_amounts or form_amounts):
                amt_ev = (pdf_amounts or form_amounts)[0]
                amt = float(amt_ev.attributes["amount_eur"])  # type: ignore[arg-type]
                if amt >= 2000:
                    msg = (
                        f"Vision model found no clear exterior damage on {v_ev.source_ref}, "
                        f"while claimed amount is {amt:.2f} EUR."
                    )
                    issue_messages.append(msg)
                    contradictions.append({
                        "signal": "vision_no_damage_vs_high_amount",
                        "label": "Visual evidence does not corroborate claimed damage cost",
                        "severity": "medium",
                        "detail": msg,
                        "evidence_id": v_ev.evidence_id,
                    })

    # 5. Check completeness / extraction issues (ambiguity, not fraud guilt).
    has_pdf_estimate = bool(pdf_amounts)
    has_image = any(ev.source_type == "image" for ev in evidences)
    if not has_pdf_estimate:
        missing_modalities.append("repair_estimate_document")
    if not has_image:
        missing_modalities.append("vehicle_damage_image")

    for iss in issues or []:
        if iss.code in {"invalid_input", "low_quality", "extraction_failed"}:
            issue_messages.append(f"[{iss.code}] {iss.source_ref}: {iss.message}")

    if contradictions:
        status = "inconsistent"
    elif missing_modalities or issue_messages:
        status = "ambiguous"
        if missing_modalities:
            issue_messages.append(
                f"Missing or incomplete supporting evidence: {', '.join(missing_modalities)}."
            )
    else:
        status = "consistent"

    return ConsistencyAssessment(
        consistency=Consistency(status=status, issues=issue_messages),
        contradictions=contradictions,
        missing_modalities=missing_modalities,
    )
