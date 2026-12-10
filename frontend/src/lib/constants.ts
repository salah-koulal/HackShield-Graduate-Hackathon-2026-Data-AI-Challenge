export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export const MAX_FILE_SIZE_MB = 20;
export const MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024;

export const ALLOWED_EXTENSIONS: Record<string, string> = {
  ".pdf": "application/pdf",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
};

export const ALLOWED_CONTENT_TYPES = new Set<string>([
  "application/pdf",
  "image/jpeg",
  "image/png",
]);

export const ACCEPTED_FILE_INPUT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";

export interface PolicyPreset {
  label: string;
  policyNumber: string;
  policyId: string;
  policyType: string;
  summary: string;
}

export const DEMO_USER_ID = "97cc5e23-e576-4ce0-8fa0-89d51f4399c9";
export const DEMO_USER_NAME = "Demo Policyholder";
export const DEMO_USER_EMAIL = "demo@vericlaim.local";

export const DEMO_POLICY_PRESETS: PolicyPreset[] = [
  {
    label: "Auto Comprehensive",
    policyNumber: "POL-AUTO-001",
    policyId: "92c53e7b-6015-473c-9e29-adebe6891509",
    policyType: "auto",
    summary: "Collision covered · $50,000 liability limit · $500 deductible",
  },
  {
    label: "Health Protection",
    policyNumber: "POL-HEALTH-001",
    policyId: "1d575c49-f1cb-4447-9c46-02e0167e6611",
    policyType: "health",
    summary: "Hospitalization covered · $100,000 annual limit",
  },
];

export const CLAIM_TYPE_OPTIONS = [
  { value: "auto", label: "Auto / Motor", description: "Collision, parking impact, glass, or bodywork" },
  { value: "health", label: "Health / Medical", description: "Hospitalization, specialist care, or prescriptions" },
  { value: "property", label: "Home / Property", description: "Water damage, theft, fire, or weather" },
  { value: "liability", label: "Third-Party Liability", description: "Personal or civil liability claims" },
] as const;

export const CLAIM_STATUS_OPTIONS = [
  { value: "all", label: "All Statuses" },
  { value: "pending", label: "Pending" },
  { value: "processing", label: "Processing" },
  { value: "completed", label: "Completed" },
  { value: "failed", label: "Failed" },
] as const;

export const POLL_INTERVAL_MS = 2500;
