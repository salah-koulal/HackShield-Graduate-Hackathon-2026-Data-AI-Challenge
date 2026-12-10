"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { formatConfidence } from "@/lib/validation";
import type { ClaimAssessmentResponse } from "@/types/claim";
import { ExtractedDataViewer } from "./ExtractedDataViewer";
import { RiskIndicatorsPanel } from "./RiskIndicatorsPanel";
import { DecisionBadge } from "./StatusBadge";

interface AssessmentViewProps {
  assessmentData: ClaimAssessmentResponse;
}

function getDecisionBannerTheme(decision: string, isPending: boolean) {
  if (isPending) {
    return {
      border:
        "border-blue-200 bg-blue-50/70 dark:border-blue-900/60 dark:bg-blue-950/30",
      iconBg:
        "bg-blue-100 text-[#00008F] dark:bg-blue-900/70 dark:text-blue-300",
      Icon: Clock,
      headline: "AI Assessment Pending",
    };
  }

  const key = decision.toLowerCase().trim();
  if (key === "approve" || key === "approved" || key === "covered") {
    return {
      border:
        "border-emerald-200 bg-emerald-50/70 dark:border-emerald-900/60 dark:bg-emerald-950/30",
      iconBg:
        "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/70 dark:text-emerald-300",
      Icon: CheckCircle2,
      headline: "Claim Approved / Covered",
    };
  }
  if (
    key === "reject" ||
    key === "rejected" ||
    key === "excluded" ||
    key === "not_covered"
  ) {
    return {
      border:
        "border-red-200 bg-red-50/70 dark:border-red-900/60 dark:bg-red-950/30",
      iconBg:
        "bg-red-100 text-[#D92027] dark:bg-red-900/70 dark:text-red-300",
      Icon: XCircle,
      headline: "Claim Not Covered / Rejected",
    };
  }
  if (key === "fraud_review") {
    return {
      border:
        "border-red-200 bg-red-50/70 dark:border-red-900/60 dark:bg-red-950/30",
      iconBg:
        "bg-red-100 text-[#D92027] dark:bg-red-900/70 dark:text-red-300",
      Icon: ShieldAlert,
      headline: "Escalated to Fraud Investigation",
    };
  }
  return {
    border:
      "border-amber-200 bg-amber-50/70 dark:border-amber-900/60 dark:bg-amber-950/30",
    iconBg:
      "bg-amber-100 text-amber-800 dark:bg-amber-900/70 dark:text-amber-300",
    Icon: AlertTriangle,
    headline: "Routed for Human Specialist Review",
  };
}

export function AssessmentView({ assessmentData }: AssessmentViewProps) {
  const { assessment, extracted_data, risk_indicators, status } = assessmentData;
  const confidenceInfo = formatConfidence(assessment.confidence);

  const isPendingAssessment =
    status.toLowerCase() !== "completed" &&
    assessment.confidence === null &&
    Object.keys(extracted_data || {}).length === 0 &&
    (assessment.reason === "Assessment is not yet available" || !assessment.reason);

  const banner = getDecisionBannerTheme(
    assessment.decision,
    isPendingAssessment
  );
  const BannerIcon = banner.Icon;

  return (
    <div className="space-y-6">
      {/* Executive Decision Card */}
      <section className={`rounded-2xl border p-6 shadow-xs ${banner.border}`}>
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="flex items-start gap-4">
            <div
              className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${banner.iconBg}`}
            >
              <BannerIcon className="h-6 w-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <Sparkles className="h-3 w-3 text-[#FF1721]" />
                  AI Assessment Decision
                </span>
                <DecisionBadge decision={assessment.decision} />
              </div>
              <h2 className="mt-1 text-xl font-bold text-slate-900 dark:text-white">
                {banner.headline}
              </h2>
              <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-700 dark:text-slate-200">
                {assessment.reason ||
                  "No explanation message was provided by the assessment engine."}
              </p>
            </div>
          </div>

          {/* Confidence Gauge */}
          <div className="min-w-[200px] rounded-xl border border-slate-200/80 bg-white/85 p-4 dark:border-slate-700/80 dark:bg-slate-900/80">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              Decision Confidence
            </p>
            <div className="mt-1.5 flex items-baseline justify-between">
              <span className="font-mono text-2xl font-bold text-slate-900 dark:text-white">
                {confidenceInfo.label}
              </span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-[#00008F] transition-all duration-500 dark:bg-blue-500"
                style={{ width: `${confidenceInfo.percent ?? 0}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* Risk Indicators & Extracted Evidence */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <RiskIndicatorsPanel
            indicators={risk_indicators || []}
            isPendingAssessment={isPendingAssessment}
          />
        </div>
        <div className="lg:col-span-7">
          <ExtractedDataViewer
            data={extracted_data || {}}
            fullPayload={assessmentData}
            isPendingAssessment={isPendingAssessment}
          />
        </div>
      </div>
    </div>
  );
}
