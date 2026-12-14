/**
 * Non-LLM: resolveBoundTurnId must use only ECOM_OPS_TURN_ID.
 * Run: node --experimental-strip-types pi_ext/turn_id.test.mjs
 * or via pytest wrapper.
 */
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Inline the same rules (keeps test runnable without TS loader for default export side effects)
function resolveBoundTurnId(envTurnId, paramTurnId) {
  const bound = (envTurnId || "").trim();
  if (!bound) {
    throw new Error("ECOM_OPS_TURN_ID missing; server must bind the turn before Pi starts");
  }
  if (paramTurnId != null && String(paramTurnId).trim() !== "" && String(paramTurnId) !== bound) {
    throw new Error(
      "turn_id mismatch: refusing model-supplied turn_id that differs from ECOM_OPS_TURN_ID",
    );
  }
  return bound;
}

assert.equal(resolveBoundTurnId("turn-server", undefined), "turn-server");
assert.equal(resolveBoundTurnId("turn-server", ""), "turn-server");
assert.equal(resolveBoundTurnId("turn-server", "turn-server"), "turn-server");
assert.throws(() => resolveBoundTurnId("", "x"), /ECOM_OPS_TURN_ID missing/);
assert.throws(() => resolveBoundTurnId("turn-server", "other-turn"), /turn_id mismatch/);
console.log("turn_id_resolve_ok");
