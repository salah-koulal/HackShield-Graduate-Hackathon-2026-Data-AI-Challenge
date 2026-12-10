"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FileCheck2,
  Loader2,
  Send,
  Shield,
  User,
} from "lucide-react";
import {
  FileDropzone,
  type SelectedUploadItem,
} from "@/components/FileDropzone";
import { usePolicyContext } from "@/components/PolicyContextProvider";
import { ApiError, createClaim } from "@/lib/api";
import { CLAIM_TYPE_OPTIONS, DEMO_POLICY_PRESETS } from "@/lib/constants";
import { compileClaimDescription, isValidUuid } from "@/lib/validation";

export default function NewClaimPage() {
  const router = useRouter();
  const { userId, policyId, holderName, holderEmail, setWorkspace } =
    usePolicyContext();

  const [formUserId, setFormUserId] = useState(userId);
  const [formPolicyId, setFormPolicyId] = useState(policyId);
  const [claimType, setClaimType] = useState("auto");
  const [customClaimType, setCustomClaimType] = useState("");

  // Personal & structured incident information compiled cleanly into `description`
  const [policyholderName, setPolicyholderName] = useState(holderName);
  const [policyholderEmail, setPolicyholderEmail] = useState(holderEmail);
  const [policyholderPhone, setPolicyholderPhone] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [incidentLocation, setIncidentLocation] = useState("");
  const [estimatedAmount, setEstimatedAmount] = useState("");
  const [narrative, setNarrative] = useState("");

  const [files, setFiles] = useState<SelectedUploadItem[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showCompiledPreview, setShowCompiledPreview] = useState(false);

  const effectiveClaimType =
    claimType === "custom" ? customClaimType.trim() : claimType;

  const compiledDescription = useMemo(
    () =>
      compileClaimDescription({
        policyholderName,
        policyholderEmail,
        policyholderPhone,
        incidentDate,
        incidentLocation,
        estimatedAmount,
        narrative,
      }),
    [
      policyholderName,
      policyholderEmail,
      policyholderPhone,
      incidentDate,
      incidentLocation,
      estimatedAmount,
      narrative,
    ]
  );

  const handleSelectPreset = (presetPolicyId: string, presetType: string) => {
    setFormPolicyId(presetPolicyId);
    if (presetType === "auto" || presetType === "health") {
      setClaimType(presetType);
    }
    setWorkspace({ policyId: presetPolicyId });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!isValidUuid(formUserId)) {
      setError("Please provide a valid User UUID (user_id).");
      return;
    }
    if (!isValidUuid(formPolicyId)) {
      setError("Please provide a valid Policy UUID (policy_id).");
      return;
    }
    if (!effectiveClaimType) {
      setError("Please select or enter a claim type.");
      return;
    }
    if (!compiledDescription) {
      setError(
        "Please describe the incident so the AI triage pipeline has context to assess."
      );
      return;
    }

    setSubmitting(true);
    try {
      setWorkspace({
        userId: formUserId.trim(),
        policyId: formPolicyId.trim(),
        holderName: policyholderName.trim() || holderName,
        holderEmail: policyholderEmail.trim() || holderEmail,
      });

      const created = await createClaim({
        user_id: formUserId,
        policy_id: formPolicyId,
        claim_type: effectiveClaimType,
        description: compiledDescription,
        files: files.map((item) => item.file),
      });

      router.push(
        `/claims/${encodeURIComponent(created.claim_id)}?submitted=1`
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("An unexpected error occurred while submitting your claim.");
      }
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 transition hover:text-[#00008F] dark:text-slate-400 dark:hover:text-blue-400"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Claims Portal
          </Link>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Submit an Insurance Claim
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Provide policyholder and incident details, attach supporting PDF or
            image evidence, and launch VeriClaim&apos;s AI assessment.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Section 1: Policy & Policyholder Identity */}
        <section className="axa-card p-6">
          <div className="flex items-center gap-2.5 border-b border-slate-200 pb-4 dark:border-slate-800">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-[#00008F] dark:bg-blue-950/60 dark:text-blue-400">
              <User className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                1. Policyholder &amp; Policy Binding
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Required by{" "}
                <code className="rounded bg-slate-100 px-1 py-0.5 dark:bg-slate-800">
                  POST /api/claims
                </code>{" "}
                to link your claim to a registered policyholder and policy.
              </p>
            </div>
          </div>

          <div className="mt-5 space-y-5">
            {/* Demo Policy Quick Presets */}
            <div>
              <span className="block text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Seeded Policy Presets (Demo Database)
              </span>
              <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {DEMO_POLICY_PRESETS.map((preset) => {
                  const selected = formPolicyId.trim() === preset.policyId;
                  return (
                    <button
                      key={preset.policyId}
                      type="button"
                      onClick={() =>
                        handleSelectPreset(preset.policyId, preset.policyType)
                      }
                      className={`flex items-start justify-between gap-3 rounded-xl border p-3.5 text-left transition ${
                        selected
                          ? "border-[#00008F] bg-blue-50/70 ring-1 ring-[#00008F]/20 dark:border-blue-500 dark:bg-blue-950/40 dark:ring-blue-500/30"
                          : "border-slate-200 hover:border-slate-300 dark:border-slate-700 dark:hover:border-slate-600"
                      }`}
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-slate-900 dark:text-white">
                            {preset.policyNumber}
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                            {preset.policyType}
                          </span>
                        </div>
                        <p className="mt-1 text-xs font-medium text-slate-700 dark:text-slate-300">
                          {preset.label}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                          {preset.summary}
                        </p>
                      </div>
                      {selected && (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-[#00008F] dark:text-blue-400" />
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="user-id"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  User ID (UUID) <span className="text-[#FF1721]">*</span>
                </label>
                <input
                  id="user-id"
                  type="text"
                  required
                  value={formUserId}
                  onChange={(e) => setFormUserId(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 font-mono text-xs text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:focus:border-blue-500"
                />
              </div>
              <div>
                <label
                  htmlFor="policy-id"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Policy ID (UUID) <span className="text-[#FF1721]">*</span>
                </label>
                <input
                  id="policy-id"
                  type="text"
                  required
                  value={formPolicyId}
                  onChange={(e) => setFormPolicyId(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 font-mono text-xs text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:focus:border-blue-500"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="holder-name"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Full Name
                </label>
                <input
                  id="holder-name"
                  type="text"
                  value={policyholderName}
                  onChange={(e) => setPolicyholderName(e.target.value)}
                  placeholder="Demo Policyholder"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label
                  htmlFor="holder-email"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Contact Email
                </label>
                <input
                  id="holder-email"
                  type="email"
                  value={policyholderEmail}
                  onChange={(e) => setPolicyholderEmail(e.target.value)}
                  placeholder="demo@vericlaim.local"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label
                  htmlFor="holder-phone"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Phone (Optional)
                </label>
                <input
                  id="holder-phone"
                  type="tel"
                  value={policyholderPhone}
                  onChange={(e) => setPolicyholderPhone(e.target.value)}
                  placeholder="+33 6 00 00 00 00"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
            </div>
          </div>
        </section>

        {/* Section 2: Incident & Claim Details */}
        <section className="axa-card p-6">
          <div className="flex items-center gap-2.5 border-b border-slate-200 pb-4 dark:border-slate-800">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-[#00008F] dark:bg-blue-950/60 dark:text-blue-400">
              <Shield className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                2. Claim &amp; Incident Information
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Select the claim category and explain what happened.
              </p>
            </div>
          </div>

          <div className="mt-5 space-y-5">
            <div>
              <span className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                Claim Type <span className="text-[#FF1721]">*</span>
              </span>
              <div className="mt-2 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                {CLAIM_TYPE_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setClaimType(opt.value)}
                    className={`rounded-xl border p-3 text-left transition ${
                      claimType === opt.value
                        ? "border-[#00008F] bg-blue-50/70 dark:border-blue-500 dark:bg-blue-950/40"
                        : "border-slate-200 hover:border-slate-300 dark:border-slate-700 dark:hover:border-slate-600"
                    }`}
                  >
                    <p className="text-xs font-bold text-slate-900 dark:text-white">
                      {opt.label}
                    </p>
                    <p className="mt-1 text-[11px] leading-snug text-slate-500 dark:text-slate-400">
                      {opt.description}
                    </p>
                  </button>
                ))}
              </div>

              <div className="mt-2.5 flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setClaimType("custom")}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                    claimType === "custom"
                      ? "border-[#00008F] bg-blue-50 text-[#00008F] dark:border-blue-500 dark:bg-blue-950/40 dark:text-blue-300"
                      : "border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  Other / Custom Type
                </button>
                {claimType === "custom" && (
                  <input
                    type="text"
                    value={customClaimType}
                    onChange={(e) => setCustomClaimType(e.target.value)}
                    placeholder="e.g. travel, mechanical_failure"
                    aria-label="Custom claim type"
                    className="w-64 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                  />
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="incident-date"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Incident Date
                </label>
                <input
                  id="incident-date"
                  type="date"
                  value={incidentDate}
                  onChange={(e) => setIncidentDate(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label
                  htmlFor="incident-location"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Incident Location
                </label>
                <input
                  id="incident-location"
                  type="text"
                  value={incidentLocation}
                  onChange={(e) => setIncidentLocation(e.target.value)}
                  placeholder="e.g. Public parking - Zone A"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
              <div>
                <label
                  htmlFor="estimated-amount"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Estimated Damage (EUR)
                </label>
                <input
                  id="estimated-amount"
                  type="number"
                  min="0"
                  step="0.01"
                  value={estimatedAmount}
                  onChange={(e) => setEstimatedAmount(e.target.value)}
                  placeholder="1850"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between">
                <label
                  htmlFor="claim-description"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
                >
                  Incident Description <span className="text-[#FF1721]">*</span>
                </label>
                <button
                  type="button"
                  onClick={() => setShowCompiledPreview((v) => !v)}
                  className="text-xs font-semibold text-[#00008F] hover:underline dark:text-blue-400"
                >
                  {showCompiledPreview
                    ? "Hide payload preview"
                    : "Preview submitted description"}
                </button>
              </div>
              <textarea
                id="claim-description"
                rows={4}
                required
                value={narrative}
                onChange={(e) => setNarrative(e.target.value)}
                placeholder="Describe the incident clearly (e.g., Front bumper damaged during low-speed parking maneuver; left door scratched)."
                className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-[#00008F] focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:focus:border-blue-500"
              />
              {showCompiledPreview && (
                <div className="mt-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-300">
                  <p className="font-semibold text-slate-700 dark:text-slate-200">
                    Compiled <code>description</code> field sent to FastAPI:
                  </p>
                  <pre className="mt-1.5 whitespace-pre-wrap font-mono text-[11px]">
                    {compiledDescription || "(empty)"}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Section 3: Supporting Documents */}
        <section className="axa-card p-6">
          <div className="flex items-center gap-2.5 border-b border-slate-200 pb-4 dark:border-slate-800">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-red-50 text-[#D92027] dark:bg-red-950/50 dark:text-red-400">
              <FileCheck2 className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                3. Supporting Evidence Documents
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Upload vehicle damage photos (JPG/PNG) or repair quotes / police
                reports (PDF). Optional if uploading later.
              </p>
            </div>
          </div>

          <div className="mt-5">
            <FileDropzone items={files} onChange={setFiles} />
          </div>
        </section>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-[#D92027] dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-300"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p className="font-semibold">Submission failed</p>
              <p className="mt-0.5 text-xs">{error}</p>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Upon submission, you will be redirected to the live Claim Journey
            tracker.
          </p>
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="rounded-xl border border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              Cancel
            </Link>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-[#00008F] px-6 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#00006b] disabled:opacity-60 dark:bg-blue-600 dark:hover:bg-blue-500"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Submitting Claim...
                </>
              ) : (
                <>
                  <Send className="h-4 w-4" />
                  Submit Claim
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
