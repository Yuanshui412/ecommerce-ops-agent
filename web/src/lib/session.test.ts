import { describe, expect, it } from "vitest"
import { createSessionId, shouldRotateSession } from "@/lib/session"

describe("session helpers", () => {
  it("creates a non-empty session id", () => {
    expect(createSessionId().length).toBeGreaterThan(8)
  })

  it("does not rotate on first scope", () => {
    expect(
      shouldRotateSession({
        prevRole: null,
        prevSeller: null,
        role: "ops",
        seller: null,
      }),
    ).toBe(false)
  })

  it("rotates when seller changes", () => {
    expect(
      shouldRotateSession({
        prevRole: "merchant",
        prevSeller: "A",
        role: "merchant",
        seller: "B",
      }),
    ).toBe(true)
  })

  it("rotates when role changes", () => {
    expect(
      shouldRotateSession({
        prevRole: "ops",
        prevSeller: null,
        role: "merchant",
        seller: null,
      }),
    ).toBe(true)
  })
})
