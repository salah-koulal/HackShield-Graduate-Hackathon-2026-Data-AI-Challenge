"use client";

import {
  CheckCircle2,
  Clock,
  FileSearch,
  Pause,
  Play,
  RefreshCw,
  Scale,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import type { ClaimStatusResponse } from "@/types/claim";
import { ClaimStatusBadge } from "./StatusBadge";

interface ClaimPipelineTrackerProps {
  statusData: ClaimStatusResponse;
  isPolling: boolean;
  onTogglePolling: () => void;
  onRefresh: () => void;
  refreshing: boolean;
  lastUpdated: Date | null;
}

const PIPELINE_STAGES = [
  {
    id: "intake",
    label: "Claim Intake",
    description: "Validation & document storage",
    threshold: 10,
    icon: Clock,
  },
  {
    id: "extraction",
    label: "Document & Vision",
    description: "OCR, form & image extraction",
    threshold: 35,
    icon: FileSearch,
  },
  {
    id: "rag",
    label: "Policy RAG & Fraud",
    description: "Clause retrieval & risk signals",
    threshold: 65,
    icon: ShieldCheck,
  },
  {
    id: "decision",
    label: "Final Assessment",
    description: "Explainable decision output",
    threshold: 100,
    icon: Scale,
  },
];

export function ClaimPipelineTracker({
  statusData,
  isPolling,
  onTogglePolling,
  onRefresh,
  refreshing,
  lastUpdated,
}: ClaimPipelineTrackerProps) {
  const progress = Math.max(0, Math.min(100, statusData.progress ?? 0));
  const normalizedStatus = statusData.status.toLowerCase();
  const isTerminal =
    normalizedStatus === "completed" || normalizedStatus === "failed";

  return (
    <section className="axa-card p-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-center dark:border-slate-800">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Claim Processing Journey
            </h2>
            <ClaimStatusBadge status={statusData.status} />
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Current Step:{" "}
            <span className="font-semibold text-slate-800 dark:text-slate-200">
              {statusData.current_step || "Waiting for pipeline update"}
            </span>
            {lastUpdated ? (
              <span className="ml-2 opacity-80">
                · Last checked {lastUpdated.toLocaleTimeString()}
              </span>
            ) : null}
          </p>
        </div>

        <div className="no-print flex items-center gap-2">
          {!isTerminal && (
            <button
              type="button"
              onClick={onTogglePolling}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              {isPolling ? (
                <>
                  <Pause className="h-3.5 w-3.5 text-[#00008F] dark:text-blue-400" />
                  Live Polling On
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  Resume Polling
                </>
              )}
            </button>
          )}
          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
            />
            Refresh
          </button>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="mt-5">
        <div className="flex items-center justify-between text-xs font-semibold">
          <span className="text-slate-600 dark:text-slate-300">
            Overall Progress
          </span>
          <span className="font-mono text-[#00008F] dark:text-blue-400">
            {progress}%
          </span>
        </div>
        <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              normalizedStatus === "failed"
                ? "bg-[#FF1721]"
                : normalizedStatus === "completed"
                  ? "bg-emerald-500"
                  : "bg-[#00008F] dark:bg-blue-500"
            }`}
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      {/* 4-Stage Visual Stepper */}
      <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {PIPELINE_STAGES.map((stage, idx) => {
          const prevThreshold = idx === 0 ? 0 : PIPELINE_STAGES[idx - 1].threshold;
          const isCompleted =
            normalizedStatus === "completed" || progress >= stage.threshold;
          const isActive =
            normalizedStatus !== "completed" &&
            normalizedStatus !== "failed" &&
            progress >= prevThreshold &&
            progress < stage.threshold;
          const isFailedHere =
            normalizedStatus === "failed" &&
            progress >= prevThreshold &&
            progress <= stage.threshold;

          const Icon = isFailedHere
            ? XCircle
            : isCompleted
              ? CheckCircle2
              : stage.icon;

          return (
            <div
              key={stage.id}
              className={`rounded-xl border p-3.5 transition ${
                isFailedHere
                  ? "border-red-200 bg-red-50/70 dark:border-red-900/60 dark:bg-red-950/30"
                  : isCompleted
                    ? "border-emerald-200 bg-emerald-50/50 dark:border-emerald-900/50 dark:bg-emerald-950/20"
                    : isActive
                      ? "border-[#00008F]/40 bg-blue-50/60 dark:border-blue-500/50 dark:bg-blue-950/30"
                      : "border-slate-200 bg-slate-50/50 opacity-75 dark:border-slate-800 dark:bg-slate-900/40"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Step {idx + 1}
                </span>
                <Icon
                  className={`h-4 w-4 ${
                    isFailedHere
                      ? "text-[#D92027] dark:text-red-400"
                      : isCompleted
                        ? "text-emerald-600 dark:text-emerald-400"
                        : isActive
                          ? "text-[#00008F] dark:text-blue-400"
                          : "text-slate-400"
                  }`}
                />
              </div>
              <p className="mt-1.5 text-xs font-bold text-slate-900 dark:text-white">
                {stage.label}
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                {stage.description}
              </p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
