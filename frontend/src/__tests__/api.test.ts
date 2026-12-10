import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  checkHealth,
  createClaim,
  extractErrorMessage,
  getClaimAssessment,
  getClaimStatus,
  listClaims,
} from "@/lib/api";

describe("extractErrorMessage", () => {
  it("extracts string detail from FastAPI error", () => {
    expect(
      extractErrorMessage({ detail: "Claim 'CLM-999' not found" }, "Fallback")
    ).toBe("Claim 'CLM-999' not found");
  });

  it("extracts 422 validation error array", () => {
    expect(
      extractErrorMessage(
        {
          detail: [{ loc: ["body", "description"], msg: "Field required" }],
          message: "Request validation error",
        },
        "Fallback"
      )
    ).toBe("body.description: Field required");
  });
});

describe("API client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("submits FormData to POST /api/claims without manual Content-Type", async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          claim_id: "CLM-002",
          status: "processing",
          message: "Claim submitted successfully",
        }),
        {
          status: 202,
          headers: { "content-type": "application/json" },
        }
      )
    );
    vi.stubGlobal("fetch", mockFetch);

    const file = new File(["%PDF"], "quote.pdf", { type: "application/pdf" });
    const res = await createClaim({
      user_id: "97cc5e23-e576-4ce0-8fa0-89d51f4399c9",
      policy_id: "92c53e7b-6015-473c-9e29-adebe6891509",
      claim_type: "auto",
      description: "Parking lot impact",
      files: [file],
    });

    expect(res.claim_id).toBe("CLM-002");
    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toMatch(/\/api\/claims$/);
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect(init.headers["Content-Type"]).toBeUndefined();
  });

  it("queries GET /api/claims with filters", async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ claims: [], total: 0, skip: 0, limit: 20 }),
        {
          status: 200,
          headers: { "content-type": "application/json" },
        }
      )
    );
    vi.stubGlobal("fetch", mockFetch);

    await listClaims({ status: "processing", skip: 0, limit: 20 });
    const [url] = mockFetch.mock.calls[0];
    expect(url).toContain("/api/claims?status=processing&skip=0&limit=20");
  });

  it("fetches claim status and assessment and propagates API errors", async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            claim_id: "CLM-001",
            status: "processing",
            progress: 10,
            current_step: "Claim Submitted",
          }),
          { status: 200, headers: { "content-type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            claim_id: "CLM-001",
            status: "processing",
            extracted_data: {},
            risk_indicators: [],
            assessment: {
              decision: "manual_review",
              confidence: null,
              reason: "Assessment is not yet available",
            },
          }),
          { status: 200, headers: { "content-type": "application/json" } }
        )
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Claim 'CLM-999' not found" }), {
          status: 404,
          headers: { "content-type": "application/json" },
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ status: "ok" }), {
          status: 200,
          headers: { "content-type": "application/json" },
        })
      );
    vi.stubGlobal("fetch", mockFetch);

    const status = await getClaimStatus("CLM-001");
    expect(status.progress).toBe(10);

    const assessment = await getClaimAssessment("CLM-001");
    expect(assessment.assessment.decision).toBe("manual_review");

    await expect(getClaimStatus("CLM-999")).rejects.toThrow(ApiError);

    const health = await checkHealth();
    expect(health.data.status).toBe("ok");
  });
});
