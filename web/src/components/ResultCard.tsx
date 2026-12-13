import type { ComponentProps } from "react"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import { Separator } from "@/components/ui/separator"
import { ApprovalCard } from "@/components/ApprovalCard"
import { ResultTable } from "@/components/ResultTable"
import type { AskResponse, Role, TicketDecisionResponse } from "@/types/api"
import { ChevronDownIcon } from "lucide-react"

type DecideFn = ComponentProps<typeof ApprovalCard>["onDecide"]

export function ResultCard({
  response,
  role,
  sellerId,
  receipts,
  onDecide,
}: {
  response: AskResponse
  role: Role
  sellerId: string
  receipts: Record<number, TicketDecisionResponse>
  onDecide: DecideFn
}) {
  const assumptions = response.assumptions || []
  const findings = response.findings || []
  const suggestions = response.suggestions || []
  const tickets = response.tickets || []

  return (
    <Card data-testid="result-card">
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle className="text-base">回答</CardTitle>
          {response.status ? <Badge variant="secondary">{response.status}</Badge> : null}
          {response.route ? <Badge variant="outline">{response.route}</Badge> : null}
        </div>
        <CardDescription className="whitespace-pre-wrap text-foreground">
          {response.answer || response.clarification || "(无回答文本)"}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-medium">口径 / 假设</h3>
          {assumptions.length ? (
            <ul className="list-disc pl-5 text-sm text-muted-foreground">
              {assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">无</p>
          )}
        </section>

        {findings.length ? (
          <section className="flex flex-col gap-2" data-testid="findings">
            <h3 className="text-sm font-medium">分析结论 findings</h3>
            <div className="flex flex-col gap-2">
              {findings.map((f, i) => (
                <div key={i} className="rounded-lg border-l-4 border-primary bg-muted/40 px-3 py-2 text-sm">
                  <p>{f.statement || JSON.stringify(f)}</p>
                  <p className="text-xs text-muted-foreground">
                    metric_id={String(f.metric_id || "")} value={String(f.value ?? "")} 时间=
                    {f.time_range?.start || ""}~{f.time_range?.end || ""}
                  </p>
                </div>
              ))}
            </div>
          </section>
        ) : null}

        {suggestions.length ? (
          <section className="flex flex-col gap-2" data-testid="suggestions">
            <h3 className="text-sm font-medium">建议 suggestions</h3>
            <ul className="flex flex-col gap-2">
              {suggestions.map((s, i) => (
                <li key={i} className="rounded-lg border px-3 py-2 text-sm">
                  <span className="font-medium">{s.kind || "suggestion"}</span> {s.text || ""}
                  <div className="text-xs text-muted-foreground">
                    依据 findings: {JSON.stringify(s.basis_finding_ids || [])}
                    {s.kind === "executable"
                      ? ` · ticket_id=${s.ticket_id ?? "(未持久化)"} · status=${s.ticket_status || "pending_approval"}`
                      : ""}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        {tickets.length ? (
          <section className="flex flex-col gap-3" data-testid="tickets">
            <h3 className="text-sm font-medium">审批卡片</h3>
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
          </section>
        ) : null}

        <Separator />

        <Collapsible defaultOpen={Boolean(response.sql)}>
          <CollapsibleTrigger className="flex items-center gap-2 text-sm font-medium">
            <ChevronDownIcon className="size-4" />
            SQL
          </CollapsibleTrigger>
          <CollapsibleContent>
            <pre className="mt-2 overflow-x-auto rounded-lg bg-zinc-950 p-3 text-xs text-zinc-100" data-testid="sql">
              {response.sql || "(分析路径可能有多条 SQL，见 query_trace_ids)"}
            </pre>
          </CollapsibleContent>
        </Collapsible>

        <Collapsible defaultOpen={Boolean(response.columns?.length)}>
          <CollapsibleTrigger className="flex items-center gap-2 text-sm font-medium">
            <ChevronDownIcon className="size-4" />
            结果表
          </CollapsibleTrigger>
          <CollapsibleContent className="mt-2" data-testid="result-table">
            <ResultTable columns={response.columns} rows={response.rows} />
          </CollapsibleContent>
        </Collapsible>

        <p className="text-xs text-muted-foreground">
          trace_id: <code>{response.trace_id || "(无)"}</code> · analysis_id:{" "}
          <code>{response.analysis_id || "(无)"}</code>
        </p>
      </CardContent>
    </Card>
  )
}
