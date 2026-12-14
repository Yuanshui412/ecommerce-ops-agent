/** Code-side chart type from columns/rows / optional result_shape. Never from the model. */

export type ResultShape =
  | "scalar"
  | "time_trend"
  | "ranking_or_category"
  | "period_compare"
  | "table_only"

export type ChartKind = "none" | "line" | "bar" | "grouped_bar"

export {
  chartKindForShape,
  chartValuesFromRows,
  inferResultShape,
  pickAxes,
  pickGroupedBarKeys,
  DIM_COL,
  ID_COL,
  TIME_COL,
} from "./chartValuesCore.mjs"
