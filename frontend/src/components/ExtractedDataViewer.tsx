"use client";

import { useState } from "react";
import { Check, ChevronDown, ChevronRight, Code2, Copy, Database } from "lucide-react";
import { formatKeyLabel } from "@/lib/validation";

interface ExtractedDataViewerProps {
  data: Record<string, unknown>;
  fullPayload?: unknown;
  isPendingAssessment: boolean;
}

function renderScalarValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return String(value);
  if (typeof value === "string") return value || "—";
  return JSON.stringify(value);
}

function isPrimitive(value: unknown): boolean {
  return (
    value === null ||
    value === undefined ||
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "boolean"
  );
}

function StructuredValue({ value }: { value: unknown }) {
  if (isPrimitive(value)) {
    return (
      <span className="text-xs font-medium text-slate-800 dark:text-slate-200">
        {renderScalarValue(value)}
      </span>
    );
  }

  if (Array.isArray(value)) {
    if (value.length === 0) {
      return (
        <span className="text-xs italic text-slate-400">None reported</span>
      );
    }
    if (value.every(isPrimitive)) {
      return (
        <div className="flex flex-wrap gap-1.5">
          {value.map((item, idx) => (
            <span
              key={idx}
              className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              {renderScalarValue(item)}
            </span>
          ))}
        </div>
      );
    }

    return (
      <div className="space-y-2">
        {value.map((item, idx) => (
          <div
            key={idx}
            className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-900/60"
          >
            {typeof item === "object" && item !== null ? (
              <dl className="grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-2">
                {Object.entries(item as Record<string, unknown>).map(
                  ([k, v]) => (
                    <div key={k} className="min-w-0">
                      <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                        {formatKeyLabel(k)}
                      </dt>
                      <dd className="break-words text-xs text-slate-800 dark:text-slate-200">
                        {isPrimitive(v)
                          ? renderScalarValue(v)
                          : JSON.stringify(v)}
                      </dd>
                    </div>
                  )
                )}
              </dl>
            ) : (
              <span>{renderScalarValue(item)}</span>
            )}
          </div>
        ))}
      </div>
    );
  }

  const entries = Object.entries(value as Record<string, unknown>);
  if (entries.length === 0) {
    return <span className="text-xs italic text-slate-400">Empty object</span>;
  }

  return (
    <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
      {entries.map(([k, v]) => (
        <div
          key={k}
          className="rounded-lg border border-slate-200/80 bg-slate-50/60 p-2 dark:border-slate-800 dark:bg-slate-900/50"
        >
          <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
            {formatKeyLabel(k)}
          </dt>
          <dd className="mt-0.5 break-words text-xs font-medium text-slate-800 dark:text-slate-200">
            {isPrimitive(v) ? renderScalarValue(v) : JSON.stringify(v)}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function ExtractedDataViewer({
  data,
  fullPayload,
  isPendingAssessment,
}: ExtractedDataViewerProps) {
  const [showRaw, setShowRaw] = useState(false);
  const [copied, setCopied] = useState(false);

  const entries = Object.entries(data || {});
  const scalarEntries = entries.filter(([, v]) => isPrimitive(v));
  const complexEntries = entries.filter(([, v]) => !isPrimitive(v));

  const handleCopyJson = async () => {
    try {
      await navigator.clipboard.writeText(
        JSON.stringify(fullPayload ?? data, null, 2)
      );
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard failure
    }
  };

  return (
    <section className="axa-card p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-[#00008F] dark:bg-blue-950/60 dark:text-blue-400">
            <Database className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Extracted Evidence &amp; Policy Findings
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Structured fields extracted by OCR, Computer Vision, Form Parsing
              &amp; RAG modules
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setShowRaw((v) => !v)}
          className="no-print inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          <Code2 className="h-3.5 w-3.5" />
          {showRaw ? "Hide Raw JSON" : "Inspect Raw JSON"}
          {showRaw ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </button>
      </div>

      {entries.length === 0 ? (
        <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-4 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/40 dark:text-slate-300">
          {isPendingAssessment
            ? "No extracted document or policy data is available yet. Results will appear automatically once AI analysis modules write to analysis_results."
            : "No structured extracted data fields were returned for this claim."}
        </div>
      ) : (
        <div className="mt-5 space-y-5">
          {scalarEntries.length > 0 && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {scalarEntries.map(([key, value]) => (
                <div
                  key={key}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-900/50"
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                    {formatKeyLabel(key)}
                  </p>
                  <p className="mt-1 break-words text-sm font-bold text-slate-900 dark:text-white">
                    {renderScalarValue(value)}
                  </p>
                </div>
              ))}
            </div>
          )}

          {complexEntries.length > 0 && (
            <div className="space-y-4">
              {complexEntries.map(([key, value]) => (
                <div
                  key={key}
                  className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
                >
                  <h4 className="mb-2.5 text-xs font-bold uppercase tracking-wide text-[#00008F] dark:text-blue-400">
                    {formatKeyLabel(key)}
                  </h4>
                  <StructuredValue value={value} />
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {showRaw && (
        <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-slate-950 text-slate-100 dark:border-slate-700">
          <div className="flex items-center justify-between border-b border-slate-800 px-3.5 py-2 text-xs">
            <span className="font-mono text-slate-400">
              GET /api/claims/.../assessment
            </span>
            <button
              type="button"
              onClick={handleCopyJson}
              className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] font-semibold text-slate-200 hover:bg-slate-700"
            >
              {copied ? (
                <>
                  <Check className="h-3 w-3 text-emerald-400" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" />
                  Copy JSON
                </>
              )}
            </button>
          </div>
          <pre className="max-h-96 overflow-auto p-4 font-mono text-xs leading-relaxed">
            {JSON.stringify(fullPayload ?? data, null, 2)}
          </pre>
        </div>
      )}
    </section>
  );
}
