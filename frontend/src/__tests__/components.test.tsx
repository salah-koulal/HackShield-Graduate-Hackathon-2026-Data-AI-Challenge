import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AssessmentView } from "@/components/AssessmentView";
import { ClaimStatusBadge, DecisionBadge } from "@/components/StatusBadge";

describe("StatusBadge & DecisionBadge", () => {
  it("renders status and decision labels cleanly", () => {
    render(
      <div>
        <ClaimStatusBadge status="processing" />
        <DecisionBadge decision="approve" />
        <DecisionBadge decision={null} />
      </div>
    );

    expect(screen.getByText("Processing")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
    expect(screen.getByText("Awaiting Decision")).toBeInTheDocument();
  });
});

describe("AssessmentView", () => {
  it("renders fallback state when assessment is not yet available", () => {
    render(
      <AssessmentView
        assessmentData={{
          claim_id: "CLM-001",
          status: "processing",
          extracted_data: {},
          risk_indicators: [],
          assessment: {
            decision: "manual_review",
            confidence: null,
            reason: "Assessment is not yet available",
          },
        }}
      />
    );

    expect(screen.getByText("AI Assessment Pending")).toBeInTheDocument();
    expect(screen.getByText("Not computed yet")).toBeInTheDocument();
    expect(
      screen.getByText("Assessment is not yet available")
    ).toBeInTheDocument();
  });

  it("renders populated extracted data, risk indicators, and decision", () => {
    render(
      <AssessmentView
        assessmentData={{
          claim_id: "CLM-002",
          status: "completed",
          extracted_data: {
            coverage_status: "covered",
            amount_eur: 1850,
            policy_references: ["C-01", "C-05"],
          },
          risk_indicators: [
            {
              label: "Minor invoice discrepancy",
              severity: "medium",
              evidence_id: "ev-pdf-estimate-amount",
            },
          ],
          assessment: {
            decision: "approve",
            confidence: 0.92,
            reason: "Collision damage is covered by C-01 subject to deductible C-05.",
          },
        }}
      />
    );

    expect(screen.getByText("Claim Approved / Covered")).toBeInTheDocument();
    expect(screen.getByText("92%")).toBeInTheDocument();
    expect(screen.getByText("1850")).toBeInTheDocument();
    expect(screen.getByText("C-01")).toBeInTheDocument();
    expect(screen.getByText("Minor invoice discrepancy")).toBeInTheDocument();
    expect(screen.getByText("medium")).toBeInTheDocument();
  });
});
