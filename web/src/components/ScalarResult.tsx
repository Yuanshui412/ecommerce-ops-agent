import { columnLabel, formatDisplayNumber } from "@/lib/labels"

export function isScalarResult(columns?: string[], rows?: Record<string, unknown>[]): boolean {
  if (!columns || columns.length !== 1 || !rows || rows.length !== 1) return false
  const raw = rows[0]?.[columns[0]]
  return typeof raw === "number" && Number.isFinite(raw)
}

export function ScalarResult({
  columns,
  rows,
}: {
  columns?: string[]
  rows?: Record<string, unknown>[]
}) {
  if (!isScalarResult(columns, rows) || !columns || !rows) return null
  const key = columns[0]
  const n = rows[0]?.[key]
  if (typeof n !== "number") return null
  return (
    <div className="flex flex-col gap-1" data-testid="scalar-result">
      <p className="text-xs text-muted-foreground">{columnLabel(key)}</p>
      <p className="text-3xl font-semibold tracking-tight tabular-nums">{formatDisplayNumber(n)}</p>
    </div>
  )
}
