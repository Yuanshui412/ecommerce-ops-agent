import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it } from "vitest"
import { ResultChart } from "./ResultChart"

/** Excerpt from tests/fixtures/eval_73_Q3_report_rerun_raw.json (no live model). */
const categoryTable = {
  result_shape: "ranking_or_category",
  columns: ["seller_id", "category", "gmv"],
  rows: [
    { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "computers_accessories", gmv: 114 },
    { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "fashion_bags_accessories", gmv: 1003 },
    { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "perfumery", gmv: 63 },
    { seller_id: "6560211a19b47992c3666cc44a7e94c0", category: "watches_gifts", gmv: 12301 },
  ],
}
const periodTable = {
  result_shape: "period_compare",
  columns: ["period", "gmv"],
  rows: [
    { period: "本期", gmv: 13481 },
    { period: "上期", gmv: 11369 },
  ],
}

describe("ResultChart", () => {
  afterEach(() => cleanup())

  it("category chart uses category as x axis", () => {
    render(
      <ResultChart
        columns={categoryTable.columns}
        rows={categoryTable.rows}
        resultShape={categoryTable.result_shape}
      />,
    )
    const chart = screen.getByTestId("result-chart")
    expect(chart.getAttribute("data-chart-kind")).toBe("bar")
    expect(chart.getAttribute("data-x-key")).toBe("category")
  })

  it("single-metric period compare renders grouped_bar with one series", () => {
    render(
      <ResultChart
        columns={periodTable.columns}
        rows={periodTable.rows}
        resultShape={periodTable.result_shape}
      />,
    )
    const chart = screen.getByTestId("result-chart")
    expect(chart.getAttribute("data-chart-kind")).toBe("grouped_bar")
    expect(chart.getAttribute("data-x-key")).toBe("period")
    expect(chart.getAttribute("data-series-count")).toBe("1")
    expect(chart.getAttribute("data-y-keys")).toBe("gmv")
  })

  it("two-metric period compare renders two distinct series", () => {
    render(
      <ResultChart
        columns={["category", "gmv_本期", "gmv_上期"]}
        rows={[
          { category: "电子", gmv_本期: 10, gmv_上期: 8 },
          { category: "家居", gmv_本期: 5, gmv_上期: 7 },
        ]}
        resultShape="period_compare"
      />,
    )
    const chart = screen.getByTestId("result-chart")
    expect(chart.getAttribute("data-chart-kind")).toBe("grouped_bar")
    expect(chart.getAttribute("data-series-count")).toBe("2")
    expect(chart.getAttribute("data-y-keys")).toBe("gmv_本期,gmv_上期")
  })
})
