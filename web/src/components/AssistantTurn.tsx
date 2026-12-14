import { ApprovalCard } from "@/components/ApprovalCard"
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
