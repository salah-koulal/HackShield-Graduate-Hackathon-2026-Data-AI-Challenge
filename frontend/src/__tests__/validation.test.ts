import { describe, expect, it } from "vitest";
import { MAX_FILE_SIZE_BYTES } from "@/lib/constants";
import {
  compileClaimDescription,
  formatConfidence,
  formatFileSize,
  isValidUuid,
  validateUploadFile,
} from "@/lib/validation";

describe("isValidUuid", () => {
  it("accepts standard and compact UUIDs", () => {
    expect(isValidUuid("97cc5e23-e576-4ce0-8fa0-89d51f4399c9")).toBe(true);
    expect(isValidUuid("97cc5e23e5764ce08fa089d51f4399c9")).toBe(true);
  });

  it("rejects malformed UUIDs", () => {
    expect(isValidUuid("not-a-uuid")).toBe(false);
    expect(isValidUuid("")).toBe(false);
  });
});

describe("validateUploadFile", () => {
  it("accepts valid PDF, JPG, and PNG files", () => {
    const pdf = new File(["%PDF-1.4"], "estimate.pdf", {
      type: "application/pdf",
    });
    const jpg = new File(["imgdata"], "damage.jpg", { type: "image/jpeg" });
    const png = new File(["pngdata"], "bumper.png", { type: "image/png" });

    expect(validateUploadFile(pdf).valid).toBe(true);
    expect(validateUploadFile(jpg).valid).toBe(true);
    expect(validateUploadFile(png).valid).toBe(true);
  });

  it("rejects unsupported extensions", () => {
    const txt = new File(["hello"], "notes.txt", { type: "text/plain" });
    const res = validateUploadFile(txt);
    expect(res.valid).toBe(false);
    expect(res.error).toContain("Unsupported file type");
  });

  it("rejects extension and content type mismatches", () => {
    const fakePdf = new File(["img"], "photo.pdf", { type: "image/png" });
    const res = validateUploadFile(fakePdf);
    expect(res.valid).toBe(false);
    expect(res.error).toContain("does not match");
  });

  it("rejects empty files", () => {
    const empty = new File([], "empty.pdf", { type: "application/pdf" });
    const res = validateUploadFile(empty);
    expect(res.valid).toBe(false);
    expect(res.error).toContain("empty");
  });

  it("rejects files exceeding 20 MB", () => {
    const oversized = new File(["x"], "huge.jpg", { type: "image/jpeg" });
    Object.defineProperty(oversized, "size", {
      value: MAX_FILE_SIZE_BYTES + 1,
    });
    const res = validateUploadFile(oversized);
    expect(res.valid).toBe(false);
    expect(res.error).toContain("exceeds");
  });
});

describe("compileClaimDescription", () => {
  it("combines narrative and structured metadata", () => {
    const text = compileClaimDescription({
      narrative: "Front bumper hit in parking lot.",
      incidentDate: "2026-11-17",
      estimatedAmount: "1850",
      policyholderName: "Demo Policyholder",
    });
    expect(text).toContain("Front bumper hit in parking lot.");
    expect(text).toContain("Incident Date: 2026-11-17");
    expect(text).toContain("Estimated Amount: 1850 EUR");
    expect(text).toContain("Policyholder: Demo Policyholder");
  });
});

describe("formatConfidence & formatFileSize", () => {
  it("formats null, decimal, and percentage confidence values", () => {
    expect(formatConfidence(null)).toEqual({
      label: "Not computed yet",
      percent: null,
    });
    expect(formatConfidence(0.91)).toEqual({ label: "91%", percent: 91 });
    expect(formatConfidence(85)).toEqual({ label: "85%", percent: 85 });
  });

  it("formats file sizes cleanly", () => {
    expect(formatFileSize(512)).toBe("512 B");
    expect(formatFileSize(2048)).toBe("2.0 KB");
  });
});
