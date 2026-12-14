/** Types for shared chart value helpers in chartValuesCore.mjs */

export type ResultShapeName =
  | "scalar"
  | "time_trend"
  | "ranking_or_category"
  | "period_compare"
  | "table_only"

export type ChartKindName = "none" | "line" | "bar" | "grouped_bar"

export declare const TIME_COL: RegExp
export declare const DIM_COL: RegExp
export declare const ID_COL: RegExp

export declare function isNumber(v: unknown): boolean

export declare function toNumber(v: unknown): number | null

export declare function inferResultShape(
  columns?: string[],
  rows?: Record<string, unknown>[],
  hinted?: string | null,
): ResultShapeName

export declare function chartKindForShape(
  shape: ResultShapeName | string | null | undefined,
  columns?: string[],
  rows?: Record<string, unknown>[],
): ChartKindName

export declare function pickAxes(
  columns: string[],
  rows: Record<string, unknown>[],
): { xKey: string; yKey: string }

export declare function pickGroupedBarKeys(
  columns: string[],
  rows: Record<string, unknown>[],
): { xKey: string; yKeys: string[] }

export declare function chartValuesFromRows(
  columns: string[],
  rows: Record<string, unknown>[],
  shape?: string | null,
): number[]
