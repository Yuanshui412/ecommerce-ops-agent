import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import { ChartContainer } from "@/components/ui/chart"
import {
  chartKindForShape,
  inferResultShape,
  pickAxes,
  pickGroupedBarKeys,
} from "@/lib/chartShape"
import { columnLabel } from "@/lib/labels"

const SERIES_A = "var(--primary)"
const SERIES_B = "var(--chart-3)"
const CHART_FRAME = "min-h-[220px] overflow-hidden rounded-xl border bg-card px-1"

export function ResultChart({
  columns,
  rows,
  resultShape,
}: {
  columns?: string[]
  rows?: Record<string, unknown>[]
  resultShape?: string | null
}) {
  if (!columns?.length || !rows?.length) return null
  const shape = inferResultShape(columns, rows, resultShape)
  const kind = chartKindForShape(shape, columns, rows)
  if (kind === "none") return null

  if (kind === "grouped_bar") {
    const { xKey, yKeys } = pickGroupedBarKeys(columns, rows)
    // Guard: never draw the same metric twice as two identical series.
    // Single metric (e.g. period + gmv): grouped_bar with one series, split by x (本期/上期).
    const uniqueY = [...new Set(yKeys)].filter(Boolean)
    if (uniqueY.length < 2) {
      const yKey = uniqueY[0] || pickAxes(columns, rows).yKey
      const data = rows.map((r) => ({
        ...r,
        [yKey]: toNumber(r[yKey]),
      }))
      return (
        <ChartContainer
          className={CHART_FRAME}
          data-testid="result-chart"
          data-chart-kind="grouped_bar"
          data-x-key={xKey}
          data-y-key={yKey}
          data-y-keys={yKey}
          data-series-count="1"
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
              <XAxis dataKey={xKey} tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} width={48} />
              <Tooltip />
              <Bar dataKey={yKey} fill={SERIES_A} radius={4} name={columnLabel(yKey)} />
            </BarChart>
          </ResponsiveContainer>
        </ChartContainer>
      )
    }
    const [yA, yB] = uniqueY
    const data = rows.map((r) => ({
      ...r,
      [yA]: toNumber(r[yA]),
      [yB]: toNumber(r[yB]),
    }))
    return (
    <ChartContainer
      className={CHART_FRAME}
      data-testid="result-chart"
      data-chart-kind={kind}
      data-x-key={xKey}
      data-y-keys={uniqueY.join(",")}
        data-series-count={String(uniqueY.length)}
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
            <XAxis dataKey={xKey} tickLine={false} axisLine={false} />
            <YAxis tickLine={false} axisLine={false} width={48} />
            <Tooltip />
            <Bar dataKey={yA} fill={SERIES_A} radius={4} name={columnLabel(yA)} />
            <Bar dataKey={yB} fill={SERIES_B} radius={4} name={columnLabel(yB)} />
          </BarChart>
        </ResponsiveContainer>
      </ChartContainer>
    )
  }

  const { xKey, yKey } = pickAxes(columns, rows)
  const data = rows.map((r) => ({
    ...r,
    [yKey]: toNumber(r[yKey]),
  }))

  return (
    <ChartContainer
      className={CHART_FRAME}
      data-testid="result-chart"
      data-chart-kind={kind}
      data-x-key={xKey}
      data-y-key={yKey}
    >
      <ResponsiveContainer width="100%" height="100%">
        {kind === "line" ? (
          <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
            <XAxis dataKey={xKey} tickLine={false} axisLine={false} />
            <YAxis tickLine={false} axisLine={false} width={48} />
            <Tooltip />
            <Line
              type="monotone"
              dataKey={yKey}
              stroke={SERIES_A}
              strokeWidth={2}
              dot={false}
              name={columnLabel(yKey)}
            />
          </LineChart>
        ) : (
          <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
            <XAxis dataKey={xKey} tickLine={false} axisLine={false} />
            <YAxis tickLine={false} axisLine={false} width={48} />
            <Tooltip />
            <Bar dataKey={yKey} fill={SERIES_A} radius={4} name={columnLabel(yKey)} />
          </BarChart>
        )}
      </ResponsiveContainer>
    </ChartContainer>
  )
}

function toNumber(v: unknown): number | null {
  if (typeof v === "number") return v
  if (typeof v === "string" && v.trim() !== "") {
    const n = Number(v.replace(/,/g, ""))
    return Number.isNaN(n) ? null : n
  }
  return null
}
