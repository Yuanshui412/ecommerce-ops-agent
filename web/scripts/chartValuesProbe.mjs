#!/usr/bin/env node
/** CLI: node chartValuesProbe.mjs '<json>' -> prints chartValuesFromRows JSON */
import { chartValuesFromRows } from "../src/lib/chartValuesCore.mjs";

const raw = process.argv[2];
if (!raw) {
  console.error("usage: node chartValuesProbe.mjs '{\"columns\":[],\"rows\":[],\"shape\":null}'");
  process.exit(2);
}
const input = JSON.parse(raw);
const out = chartValuesFromRows(input.columns || [], input.rows || [], input.shape ?? null);
process.stdout.write(JSON.stringify(out));
