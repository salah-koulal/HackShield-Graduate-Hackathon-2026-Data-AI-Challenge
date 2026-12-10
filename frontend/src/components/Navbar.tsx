"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  FilePlus2,
  LayoutDashboard,
  RotateCcw,
  Search,
  Settings2,
  X,
} from "lucide-react";
import { checkHealth } from "@/lib/api";
import { DEMO_POLICY_PRESETS } from "@/lib/constants";
import { isValidUuid } from "@/lib/validation";
import { usePolicyContext } from "./PolicyContextProvider";
import { ThemeToggle } from "./ThemeToggle";

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const { userId, policyId, holderName, setWorkspace, resetToDemoSeed } =
    usePolicyContext();

  const [lookupId, setLookupId] = useState("");
  const [healthState, setHealthState] = useState<
    "checking" | "online" | "offline"
  >("checking");
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [draftUserId, setDraftUserId] = useState(userId);
  const [draftPolicyId, setDraftPolicyId] = useState(policyId);
  const [draftName, setDraftName] = useState(holderName);
  const [draftError, setDraftError] = useState<string | null>(null);

  useEffect(() => {
    setDraftUserId(userId);
    setDraftPolicyId(policyId);
    setDraftName(holderName);
  }, [userId, policyId, holderName]);

  useEffect(() => {
    let active = true;
    const probe = async () => {
      try {
        const result = await checkHealth();
        if (!active) return;
        setHealthState(result.data.status === "ok" ? "online" : "offline");
        setLatencyMs(result.latencyMs);
      } catch {
        if (!active) return;
        setHealthState("offline");
        setLatencyMs(null);
      }
    };
    probe();
    const timer = setInterval(probe, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const handleLookupSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = lookupId.trim();
    if (!trimmed) return;
    setLookupId("");
    router.push(`/claims/${encodeURIComponent(trimmed)}`);
  };

  const handleSaveWorkspace = (e: React.FormEvent) => {
    e.preventDefault();
    if (!isValidUuid(draftUserId)) {
      setDraftError("User ID must be a valid UUID.");
      return;
    }
    if (!isValidUuid(draftPolicyId)) {
      setDraftError("Policy ID must be a valid UUID.");
      return;
    }
    setDraftError(null);
    setWorkspace({
      userId: draftUserId.trim(),
      policyId: draftPolicyId.trim(),
      holderName: draftName.trim() || "Policyholder",
    });
    setSettingsOpen(false);
  };

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md dark:border-slate-800 dark:bg-[#0B1120]/90">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          {/* Brand */}
          <div className="flex items-center gap-6">
            <Link
              href="/"
              className="group flex items-center gap-2.5 focus:outline-none"
            >
              <div className="relative flex h-9 w-9 items-center justify-center overflow-hidden rounded-lg bg-[#00008F] shadow-sm transition group-hover:bg-[#00006b] dark:bg-blue-600 dark:group-hover:bg-blue-500">
                <svg
                  viewBox="0 0 36 36"
                  className="h-9 w-9"
                  aria-hidden="true"
                >
                  <path
                    d="M0 30 L30 0 L36 0 L36 6 L6 36 L0 36 Z"
                    fill="#FF1721"
                  />
                  <path
                    d="M11 19.5 L15.5 24 L25 13.5"
                    fill="none"
                    stroke="#FFFFFF"
                    strokeWidth="2.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>
              <div className="leading-tight">
                <div className="flex items-center gap-1.5">
                  <span className="text-base font-bold tracking-tight text-[#00008F] dark:text-white">
                    VeriClaim
                  </span>
                  <span className="rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#FF1721] dark:bg-red-950/60 dark:text-red-400">
                    AXA AI
                  </span>
                </div>
                <p className="hidden text-[11px] font-medium text-slate-500 sm:block dark:text-slate-400">
                  Intelligent Claims Triage
                </p>
              </div>
            </Link>

            <nav className="hidden items-center gap-1 md:flex">
              <Link
                href="/"
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  pathname === "/"
                    ? "bg-blue-50 text-[#00008F] dark:bg-blue-950/70 dark:text-blue-300"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                }`}
              >
                <LayoutDashboard className="h-4 w-4" />
                Claims Portal
              </Link>
              <Link
                href="/claims/new"
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  pathname === "/claims/new"
                    ? "bg-blue-50 text-[#00008F] dark:bg-blue-950/70 dark:text-blue-300"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                }`}
              >
                <FilePlus2 className="h-4 w-4" />
                Submit Claim
              </Link>
            </nav>
          </div>

          {/* Right controls */}
          <div className="flex items-center gap-2 sm:gap-3">
            {/* Quick Claim ID lookup */}
            <form
              onSubmit={handleLookupSubmit}
              className="relative hidden lg:block"
            >
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={lookupId}
                onChange={(e) => setLookupId(e.target.value)}
                placeholder="Track ID (e.g. CLM-001)"
                aria-label="Track Claim ID"
                className="h-9 w-48 rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-3 text-xs font-medium text-slate-800 placeholder:text-slate-400 focus:border-[#00008F] focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:focus:border-blue-500"
              />
            </form>

            {/* Backend health indicator */}
            <div
              title={
                healthState === "online"
                  ? `FastAPI backend connected (${latencyMs ?? "-"} ms)`
                  : healthState === "offline"
                    ? "FastAPI backend unreachable"
                    : "Checking FastAPI backend"
              }
              className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600 sm:inline-flex dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  healthState === "online"
                    ? "bg-emerald-500"
                    : healthState === "offline"
                      ? "bg-[#FF1721]"
                      : "animate-pulse bg-amber-400"
                }`}
              />
              <Activity className="h-3 w-3 opacity-70" />
              <span>
                {healthState === "online"
                  ? `API Online${latencyMs ? ` · ${latencyMs}ms` : ""}`
                  : healthState === "offline"
                    ? "API Offline"
                    : "Connecting"}
              </span>
            </div>

            {/* Policyholder / Seed Binding Button */}
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              title="Configure active User & Policy UUIDs"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-semibold text-slate-700 transition hover:border-blue-600/40 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:border-blue-400/50 dark:hover:bg-slate-800"
            >
              <Settings2 className="h-3.5 w-3.5 text-[#00008F] dark:text-blue-400" />
              <span className="hidden sm:inline">Policy Context</span>
            </button>

            <ThemeToggle />

            <Link
              href="/claims/new"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#00008F] px-3.5 text-xs font-semibold text-white shadow-sm transition hover:bg-[#00006b] dark:bg-blue-600 dark:hover:bg-blue-500"
            >
              <FilePlus2 className="h-3.5 w-3.5" />
              <span>New Claim</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Policy Context Drawer / Modal */}
      {settingsOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="policy-context-title"
        >
          <div className="axa-card w-full max-w-lg p-6">
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
              <div>
                <h2
                  id="policy-context-title"
                  className="text-lg font-bold text-slate-900 dark:text-white"
                >
                  Policyholder &amp; Policy Context
                </h2>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  The FastAPI backend binds each claim to an existing{" "}
                  <code className="rounded bg-slate-100 px-1 py-0.5 dark:bg-slate-800">
                    user_id
                  </code>{" "}
                  and{" "}
                  <code className="rounded bg-slate-100 px-1 py-0.5 dark:bg-slate-800">
                    policy_id
                  </code>{" "}
                  UUID.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                aria-label="Close policy context settings"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSaveWorkspace} className="mt-4 space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  Quick Select Demo Policy Preset
                </label>
                <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {DEMO_POLICY_PRESETS.map((preset) => (
                    <button
                      key={preset.policyId}
                      type="button"
                      onClick={() => {
                        setDraftPolicyId(preset.policyId);
                        setDraftError(null);
                      }}
                      className={`rounded-lg border p-2.5 text-left transition ${
                        draftPolicyId === preset.policyId
                          ? "border-[#00008F] bg-blue-50/70 dark:border-blue-500 dark:bg-blue-950/40"
                          : "border-slate-200 hover:border-slate-300 dark:border-slate-700 dark:hover:border-slate-600"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-slate-900 dark:text-white">
                          {preset.policyNumber}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                          {preset.policyType}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                        {preset.label}
                      </p>
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label
                  htmlFor="ctx-holder-name"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Policyholder Display Name
                </label>
                <input
                  id="ctx-holder-name"
                  type="text"
                  value={draftName}
                  onChange={(e) => setDraftName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label
                  htmlFor="ctx-user-id"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  User UUID (<code>user_id</code>)
                </label>
                <input
                  id="ctx-user-id"
                  type="text"
                  value={draftUserId}
                  onChange={(e) => setDraftUserId(e.target.value)}
                  placeholder="97cc5e23-e576-4ce0-8fa0-89d51f4399c9"
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-xs text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label
                  htmlFor="ctx-policy-id"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Policy UUID (<code>policy_id</code>)
                </label>
                <input
                  id="ctx-policy-id"
                  type="text"
                  value={draftPolicyId}
                  onChange={(e) => setDraftPolicyId(e.target.value)}
                  placeholder="92c53e7b-6015-473c-9e29-adebe6891509"
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-xs text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>

              {draftError && (
                <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-[#D92027] dark:border-red-900/60 dark:bg-red-950/50 dark:text-red-300">
                  {draftError}
                </p>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    resetToDemoSeed();
                    setDraftError(null);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset Demo Seed IDs
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSettingsOpen(false)}
                    className="rounded-lg px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="rounded-lg bg-[#00008F] px-4 py-2 text-xs font-semibold text-white hover:bg-[#00006b] dark:bg-blue-600 dark:hover:bg-blue-500"
                  >
                    Save Context
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
