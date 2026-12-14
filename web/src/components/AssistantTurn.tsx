import { ApprovalCard } from "@/components/ApprovalCard"
import { ResultChart } from "@/components/ResultChart"
import { ResultTable } from "@/components/ResultTable"
import type { Role, ThreadTurn, TicketDecisionResponse } from "@/types/api"
import type { ComponentProps } from "react"

export function AssistantTurn({
  turn,
  role,
  sellerId,
  receipts,
  selected,
  onSelect,
  onDecide,
}: {
  turn: ThreadTurn
  role: Role
  sellerId: string
  receipts: Record<number, TicketDecisionResponse>
  selected?: boolean
  onSelect?: () => void
  onDecide: ComponentProps<typeof ApprovalCard>["onDecide"]
}) {
  const response = turn.response
  const answer = response.answer || response.clarification || ""
  const findings = response.findings || []
  const suggestions = response.suggestions || []
  const tickets = response.tickets || []

  return (
    <div
      className={`flex max-w-[90%] flex-col gap-3 rounded-2xl px-1 py-1 ${selected ? "ring-1 ring-border" : ""}`}
      data-testid="assistant-turn"
      data-turn-id={turn.id}
      onClick={onSelect}
      role="presentation"
    >
      {answer ? (
        <div className="whitespace-pre-wrap text-sm leading-relaxed" data-testid="answer-text">
          {answer}
        </div>
      ) : null}

      {response.columns?.length ? (
        <div className="flex flex-col gap-3" data-testid="query-visuals">
          <ResultTable columns={response.columns} rows={response.rows} />
          <ResultChart
            columns={response.columns}
            rows={response.rows}
            resultShape={typeof response.result_shape === "string" ? response.result_shape : null}
          />
        </div>
      ) : null}

      {Array.isArray(response.tables)
        ? (response.tables as Array<Record<string, unknown>>).map((t, i) => (
            <div key={i} className="flex flex-col gap-3" data-testid="report-table">
              <ResultTable
                columns={t.columns as string[] | undefined}
                rows={t.rows as Record<string, unknown>[] | undefined}
              />
              <ResultChart
                columns={t.columns as string[] | undefined}
                rows={t.rows as Record<string, unknown>[] | undefined}
                resultShape={typeof t.result_shape === "string" ? t.result_shape : null}
              />
            </div>
          ))
        : null}

      {findings.length ? (
        <ul className="flex flex-col gap-1.5" data-testid="findings">
          {findings.map((f, i) => (
            <li key={i} className="text-sm leading-relaxed">
              {f.statement || ""}
            </li>
          ))}
        </ul>
      ) : null}

      {suggestions.length ? (
        <ul className="flex flex-col gap-1.5" data-testid="suggestions">
          {suggestions.map((s, i) => (
            <li key={i} className="text-sm leading-relaxed">
              {s.text || ""}
            </li>
          ))}
        </ul>
      ) : null}

      {tickets.length ? (
        <div className="flex flex-col gap-2" data-testid="tickets" onClick={(e) => e.stopPropagation()}>
          {tickets.map((t) => (
            <ApprovalCard
              key={t.id}
              ticket={receipts[t.id]?.ticket ? { ...t, ...receipts[t.id].ticket } : t}
              role={role}
              sellerId={sellerId}
              receipt={receipts[t.id]}
              onDecide={onDecide}
            />
          ))}
        </div>
      ) : null}
    </div>
  )
}
