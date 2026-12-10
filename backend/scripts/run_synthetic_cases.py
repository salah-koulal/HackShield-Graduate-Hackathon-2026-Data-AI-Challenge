"""Run the four supplied synthetic claim cases end-to-end against a running API.

Usage:
    make backend          # in another terminal
    backend/.venv/bin/python backend/scripts/run_synthetic_cases.py

The script converts the supplied SVG/TXT attachments into API-compatible PNG/PDF
files in a temporary directory, submits each case, polls until completion, and
writes results/synthetic-test-results.json. It exits with status 1 if any
expected outcome does not match.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "synthetic-dataset"
SAMPLE = ROOT / "data" / "sample-claim"
DEMO_USER_ID = "97cc5e23-e576-4ce0-8fa0-89d51f4399c9"

FILE_MAP = {
    "CLM-SYN-001": [("damage-left-side.png", "image/png"), ("repair-estimate.pdf", "application/pdf")],
    "CLM-SYN-002": [("damage-front-bumper.png", "image/png")],
    "CLM-SYN-003": [("damage-left-side.png", "image/png"), ("repair-estimate.pdf", "application/pdf")],
    "CLM-SYN-004": [("repair-estimate.pdf", "application/pdf")],
}


def policy_uuid(policy_number: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"vericlaim:{policy_number}"))


def prepare_assets(target: Path) -> None:
    for name in ("damage-left-side", "damage-front-bumper"):
        document = pymupdf.open(str(SAMPLE / f"{name}.svg"))
        pixmap = document[0].get_pixmap(matrix=pymupdf.Matrix(1, 1))
        pixmap.save(str(target / f"{name}.png"))
        document.close()

    text = (SAMPLE / "repair-estimate.txt").read_text(encoding="utf-8")
    document = pymupdf.open()
    page = document.new_page(width=595, height=842)
    page.insert_textbox(
        pymupdf.Rect(50, 50, 545, 792), text, fontsize=12, fontname="helv"
    )
    document.save(str(target / "repair-estimate.pdf"))
    document.close()


def expected_decision(coverage_decision: str, route: str) -> str:
    if coverage_decision == "covered":
        return "covered"
    if coverage_decision == "not_covered":
        return "not_covered"
    if route == "fraud_review":
        return "fraud_review"
    return "manual_review"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--output",
        default=str(ROOT / "results" / "synthetic-test-results.json"),
    )
    args = parser.parse_args()

    claims = json.loads((DATASET / "claims.json").read_text(encoding="utf-8"))
    expected = {
        item["claim_id"]: item
        for item in json.loads(
            (DATASET / "expected-results.json").read_text(encoding="utf-8")
        )
    }

    results: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="vericlaim-synth-") as temp:
        assets = Path(temp)
        prepare_assets(assets)

        with httpx.Client(timeout=120) as client:
            health = client.get(f"{args.base_url}/health")
            health.raise_for_status()

            for claim in claims:
                incident = claim["incident"]
                description = (
                    f"{incident['description']}\n\n"
                    f"Incident Date: {incident['date']} | Location: Synthetic test | "
                    f"Estimated Amount: {claim['estimated_amount_eur']} EUR | "
                    f"Incident Type: {incident['type']}"
                )
                handles = []
                files = []
                for name, mime in FILE_MAP[claim["claim_id"]]:
                    handle = open(assets / name, "rb")
                    handles.append(handle)
                    files.append(("files", (name, handle, mime)))
                started = time.perf_counter()
                try:
                    response = client.post(
                        f"{args.base_url}/api/claims",
                        data={
                            "user_id": DEMO_USER_ID,
                            "policy_id": policy_uuid(claim["policy_id"]),
                            "claim_type": "auto",
                            "description": description,
                        },
                        files=files,
                    )
                finally:
                    for handle in handles:
                        handle.close()
                response.raise_for_status()
                submitted_id = response.json()["claim_id"]

                status: dict = {}
                for _ in range(240):
                    status = client.get(
                        f"{args.base_url}/api/claims/{submitted_id}/status"
                    ).json()
                    if status.get("status") in {"completed", "failed"}:
                        break
                    time.sleep(0.25)
                elapsed = round(time.perf_counter() - started, 3)

                assessment = client.get(
                    f"{args.base_url}/api/claims/{submitted_id}/assessment"
                ).json()
                extracted = assessment.get("extracted_data", {})
                decision = assessment.get("assessment", {})
                evidence_types: dict[str, int] = {}
                for evidence in extracted.get("evidences", []):
                    key = evidence.get("source_type", "unknown")
                    evidence_types[key] = evidence_types.get(key, 0) + 1

                want = expected[claim["claim_id"]]
                citations = extracted.get("policy_references", [])
                actual = {
                    "case": claim["claim_id"],
                    "submitted_claim_id": submitted_id,
                    "status": status.get("status"),
                    "elapsed_seconds": elapsed,
                    "decision": decision.get("decision"),
                    "route": decision.get("route"),
                    "coverage_decision": extracted.get("coverage_decision"),
                    "fraud_risk": extracted.get("fraud_risk"),
                    "fraud_score": extracted.get("fraud_score"),
                    "confidence": decision.get("confidence"),
                    "citations": citations,
                    "consistency": extracted.get("consistency_status"),
                    "evidence_count": len(extracted.get("evidences", [])),
                    "evidence_types": evidence_types,
                    "risk_indicator_count": len(assessment.get("risk_indicators", [])),
                    "extraction_issues": extracted.get("extraction_issues", []),
                }
                checks = {
                    "completed": actual["status"] == "completed",
                    "decision": actual["decision"]
                    == expected_decision(want["coverage_decision"], want["route"]),
                    "route": actual["route"] == want["route"],
                    "coverage_decision": actual["coverage_decision"]
                    == want["coverage_decision"],
                    "fraud_risk": actual["fraud_risk"] == want["fraud_risk"],
                    "required_citations": all(
                        citation in citations for citation in want["required_citations"]
                    ),
                }
                actual["expected"] = want
                actual["checks"] = checks
                actual["passed"] = all(checks.values())
                results.append(actual)
                print(
                    f"{actual['case']}: {actual['decision']} / {actual['route']} / "
                    f"risk={actual['fraud_risk']} / {elapsed:.2f}s / "
                    f"{'PASS' if actual['passed'] else 'FAIL'}"
                )

    total = len(results)
    passed = sum(1 for item in results if item["passed"])
    human_routes = {"human_review", "fraud_review"}
    human_reviewed = sum(1 for item in results if item["route"] in human_routes)
    fraud_cases = [item for item in results if item["expected"]["route"] == "fraud_review"]
    fraud_hits = sum(1 for item in fraud_cases if item["route"] == "fraud_review")
    elapsed_values = [item["elapsed_seconds"] for item in results]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": args.base_url,
        "dataset": str(DATASET.relative_to(ROOT)),
        "summary": {
            "total_cases": total,
            "passed_cases": passed,
            "decision_accuracy": round(passed / total, 4) if total else 0.0,
            "human_review_rate": round(human_reviewed / total, 4) if total else 0.0,
            "fraud_recall": round(fraud_hits / len(fraud_cases), 4)
            if fraud_cases
            else None,
            "mean_elapsed_seconds": round(sum(elapsed_values) / total, 3)
            if total
            else None,
            "max_elapsed_seconds": max(elapsed_values) if elapsed_values else None,
        },
        "cases": results,
    }

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(json.dumps(payload["summary"], indent=2))
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
