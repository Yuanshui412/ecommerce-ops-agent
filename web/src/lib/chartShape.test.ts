import { describe, expect, it } from "vitest"
import {
  chartKindForShape,
  chartValuesFromRows,
  inferResultShape,
  pickAxes,
  pickGroupedBarKeys,
} from "./chartShape"

/** Excerpt from tests/fixtures/eval_73_Q3_report_rerun_raw.json (no live model). */
const savedReportTables = [
  {
    title: "gmv_by_category",
    result_shape: "ranking_or_category",
    columns: ["seller_id", "category", "gmv"],
    rows: [
      { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "computers_accessories", gmv: 114 },
      { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "fashion_bags_accessories", gmv: 1003 },
      { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "perfumery", gmv: 63 },
      { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "watches_gifts", gmv: 12301 },
    ],
  },
  {
    title: "gmv_period_compare",
    result_shape: "period_compare",
    columns: ["period", "gmv"],
    rows: [
      { period: "本期", gmv: 13481 },
      { period: "上期", gmv: 11369 },
    ],
  },
]

describe("chartShape", () => {
  it("scalar -> no chart", () => {
    expect(inferResultShape(["gmv"], [{ gmv: 1 }])).toBe("scalar")
    expect(chartKindForShape("scalar")).toBe("none")
  })
  it("time trend -> line", () => {
    expect(
      inferResultShape(
        ["month", "gmv"],
        [
          { month: "2018-01", gmv: 1 },
          { month: "2018-02", gmv: 2 },
        ],
      ),
    ).toBe("time_trend")
    expect(chartKindForShape("time_trend")).toBe("line")
  })
  it("ranking -> bar with category as x even when seller_id is first", () => {
    const cols = ["seller_id", "category", "gmv"]
    const rows = [
      { seller_id: "s1", category: "a", gmv: 3 },
      { seller_id: "s1", category: "b", gmv: 1 },
    ]
    expect(inferResultShape(cols, rows)).toBe("ranking_or_category")
    expect(chartKindForShape("ranking_or_category", cols, rows)).toBe("bar")
    const { xKey, yKey } = pickAxes(cols, rows)
    expect(xKey).toBe("category")
    expect(yKey).toBe("gmv")
  })
  it("period compare with two metric columns stays grouped_bar", () => {
    const cols = ["category", "gmv_本期", "gmv_上期"]
    const rows = [
      { category: "电子", gmv_本期: 10, gmv_上期: 8 },
      { category: "家居", gmv_本期: 5, gmv_上期: 7 },
    ]
    expect(inferResultShape(cols, rows)).toBe("period_compare")
    expect(chartKindForShape("period_compare", cols, rows)).toBe("grouped_bar")
    const { yKeys } = pickGroupedBarKeys(cols, rows)
    expect(yKeys).toEqual(["gmv_本期", "gmv_上期"])
    expect(yKeys[0]).not.toBe(yKeys[1])
    expect(chartValuesFromRows(cols, rows)).toEqual([10, 8, 5, 7])
  })
  it("single-metric period compare stays grouped_bar with one series", () => {
    const cols = ["period", "gmv"]
    const rows = [
      { period: "本期", gmv: 13481 },
      { period: "上期", gmv: 11369 },
    ]
    expect(inferResultShape(cols, rows, "period_compare")).toBe("period_compare")
    expect(chartKindForShape("period_compare", cols, rows)).toBe("grouped_bar")
    const { xKey, yKey } = pickAxes(cols, rows)
    expect(xKey).toBe("period")
    expect(yKey).toBe("gmv")
    const { yKeys } = pickGroupedBarKeys(cols, rows)
    expect(yKeys).toEqual(["gmv"])
    expect(chartValuesFromRows(cols, rows, "period_compare")).toEqual([13481, 11369])
  })
  it("chart values equal same query rows for time trend", () => {
    const cols = ["month", "gmv"]
    const rows = [
      { month: "2018-01", gmv: 10 },
      { month: "2018-02", gmv: 20 },
    ]
    expect(chartValuesFromRows(cols, rows)).toEqual([10, 20])
  })
  it("saved report response: category x-axis and period grouped_bar without duplicate y", () => {
    const cat = savedReportTables.find((t) => t.title === "gmv_by_category")!
    const { xKey, yKey } = pickAxes(cat.columns, cat.rows)
    expect(xKey).toBe("category")
    expect(yKey).toBe("gmv")
    expect(chartKindForShape(cat.result_shape, cat.columns, cat.rows)).toBe("bar")
    expect(chartValuesFromRows(cat.columns, cat.rows, cat.result_shape)).toEqual([
      114, 1003, 63, 12301,
    ])

    const cmp = savedReportTables.find((t) => t.title === "gmv_period_compare")!
    expect(chartKindForShape(cmp.result_shape, cmp.columns, cmp.rows)).toBe("grouped_bar")
    const axes = pickAxes(cmp.columns, cmp.rows)
    expect(axes.xKey).toBe("period")
    expect(axes.yKey).toBe("gmv")
    const grouped = pickGroupedBarKeys(cmp.columns, cmp.rows)
    expect(grouped.yKeys.length).toBe(1)
    expect(grouped.yKeys[0]).toBe("gmv")
  })
})
