import { useState, type ComponentProps } from "react"
import { ApprovalCard } from "@/components/ApprovalCard"
import { ResultChart } from "@/components/ResultChart"
import { ResultTable } from "@/components/ResultTable"
import { isScalarResult, ScalarResult } from "@/components/ScalarResult"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { cn } from "@/lib/utils"
import type { Role, ThreadTurn, TicketDecisionResponse } from "@/types/api"
import { ChevronDownIcon } from "lucide-react"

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
      className={cn("flex items-start gap-3 rounded-xl", selected && "bg-muted/60 px-2 py-2")}
      data-testid="assistant-turn"
      data-turn-id={turn.id}
      onClick={onSelect}
      role="presentation"
    >
      <Avatar size="sm">
        <AvatarFallback>营</AvatarFallback>
      </Avatar>
      <div className="flex min-w-0 flex-1 flex-col gap-3 pt-0.5">
        {response.columns?.length ? (
          <ScalarResult columns={response.columns} rows={response.rows} />
        ) : null}
        {answer ? (
          <AnswerText answer={answer} hasScalar={isScalarResult(response.columns, response.rows)} />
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
                <ScalarResult
                  columns={t.columns as string[] | undefined}
                  rows={t.rows as Record<string, unknown>[] | undefined}
                />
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
          <ul className="flex list-disc flex-col gap-1.5 pl-4" data-testid="findings">
            {findings.map((f, i) => (
              <li key={i} className="text-sm leading-6">
                {f.statement || ""}
              </li>
            ))}
          </ul>
        ) : null}

        {suggestions.length ? (
          <ul className="flex list-disc flex-col gap-1.5 pl-4" data-testid="suggestions">
            {suggestions.map((s, i) => (
              <li key={i} className="text-sm leading-6">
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
    </div>
  )
}

function AnswerText({ answer, hasScalar }: { answer: string; hasScalar: boolean }) {
  const lines = answer.split("\n")
  const methodology = lines.length > 2 && (answer.includes("口径") || answer.includes("假设"))
  const timeLine = lines.find((line) => line.trim().startsWith("时间范围："))?.trim()

  if (!methodology) {
    const breakAt = answer.indexOf("\n")
    const lead = breakAt === -1 ? answer : answer.slice(0, breakAt)
    const rest = breakAt === -1 ? "" : answer.slice(breakAt + 1).trim()
    return (
      <div className="flex flex-col gap-2" data-testid="answer-text">
        <p className="text-sm leading-6">{lead}</p>
        {rest ? <p className="text-sm leading-6 whitespace-pre-wrap text-muted-foreground">{rest}</p> : null}
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2" data-testid="answer-text">
      {hasScalar ? null : <p className="text-sm leading-6">{lines[0]}</p>}
      {timeLine ? <p className="text-sm leading-6 text-muted-foreground">{timeLine}</p> : null}
      <Methodology answer={answer} />
    </div>
  )
}

function Methodology({ answer }: { answer: string }) {
  const [open, setOpen] = useState(false)
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger className="flex items-center gap-1.5 text-sm text-muted-foreground">
        <ChevronDownIcon className={cn("size-3.5 transition-transform", open && "rotate-180")} />
        口径与范围
      </CollapsibleTrigger>
      <CollapsibleContent>
        <p className="pt-2 text-sm leading-6 whitespace-pre-wrap text-muted-foreground">{answer}</p>
      </CollapsibleContent>
    </Collapsible>
  )
}
