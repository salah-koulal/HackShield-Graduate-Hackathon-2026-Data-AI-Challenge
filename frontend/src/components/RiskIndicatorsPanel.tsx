"use client";

import { AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";

interface RiskIndicatorsPanelProps {
  indicators: unknown[];
  isPendingAssessment: boolean;
}

interface ParsedIndicator {
  title: string;
  detail?: string;
  severity?: string;
  evidenceRef?: string;
}

function parseIndicator(item: unknown, index: number): ParsedIndicator {
  if (typeof item === "string") {
    return { title: item };
  }
  if (item && typeof item === "object") {
    const obj = item as Record<string, unknown>;
    const title =
      (typeof obj.label === "string" && obj.label) ||
      (typeof obj.title === "string" && obj.title) ||
      (typeof obj.signal === "string" && obj.signal) ||
      (typeof obj.name === "string" && obj.name) ||
      (typeof obj.type === "string" && obj.type) ||
      (typeof obj.message === "string" && obj.message) ||
      `Risk Signal #${index + 1}`;
    const detail =
      (typeof obj.description === "string" && obj.description) ||
      (typeof obj.reason === "string" && obj.reason) ||
      (typeof obj.detail === "string" && obj.detail) ||
      undefined;
    const severity =
      (typeof obj.severity === "string" && obj.severity) ||
      (typeof obj.level === "string" && obj.level) ||
      (typeof obj.risk === "string" && obj.risk) ||
      undefined;
    const evidenceRef =
      (typeof obj.evidence_id === "string" && obj.evidence_id) ||
      (typeof obj.source === "string" && obj.source) ||
      undefined;
    return { title, detail, severity, evidenceRef };
  }
  return { title: String(item) };
}

function severityBadgeClass(severity?: string): string {
  const s = (severity || "").toLowerCase();
  if (s === "high" || s === "critical") {
    return "bg-red-100 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800";
  }
  if (s === "medium" || s === "moderate") {
    return "bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800";
  }
  return "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700";
}

export function RiskIndicatorsPanel({
  indicators,
  isPendingAssessment,
}: RiskIndicatorsPanelProps) {
  return (
    <section className="axa-card p-6">
      <div className="flex items-center justify-between gap-3 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div
            className={`flex h-8 w-8 items-center justify-center rounded-lg ${
              indicators.length > 0
                ? "bg-red-50 text-[#D92027] dark:bg-red-950/60 dark:text-red-400"
                : "bg-emerald-50 text-emerald-600 dark:bg-emerald-950/60 dark:text-emerald-400"
            }`}
          >
            {indicators.length > 0 ? (
              <ShieldAlert className="h-4 w-4" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
          </div>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Risk &amp; Fraud Signals
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Explainable flags returned by backend risk &amp; consistency
              modules
            </p>
          </div>
        </div>

        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
            indicators.length > 0
              ? "bg-red-50 text-[#D92027] dark:bg-red-950/60 dark:text-red-300"
              : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
          }`}
        >
          {indicators.length} indicator{indicators.length === 1 ? "" : "s"}
        </span>
      </div>

      {indicators.length === 0 ? (
        <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-4 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/40 dark:text-slate-300">
          {isPendingAssessment
            ? "No risk indicators have been published yet while claim analysis is in progress."
            : "No risk or fraud anomalies were flagged in this assessment."}
        </div>
      ) : (
        <ul className="mt-4 space-y-2.5">
          {indicators.map((item, idx) => {
            const parsed = parseIndicator(item, idx);
            return (
              <li
                key={idx}
                className="flex items-start justify-between gap-3 rounded-xl border border-red-200/80 bg-red-50/40 p-3.5 dark:border-red-900/50 dark:bg-red-950/20"
              >
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D92027] dark:text-red-400" />
                  <div>
                    <p className="text-xs font-bold text-slate-900 dark:text-white">
                      {parsed.title}
                    </p>
                    {parsed.detail && (
                      <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                        {parsed.detail}
                      </p>
                    )}
                    {parsed.evidenceRef && (
                      <p className="mt-1 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                        Evidence: {parsed.evidenceRef}
                      </p>
                    )}
                  </div>
                </div>
                {parsed.severity && (
                  <span
                    className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${severityBadgeClass(
                      parsed.severity
                    )}`}
                  >
                    {parsed.severity}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
