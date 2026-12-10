"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  FileCheck2,
  FilePlus2,
  Filter,
  Loader2,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { usePolicyContext } from "@/components/PolicyContextProvider";
import { ClaimStatusBadge, DecisionBadge } from "@/components/StatusBadge";
import { ApiError, listClaims } from "@/lib/api";
import { CLAIM_STATUS_OPTIONS } from "@/lib/constants";
import type { ClaimListItem } from "@/types/claim";

const PAGE_SIZE = 20;

export default function DashboardPage() {
  const router = useRouter();
  const { userId, holderName } = usePolicyContext();

  const [claims, setClaims] = useState<ClaimListItem[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [skip, setSkip] = useState<number>(0);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [onlyMyUser, setOnlyMyUser] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [quickTrackId, setQuickTrackId] = useState<string>("");

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchClaims = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listClaims({
        user_id: onlyMyUser && userId ? userId : undefined,
        status: statusFilter !== "all" ? statusFilter : undefined,
        skip,
        limit: PAGE_SIZE,
      });
      setClaims(data.claims);
      setTotal(data.total);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Failed to load claims from the backend.");
      }
      setClaims([]);
    } finally {
      setLoading(false);
    }
  }, [onlyMyUser, userId, statusFilter, skip]);

  useEffect(() => {
    fetchClaims();
  }, [fetchClaims]);

  const filteredClaims = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return claims;
    return claims.filter(
      (item) =>
        item.claim_id.toLowerCase().includes(q) ||
        item.claim_type.toLowerCase().includes(q) ||
        (item.decision ?? "").toLowerCase().includes(q)
    );
  }, [claims, searchQuery]);

  const stats = useMemo(() => {
    let processingCount = 0;
    let completedCount = 0;
    let decidedCount = 0;
    for (const c of claims) {
      const st = c.status.toLowerCase();
      if (st === "processing" || st === "pending") processingCount += 1;
      if (st === "completed") completedCount += 1;
      if (c.decision) decidedCount += 1;
    }
    return { processingCount, completedCount, decidedCount };
  }, [claims]);

  const handleQuickTrack = (e: React.FormEvent) => {
    e.preventDefault();
    const id = quickTrackId.trim();
    if (!id) return;
    router.push(`/claims/${encodeURIComponent(id)}`);
  };

  const currentPage = Math.floor(skip / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-8">
      {/* AXA Hero Banner */}
      <section className="axa-hero-gradient relative overflow-hidden rounded-2xl p-6 text-white shadow-lg sm:p-8">
        <div className="relative z-10 flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="max-w-2xl space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold tracking-wide text-blue-100 backdrop-blur-xs">
              <Sparkles className="h-3.5 w-3.5 text-[#FF3B45]" />
              AI-Powered Claim Assessment &amp; Triage
            </div>
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Clear, Trustworthy Insurance Claim Decisions
            </h1>
            <p className="text-sm leading-relaxed text-blue-100/90 sm:text-base">
              Submit your claim and supporting documents in minutes. VeriClaim
              coordinates document extraction, policy RAG verification, image
              inspection, and fraud checks—then explains every outcome clearly.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                href="/claims/new"
                className="inline-flex items-center gap-2 rounded-xl bg-[#FF1721] px-5 py-2.5 text-sm font-semibold text-white shadow-md transition hover:bg-[#e0121b]"
              >
                <FilePlus2 className="h-4 w-4" />
                Submit a New Claim
              </Link>
              <form
                onSubmit={handleQuickTrack}
                className="flex items-center overflow-hidden rounded-xl border border-white/25 bg-white/10 backdrop-blur-xs"
              >
                <Search className="ml-3 h-4 w-4 text-blue-200" />
                <input
                  type="text"
                  value={quickTrackId}
                  onChange={(e) => setQuickTrackId(e.target.value)}
                  placeholder="Enter Claim ID (e.g. CLM-001)"
                  aria-label="Enter Claim ID to track"
                  className="w-44 bg-transparent px-2.5 py-2 text-xs font-medium text-white placeholder:text-blue-200/75 focus:outline-none sm:w-52"
                />
                <button
                  type="submit"
                  className="bg-white/15 px-3 py-2 text-xs font-semibold text-white transition hover:bg-white/25"
                >
                  Track
                </button>
              </form>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:min-w-[280px]">
            <div className="rounded-xl border border-white/15 bg-white/10 p-4 backdrop-blur-xs">
              <p className="text-xs font-medium text-blue-200">Total Claims</p>
              <p className="mt-1 text-2xl font-bold">{loading ? "—" : total}</p>
              <p className="mt-0.5 text-[11px] text-blue-200/80">
                {onlyMyUser ? "Active policyholder" : "All workspace records"}
              </p>
            </div>
            <div className="rounded-xl border border-white/15 bg-white/10 p-4 backdrop-blur-xs">
              <p className="text-xs font-medium text-blue-200">In Progress</p>
              <p className="mt-1 text-2xl font-bold">
                {loading ? "—" : stats.processingCount}
              </p>
              <p className="mt-0.5 text-[11px] text-blue-200/80">
                Pending or processing
              </p>
            </div>
            <div className="rounded-xl border border-white/15 bg-white/10 p-4 backdrop-blur-xs">
              <p className="text-xs font-medium text-blue-200">Completed</p>
              <p className="mt-1 text-2xl font-bold">
                {loading ? "—" : stats.completedCount}
              </p>
              <p className="mt-0.5 text-[11px] text-blue-200/80">
                On current page
              </p>
            </div>
            <div className="rounded-xl border border-white/15 bg-white/10 p-4 backdrop-blur-xs">
              <p className="text-xs font-medium text-blue-200">With Decision</p>
              <p className="mt-1 text-2xl font-bold">
                {loading ? "—" : stats.decidedCount}
              </p>
              <p className="mt-0.5 text-[11px] text-blue-200/80">
                Assessed records
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* How VeriClaim Works strip */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="axa-card flex items-start gap-3.5 p-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-[#00008F] dark:bg-blue-950/60 dark:text-blue-400">
            <FilePlus2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
              1. Intake &amp; Evidence Upload
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
              Provide incident details and upload PDF estimates or JPG/PNG
              damage photos securely.
            </p>
          </div>
        </div>
        <div className="axa-card flex items-start gap-3.5 p-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-[#00008F] dark:bg-blue-950/60 dark:text-blue-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
              2. Multimodal &amp; Policy RAG Analysis
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
              Backend AI modules verify policy coverage clauses, extract data,
              and check consistency.
            </p>
          </div>
        </div>
        <div className="axa-card flex items-start gap-3.5 p-4">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-red-50 text-[#D92027] dark:bg-red-950/50 dark:text-red-400">
            <FileCheck2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
              3. Explainable Assessment
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
              Review transparent decisions, confidence scores, risk signals, and
              human-review routing.
            </p>
          </div>
        </div>
      </section>

      {/* Claims Table Section */}
      <section className="axa-card overflow-hidden">
        <div className="border-b border-slate-200 p-5 dark:border-slate-800">
          <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
            <div>
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                Submitted Claims
              </h2>
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                Live data from{" "}
                <code className="rounded bg-slate-100 px-1 py-0.5 dark:bg-slate-800">
                  GET /api/claims
                </code>{" "}
                · Select any claim to follow processing or inspect its AI
                assessment.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setSkip(0);
                  setOnlyMyUser((v) => !v);
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                  onlyMyUser
                    ? "border-[#00008F] bg-blue-50 text-[#00008F] dark:border-blue-500 dark:bg-blue-950/60 dark:text-blue-300"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
                title={`Filter by active user UUID (${userId})`}
              >
                <UserCheck className="h-3.5 w-3.5" />
                {onlyMyUser ? `Filtered: ${holderName}` : "All Users"}
              </button>

              <button
                type="button"
                onClick={fetchClaims}
                disabled={loading}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
                />
                Refresh
              </button>
            </div>
          </div>

          {/* Filter & search controls */}
          <div className="mt-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 dark:text-slate-400">
                <Filter className="h-3.5 w-3.5" />
                Status:
              </span>
              {CLAIM_STATUS_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setSkip(0);
                    setStatusFilter(opt.value);
                  }}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                    statusFilter === opt.value
                      ? "bg-[#00008F] text-white dark:bg-blue-600"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter by ID, type, decision..."
                aria-label="Filter loaded claims"
                className="h-8 w-full rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-3 text-xs text-slate-800 placeholder:text-slate-400 focus:border-[#00008F] focus:bg-white focus:outline-none sm:w-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>
          </div>
        </div>

        {/* Error state */}
        {error && (
          <div className="m-5 flex flex-col justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-[#D92027] sm:flex-row sm:items-center dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-300">
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <p className="font-semibold">Could not load claims</p>
                <p className="text-xs opacity-90">{error}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={fetchClaims}
              className="self-start rounded-lg bg-[#D92027] px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 sm:self-auto"
            >
              Retry
            </button>
          </div>
        )}

        {/* Loading state */}
        {loading && (
          <div className="flex flex-col items-center justify-center gap-3 py-16 text-slate-500 dark:text-slate-400">
            <Loader2 className="h-7 w-7 animate-spin text-[#00008F] dark:text-blue-400" />
            <p className="text-sm font-medium">Loading claims from VeriClaim API...</p>
          </div>
        )}

        {/* Empty state */}
        {!loading && !error && filteredClaims.length === 0 && (
          <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-50 text-[#00008F] dark:bg-blue-950/60 dark:text-blue-400">
              <FileCheck2 className="h-6 w-6" />
            </div>
            <h3 className="mt-4 text-base font-bold text-slate-900 dark:text-white">
              No matching claims found
            </h3>
            <p className="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">
              {claims.length === 0
                ? "No claims match the selected backend filters yet. Submit a new insurance claim to begin AI triage."
                : "No claims on this page match your text filter."}
            </p>
            <div className="mt-5 flex items-center gap-3">
              {statusFilter !== "all" || onlyMyUser || searchQuery ? (
                <button
                  type="button"
                  onClick={() => {
                    setStatusFilter("all");
                    setOnlyMyUser(false);
                    setSearchQuery("");
                    setSkip(0);
                  }}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  Clear Filters
                </button>
              ) : null}
              <Link
                href="/claims/new"
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#00008F] px-4 py-2 text-xs font-semibold text-white hover:bg-[#00006b] dark:bg-blue-600 dark:hover:bg-blue-500"
              >
                <FilePlus2 className="h-3.5 w-3.5" />
                Submit New Claim
              </Link>
            </div>
          </div>
        )}

        {/* Table */}
        {!loading && !error && filteredClaims.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/80 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-400">
                  <th className="px-5 py-3.5">Claim ID</th>
                  <th className="px-5 py-3.5">Claim Type</th>
                  <th className="px-5 py-3.5">Processing Status</th>
                  <th className="px-5 py-3.5">AI Decision</th>
                  <th className="px-5 py-3.5">Submitted Date</th>
                  <th className="px-5 py-3.5 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/80 dark:divide-slate-800">
                {filteredClaims.map((claim) => (
                  <tr
                    key={claim.claim_id}
                    className="group transition hover:bg-blue-50/40 dark:hover:bg-slate-800/40"
                  >
                    <td className="whitespace-nowrap px-5 py-4">
                      <Link
                        href={`/claims/${encodeURIComponent(claim.claim_id)}`}
                        className="font-mono text-sm font-bold text-[#00008F] hover:underline dark:text-blue-400"
                      >
                        {claim.claim_id}
                      </Link>
                    </td>
                    <td className="whitespace-nowrap px-5 py-4">
                      <span className="inline-flex items-center rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                        {claim.claim_type}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-5 py-4">
                      <ClaimStatusBadge status={claim.status} />
                    </td>
                    <td className="whitespace-nowrap px-5 py-4">
                      <DecisionBadge decision={claim.decision} />
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 font-mono text-xs text-slate-500 dark:text-slate-400">
                      {claim.created_at}
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 text-right">
                      <Link
                        href={`/claims/${encodeURIComponent(claim.claim_id)}`}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition group-hover:border-[#00008F]/40 group-hover:text-[#00008F] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:group-hover:border-blue-500/50 dark:group-hover:text-blue-400"
                      >
                        Inspect
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {!loading && total > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3.5 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
            <span>
              Showing {skip + 1}–{Math.min(skip + claims.length, total)} of{" "}
              {total} claims
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={skip === 0}
                onClick={() => setSkip(Math.max(0, skip - PAGE_SIZE))}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Prev
              </button>
              <span className="font-mono">
                {currentPage} / {totalPages}
              </span>
              <button
                type="button"
                disabled={skip + PAGE_SIZE >= total}
                onClick={() => setSkip(skip + PAGE_SIZE)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Next
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
