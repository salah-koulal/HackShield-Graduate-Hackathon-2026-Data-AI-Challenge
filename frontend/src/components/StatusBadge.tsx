"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  ShieldAlert,
  XCircle,
} from "lucide-react";

const STATUS_STYLES: Record<
  string,
  {
    label: string;
    classes: string;
    icon: React.ComponentType<{ className?: string }>;
    spin?: boolean;
  }
> = {
  pending: {
    label: "Pending",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
    icon: Clock,
  },
  processing: {
    label: "Processing",
    classes:
      "bg-blue-50 text-[#00008F] border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800/80",
    icon: Loader2,
    spin: true,
  },
  completed: {
    label: "Completed",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
    icon: CheckCircle2,
  },
  failed: {
    label: "Failed",
    classes:
      "bg-red-50 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
    icon: XCircle,
  },
};

export function ClaimStatusBadge({ status }: { status: string }) {
  const key = status.toLowerCase();
  const config = STATUS_STYLES[key] ?? {
    label: status || "Unknown",
    classes:
      "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
    icon: Clock,
  };
  const Icon = config.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${config.classes}`}
    >
      <Icon
        className={`h-3.5 w-3.5 ${config.spin ? "animate-spin" : ""}`}
      />
      {config.label}
    </span>
  );
}

const DECISION_STYLES: Record<
  string,
  {
    label: string;
    classes: string;
    icon: React.ComponentType<{ className?: string }>;
  }
> = {
  approve: {
    label: "Approved",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
    icon: CheckCircle2,
  },
  approved: {
    label: "Approved",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
    icon: CheckCircle2,
  },
  covered: {
    label: "Covered",
    classes:
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800/70",
    icon: CheckCircle2,
  },
  reject: {
    label: "Rejected",
    classes:
      "bg-red-50 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
    icon: XCircle,
  },
  rejected: {
    label: "Rejected",
    classes:
      "bg-red-50 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
    icon: XCircle,
  },
  excluded: {
    label: "Not Covered",
    classes:
      "bg-red-50 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
    icon: XCircle,
  },
  not_covered: {
    label: "Not Covered",
    classes:
      "bg-red-50 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
    icon: XCircle,
  },
  manual_review: {
    label: "Human Review",
    classes:
      "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/70",
    icon: AlertTriangle,
  },
  needs_human_review: {
    label: "Human Review",
    classes:
      "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/70",
    icon: AlertTriangle,
  },
  fraud_review: {
    label: "Fraud Review",
    classes:
      "bg-red-50 text-[#D92027] border-red-200 dark:bg-red-950/60 dark:text-red-300 dark:border-red-800/80",
    icon: ShieldAlert,
  },
};

export function DecisionBadge({ decision }: { decision: string | null }) {
  if (!decision) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-500 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-400">
        <Clock className="h-3.5 w-3.5" />
        Awaiting Decision
      </span>
    );
  }

  const key = decision.toLowerCase().trim();
  const config = DECISION_STYLES[key] ?? {
    label: decision.replace(/[_-]+/g, " "),
    classes:
      "bg-blue-50 text-[#00008F] border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800",
    icon: AlertTriangle,
  };
  const Icon = config.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${config.classes}`}
    >
      <Icon className="h-3.5 w-3.5" />
      {config.label}
    </span>
  );
}
