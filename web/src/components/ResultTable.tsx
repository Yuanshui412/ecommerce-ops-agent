import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { columnLabel, formatDisplayNumber } from "@/lib/labels"

export function ResultTable({
  columns,
  rows,
}: {
  columns?: string[]
  rows?: Record<string, unknown>[]
}) {
  if (!columns?.length) {
    return null
  }
  return (
    <div className="overflow-x-auto rounded-lg border" data-testid="result-table">
      <Table>
        <TableHeader>
          <TableRow>
            {columns.map((c) => (
              <TableHead key={c}>{columnLabel(c)}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(rows || []).map((row, i) => (
            <TableRow key={i}>
              {columns.map((c) => (
                <TableCell key={c}>{formatCell(row[c])}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function formatCell(v: unknown): string {
  if (v == null) return ""
  if (typeof v === "number") return formatDisplayNumber(v)
  if (typeof v === "object") return JSON.stringify(v)
  return String(v)
}
