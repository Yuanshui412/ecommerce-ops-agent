/** Shared chart value helpers (no model). Imported by chartShape.ts and Node probes. */

export const TIME_COL = /^(month|week|day|date|year|quarter|ym|year_month|order_month|period|dt)$/i

/** Category / ranking dimension columns preferred as bar X axis over id columns. */
export const DIM_COL =
  /^(category|product_category|product_category_name|customer_state|payment_type|order_status|product_id|cat)$/i

/** Scope / surrogate keys that must not become the category bar X axis. */
export const ID_COL = /^(seller_id|customer_id|order_id|trace_id|id)$/i

export function isNumber(v) {
  if (typeof v === "number" && !Number.isNaN(v)) return true
  if (typeof v === "string" && v.trim() !== "" && !Number.isNaN(Number(v.replace(/,/g, "")))) return true
  return false
}

export function toNumber(v) {
  if (typeof v === "number" && !Number.isNaN(v)) return v
  if (typeof v === "string" && v.trim() !== "") {
    const n = Number(v.replace(/,/g, ""))
    return Number.isNaN(n) ? null : n
  }
  return null
}

export function inferResultShape(columns, rows, hinted) {
  if (
    hinted === "scalar" ||
    hinted === "time_trend" ||
    hinted === "ranking_or_category" ||
    hinted === "period_compare" ||
    hinted === "table_only"
  ) {
    return hinted
  }
  const cols = columns || []
  const data = rows || []
  if (!cols.length) return "table_only"
  if (data.length <= 1 && cols.length <= 2) {
    const numericish = cols.filter((c) => data[0] && isNumber(data[0][c])).length
    if (data.length <= 1 && numericish >= 1) return "scalar"
  }
  const timeCols = cols.filter((c) => TIME_COL.test(c))
  const compareHint = cols.some((c) => /period|compare|vs|上期|本期|同比|环比/i.test(c))
  if (compareHint) return "period_compare"
  if (timeCols.length && data.length >= 2) return "time_trend"
  if (data.length >= 2 && cols.length >= 2) return "ranking_or_category"
  if (data.length <= 1) return "scalar"
  return "table_only"
}

function numericMetricKeys(columns, rows, xKey) {
  return (columns || []).filter(
    (c) => c !== xKey && (rows || []).some((r) => isNumber(r[c])),
  )
}

/**
 * Map result_shape to chart kind. period_compare is always grouped_bar
 * (PRD 2.0: 两个时期的对比用分组柱状图), also for a single metric laid out as
 * period + one measure. There the chart draws one series split by period and
 * never duplicates the same column as two identical series.
 */
export function chartKindForShape(shape) {
  switch (shape) {
    case "scalar":
    case "table_only":
      return "none"
    case "time_trend":
      return "line"
    case "ranking_or_category":
      return "bar"
    case "period_compare":
      return "grouped_bar"
    default:
      return "none"
  }
}

export function pickAxes(columns, rows) {
  const cols = columns || []
  const data = rows || []
  const timeCols = cols.filter((c) => TIME_COL.test(c))
  let xKey = timeCols[0]
  if (!xKey) {
    const knownDim = cols.find((c) => DIM_COL.test(c))
    if (knownDim) xKey = knownDim
  }
  if (!xKey) {
    // Prefer a non-id, non-metric label column (e.g. category before seller_id).
    xKey =
      cols.find(
        (c) =>
          !ID_COL.test(c) &&
          data.some((r) => r[c] != null && !isNumber(r[c])),
      ) || cols.find((c) => !ID_COL.test(c)) || cols[0]
  }
  const yKey =
    cols.find((c) => c !== xKey && data.some((r) => isNumber(r[c]))) ||
    cols.find((c) => c !== xKey) ||
    cols[0]
  return { xKey, yKey }
}

export function pickGroupedBarKeys(columns, rows) {
  const cols = columns || []
  const data = rows || []
  const { xKey } = pickAxes(cols, data)
  const numericKeys = numericMetricKeys(cols, data, xKey)
  if (numericKeys.length >= 2) {
    return { xKey, yKeys: [numericKeys[0], numericKeys[1]] }
  }
  // Single metric: grouped_bar draws this one series split by the x column. Do not return [y, y].
  if (numericKeys.length === 1) {
    return { xKey, yKeys: [numericKeys[0]] }
  }
  const others = cols.filter((c) => c !== xKey)
  if (others.length >= 2) {
    return { xKey, yKeys: [others[0], others[1]] }
  }
  const y = others[0] || cols[0]
  return { xKey, yKeys: [y] }
}

/** Values the chart will plot — must equal the same query rows' numeric cells. */
export function chartValuesFromRows(columns, rows, shape) {
  const kind = chartKindForShape(inferResultShape(columns, rows, shape), columns, rows)
  if (kind === "none") return []
  if (kind === "grouped_bar") {
    const { yKeys } = pickGroupedBarKeys(columns, rows)
    const out = []
    for (const r of rows) {
      for (const k of yKeys) {
        const n = toNumber(r[k])
        if (n != null) out.push(n)
      }
    }
    return out
  }
  const { yKey } = pickAxes(columns, rows)
  return rows.map((r) => toNumber(r[yKey])).filter((n) => n != null)
}
