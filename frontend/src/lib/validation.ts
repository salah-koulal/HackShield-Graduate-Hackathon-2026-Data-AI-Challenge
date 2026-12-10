import {
  ALLOWED_CONTENT_TYPES,
  ALLOWED_EXTENSIONS,
  MAX_FILE_SIZE_BYTES,
  MAX_FILE_SIZE_MB,
} from "./constants";

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const UUID_COMPACT_REGEX = /^[0-9a-f]{32}$/i;

export function isValidUuid(value: string): boolean {
  const trimmed = value.trim();
  return UUID_REGEX.test(trimmed) || UUID_COMPACT_REGEX.test(trimmed);
}

export function getFileExtension(filename: string): string {
  const lastDot = filename.lastIndexOf(".");
  if (lastDot === -1) return "";
  return filename.slice(lastDot).toLowerCase();
}

export function normalizeMimeType(mimeType: string): string {
  const normalized = (mimeType || "").toLowerCase().trim();
  if (normalized === "image/jpg") return "image/jpeg";
  return normalized;
}

export interface FileValidationResult {
  valid: boolean;
  error?: string;
}

/**
 * Mirrors backend/api/services/file_service.py validation rules exactly
 * so users receive immediate feedback before uploading.
 */
export function validateUploadFile(file: File): FileValidationResult {
  if (!file.name || !file.name.trim()) {
    return { valid: false, error: "Uploaded file is missing a filename." };
  }

  const ext = getFileExtension(file.name);
  if (!ext || !(ext in ALLOWED_EXTENSIONS)) {
    return {
      valid: false,
      error: `Unsupported file type "${ext || "unknown"}" for "${file.name}". Allowed: PDF, JPG, JPEG, PNG.`,
    };
  }

  const mime = normalizeMimeType(file.type);
  const expectedMime = ALLOWED_EXTENSIONS[ext];
  if (mime && !ALLOWED_CONTENT_TYPES.has(mime)) {
    return {
      valid: false,
      error: `Unsupported content type "${file.type}" for "${file.name}".`,
    };
  }
  if (mime && mime !== expectedMime) {
    return {
      valid: false,
      error: `Content type "${mime}" does not match extension "${ext}" for "${file.name}".`,
    };
  }

  if (file.size === 0) {
    return {
      valid: false,
      error: `File "${file.name}" is empty (0 bytes).`,
    };
  }

  if (file.size > MAX_FILE_SIZE_BYTES) {
    return {
      valid: false,
      error: `File "${file.name}" exceeds the ${MAX_FILE_SIZE_MB} MB size limit.`,
    };
  }

  return { valid: true };
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export interface StructuredIncidentDetails {
  policyholderName?: string;
  policyholderEmail?: string;
  policyholderPhone?: string;
  incidentDate?: string;
  incidentLocation?: string;
  estimatedAmount?: string;
  narrative: string;
}

export function compileClaimDescription(details: StructuredIncidentDetails): string {
  const lines: string[] = [];
  const narrative = details.narrative.trim();
  if (narrative) {
    lines.push(narrative);
  }

  const meta: string[] = [];
  if (details.incidentDate?.trim()) {
    meta.push(`Incident Date: ${details.incidentDate.trim()}`);
  }
  if (details.incidentLocation?.trim()) {
    meta.push(`Location: ${details.incidentLocation.trim()}`);
  }
  if (details.estimatedAmount?.trim()) {
    meta.push(`Estimated Amount: ${details.estimatedAmount.trim()} EUR`);
  }
  if (details.policyholderName?.trim()) {
    meta.push(`Policyholder: ${details.policyholderName.trim()}`);
  }
  if (details.policyholderEmail?.trim()) {
    meta.push(`Contact Email: ${details.policyholderEmail.trim()}`);
  }
  if (details.policyholderPhone?.trim()) {
    meta.push(`Phone: ${details.policyholderPhone.trim()}`);
  }

  if (meta.length > 0) {
    if (lines.length > 0) lines.push("");
    lines.push(meta.join(" | "));
  }

  return lines.join("\n").trim();
}

export function formatConfidence(confidence: number | null | undefined): {
  label: string;
  percent: number | null;
} {
  if (confidence === null || confidence === undefined || Number.isNaN(confidence)) {
    return { label: "Not computed yet", percent: null };
  }
  const normalized = confidence <= 1 ? confidence * 100 : confidence;
  const clamped = Math.max(0, Math.min(100, Math.round(normalized)));
  return { label: `${clamped}%`, percent: clamped };
}

export function formatKeyLabel(key: string): string {
  return key
    .replace(/[_-]+/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
