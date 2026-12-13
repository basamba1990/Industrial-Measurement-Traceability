import { describe, expect, it } from "vitest";
import { backendIntegration } from "@/lib/api-contract";
import { phase4Archive, phase4Measurement, phase4Receipt, previewOrigin } from "@/lib/phase4-preview";

describe("Phase 4 archived preview", () => {
  it("keeps the original civil timestamp as a string without converting it", () => {
    const originalTimestamp = phase4Archive.selected_measurement.observed_at;

    expect(typeof originalTimestamp).toBe("string");
    expect(phase4Measurement.observed_at).toBe(originalTimestamp);
    expect(originalTimestamp).not.toMatch(/(?:Z|[+-]\d{2}:?\d{2})$/);
  });

  it("labels the sample as a historical archive and preserves the source receipt", () => {
    expect(previewOrigin).toContain("ARCHIVE PHASE 4");
    expect(phase4Receipt.trace_id).toBeTruthy();
    expect(phase4Receipt.status).toBeTruthy();
    expect(phase4Receipt.verification_classification).toBeTruthy();
  });

  it("does not claim a live backend integration when HTTP routes are absent", () => {
    expect(backendIntegration).toEqual({
      state: "unavailable",
      reason: "no_verified_http_routes",
      detail: expect.any(String),
    });
  });
});
