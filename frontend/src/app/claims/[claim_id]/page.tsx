"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FilePlus2,
  Loader2,
  Printer,
} from "lucide-react";
import { AssessmentView } from "@/components/AssessmentView";
import { ClaimPipelineTracker } from "@/components/ClaimPipelineTracker";
import { ApiError, getClaimAssessment, getClaimStatus } from "@/lib/api";
import { POLL_INTERVAL_MS } from "@/lib/constants";
import type {
  ClaimAssessmentResponse,
  ClaimStatusResponse,
} from "@/types/claim";

export default function ClaimDetailPage() {
  const params = useParams<{ claim_id: string }>();
  const searchParams = useSearchParams();
  const claimId = decodeURIComponent(params.claim_id || "");
  const justSubmitted = searchParams.get("submitted") === "1";

  const [statusData, setStatusData] = useState<ClaimStatusResponse | null>(null);
  const [assessmentData, setAssessmentData] =
    useState<ClaimAssessmentResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pollingEnabled, setPollingEnabled] = useState(true);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  const loadClaimData = useCallback(
    async (isBackgroundRefresh = false) => {
      if (!claimId) return;
      if (isBackgroundRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError(null);

      try {
        const [st, assess] = await Promise.all([
          getClaimStatus(claimId),
          getClaimAssessment(claimId),
        ]);
        setStatusData(st);
        setAssessmentData(assess);
        setLastUpdated(new Date());

        const terminal =
          st.status.toLowerCase() === "completed" ||
          st.status.toLowerCase() === "failed";
        if (terminal) {
          setPollingEnabled(false);
        }
      } catch (err) {
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError("Failed to fetch claim details from the backend.");
        }
        setPollingEnabled(false);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [claimId]
  );

  useEffect(() => {
    loadClaimData(false);
  }, [loadClaimData]);

  useEffect(() => {
    if (!pollingEnabled || !statusData) return;
    const st = statusData.status.toLowerCase();
    if (st === "completed" || st === "failed") return;

    const timer = setInterval(() => {
      loadClaimData(true);
    }, POLL_INTERVAL_MS);

    return () => clearInterval(timer);
  }, [pollingEnabled, statusData, loadClaimData]);

  return (
    <div className="space-y-6">
      {/* Breadcrumb & Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <Link
            href="/"
            className="no-print inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 transition hover:text-[#00008F] dark:text-slate-400 dark:hover:text-blue-400"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Claims Portal
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <h1 className="font-mono text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
              {claimId}
            </h1>
            <span className="rounded-md bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-[#00008F] dark:bg-blue-950/60 dark:text-blue-300">
              VeriClaim Assessment Dossier
            </span>
          </div>
        </div>

        <div className="no-print flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Printer className="h-3.5 w-3.5" />
            Print Report
          </button>
          <Link
            href="/claims/new"
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#00008F] px-4 py-2 text-xs font-semibold text-white hover:bg-[#00006b] dark:bg-blue-600 dark:hover:bg-blue-500"
          >
            <FilePlus2 className="h-3.5 w-3.5" />
            New Claim
          </Link>
        </div>
      </div>

      {/* Newly submitted confirmation */}
      {justSubmitted && (
        <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-200">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <div>
            <p className="font-bold">Claim submitted successfully</p>
            <p className="mt-0.5 text-xs opacity-90">
              Your claim has been accepted by the FastAPI backend (HTTP 202) and
              assigned identifier <strong className="font-mono">{claimId}</strong>.
              This page will automatically poll for status and assessment updates.
            </p>
          </div>
        </div>
      )}

      {/* Initial Loading */}
      {loading && (
        <div className="axa-card flex flex-col items-center justify-center gap-3 py-20 text-slate-500 dark:text-slate-400">
          <Loader2 className="h-8 w-8 animate-spin text-[#00008F] dark:text-blue-400" />
          <p className="text-sm font-medium">
            Loading claim status and assessment for{" "}
            <span className="font-mono font-bold">{claimId}</span>...
          </p>
        </div>
      )}

      {/* Error State */}
      {!loading && error && (
        <div className="axa-card border-red-200 p-6 dark:border-red-900/60">
          <div className="flex items-start gap-3 text-[#D92027] dark:text-red-400">
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />
            <div>
              <h2 className="text-base font-bold">Claim could not be loaded</h2>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                {error}
              </p>
              <div className="mt-4 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => loadClaimData(false)}
                  className="rounded-lg bg-[#00008F] px-4 py-2 text-xs font-semibold text-white hover:bg-[#00006b] dark:bg-blue-600 dark:hover:bg-blue-500"
                >
                  Try Again
                </button>
                <Link
                  href="/"
                  className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  Return to Dashboard
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Loaded Content */}
      {!loading && !error && statusData && assessmentData && (
        <>
          <ClaimPipelineTracker
            statusData={statusData}
            isPolling={pollingEnabled}
            onTogglePolling={() => setPollingEnabled((v) => !v)}
            onRefresh={() => loadClaimData(true)}
            refreshing={refreshing}
            lastUpdated={lastUpdated}
          />
          <AssessmentView assessmentData={assessmentData} />
        </>
      )}
    </div>
  );
}
