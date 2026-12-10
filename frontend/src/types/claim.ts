export type ClaimStatus = "pending" | "processing" | "completed" | "failed";

export interface ClaimCreateResponse {
  claim_id: string;
  status: string;
  message: string;
}

export interface ClaimStatusResponse {
  claim_id: string;
  status: ClaimStatus | string;
  progress: number;
  current_step: string | null;
}

export interface AssessmentDecision {
  decision: string;
  confidence: number | null;
  reason: string;
}

export interface ClaimAssessmentResponse {
  claim_id: string;
  status: ClaimStatus | string;
  extracted_data: Record<string, unknown>;
  risk_indicators: unknown[];
  assessment: AssessmentDecision;
}

export interface ClaimListItem {
  claim_id: string;
  claim_type: string;
  status: ClaimStatus | string;
  decision: string | null;
  created_at: string;
}

export interface ClaimListResponse {
  claims: ClaimListItem[];
  total: number;
  skip: number;
  limit: number;
}

export interface HealthResponse {
  status: string;
}

export interface ListClaimsParams {
  user_id?: string;
  status?: ClaimStatus | string;
  skip?: number;
  limit?: number;
}

export interface CreateClaimInput {
  user_id: string;
  policy_id: string;
  claim_type: string;
  description: string;
  files: File[];
}

export interface ValidationDetailItem {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
}

export interface ApiErrorPayload {
  detail?: string | ValidationDetailItem[];
  message?: string;
}
