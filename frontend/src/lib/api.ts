import type {
  ApiErrorPayload,
  ClaimAssessmentResponse,
  ClaimCreateResponse,
  ClaimListResponse,
  ClaimStatusResponse,
  CreateClaimInput,
  HealthResponse,
  ListClaimsParams,
} from "@/types/claim";
import { API_BASE_URL } from "./constants";

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const data = payload as ApiErrorPayload;

  if (typeof data.detail === "string" && data.detail.trim()) {
    return data.detail;
  }

  if (Array.isArray(data.detail) && data.detail.length > 0) {
    const first = data.detail[0];
    const loc = Array.isArray(first?.loc) ? first.loc.join(".") : "";
    const msg = first?.msg || data.message || fallback;
    return loc ? `${loc}: ${msg}` : msg;
  }

  if (typeof data.message === "string" && data.message.trim()) {
    return data.message;
  }

  return fallback;
}

async function requestJson<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch (error) {
    throw new ApiError(
      `Unable to reach VeriClaim API at ${API_BASE_URL}. Please ensure the FastAPI backend is running.`,
      0,
      error
    );
  }

  let body: unknown = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      body = await response.json();
    } catch {
      body = null;
    }
  } else {
    try {
      const text = await response.text();
      body = text ? { detail: text } : null;
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    const message = extractErrorMessage(
      body,
      `Request failed with status ${response.status}`
    );
    throw new ApiError(message, response.status, body);
  }

  return body as T;
}

export async function checkHealth(): Promise<{
  data: HealthResponse;
  latencyMs: number;
}> {
  const start = performance.now();
  const data = await requestJson<HealthResponse>("/health", {
    cache: "no-store",
  });
  const latencyMs = Math.max(1, Math.round(performance.now() - start));
  return { data, latencyMs };
}

export async function createClaim(
  input: CreateClaimInput
): Promise<ClaimCreateResponse> {
  const formData = new FormData();
  formData.append("user_id", input.user_id.trim());
  formData.append("policy_id", input.policy_id.trim());
  formData.append("claim_type", input.claim_type.trim());
  formData.append("description", input.description.trim());

  for (const file of input.files) {
    formData.append("files", file);
  }

  // Do not set Content-Type manually for FormData; browser sets multipart boundary.
  return requestJson<ClaimCreateResponse>("/api/claims", {
    method: "POST",
    body: formData,
  });
}

export async function listClaims(
  params: ListClaimsParams = {}
): Promise<ClaimListResponse> {
  const search = new URLSearchParams();
  if (params.user_id?.trim()) search.set("user_id", params.user_id.trim());
  if (params.status && params.status !== "all") {
    search.set("status", params.status);
  }
  if (typeof params.skip === "number") search.set("skip", String(params.skip));
  if (typeof params.limit === "number") {
    search.set("limit", String(params.limit));
  }

  const query = search.toString();
  return requestJson<ClaimListResponse>(
    `/api/claims${query ? `?${query}` : ""}`,
    { cache: "no-store" }
  );
}

export async function getClaimStatus(
  claimId: string
): Promise<ClaimStatusResponse> {
  return requestJson<ClaimStatusResponse>(
    `/api/claims/${encodeURIComponent(claimId)}/status`,
    { cache: "no-store" }
  );
}

export async function getClaimAssessment(
  claimId: string
): Promise<ClaimAssessmentResponse> {
  return requestJson<ClaimAssessmentResponse>(
    `/api/claims/${encodeURIComponent(claimId)}/assessment`,
    { cache: "no-store" }
  );
}
