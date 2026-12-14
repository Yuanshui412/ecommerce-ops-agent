import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { ChevronDownIcon } from "lucide-react"
import type { AnalysisSummary, AskResponse, Ticket, TicketDecisionResponse, TraceSummary } from "@/types/api"

export function DebugPanel({
  response,
  sessionId,
  receipts,
  open,
  onOpenChange,
  onFetchTrace,
  onFetchAnalysis,
  traceSummary,
}: {
  response: AskResponse | null
  sessionId: string
  receipts: Record<number, TicketDecisionResponse>
  open: boolean
  onOpenChange: (open: boolean) => void
  onFetchTrace: (id: string) => Promise<void>
  onFetchAnalysis: (id: string) => Promise<void>
  traceSummary: TraceSummary | AnalysisSummary | null
}) {
  const [traceIdInput, setTraceIdInput] = useState("")
  const [analysisIdInput, setAnalysisIdInput] = useState("")
  const [busy, setBusy] = useState(false)

  const tickets = response?.tickets || []
  const findings = response?.findings || []
  const suggestions = response?.suggestions || []

  async function runTrace() {
    const id = traceIdInput.trim() || response?.trace_id || ""
    if (!id) return
    setBusy(true)
    try {
      await onFetchTrace(id)
    } finally {
      setBusy(false)
    }
  }

  async function runAnalysis() {
    const id = analysisIdInput.trim() || response?.analysis_id || ""
    if (!id) return
    setBusy(true)
    try {
      await onFetchAnalysis(id)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Collapsible open={open} onOpenChange={onOpenChange} data-testid="debug-panel">
      <CollapsibleTrigger className="flex w-full items-center gap-2 py-2 text-sm text-muted-foreground">
        <ChevronDownIcon className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} />
        调试
      </CollapsibleTrigger>
      <CollapsibleContent className="flex flex-col gap-4 pb-4 text-xs">
        {!response ? (
          <p className="text-muted-foreground">暂无本轮数据</p>
        ) : (
          <>
            {response.sql ? (
              <section>
                <p className="mb-1 font-medium">SQL</p>
                <pre className="overflow-x-auto rounded-md bg-muted p-2 font-mono" data-testid="sql">
                  {response.sql}
                </pre>
              </section>
            ) : null}

            {(response.assumptions || []).length ? (
              <section data-testid="assumptions">
                <p className="mb-1 font-medium">口径 / 假设</p>
                <ul className="list-disc pl-4">
                  {(response.assumptions || []).map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </section>
            ) : null}

            <section className="grid gap-1" data-testid="debug-status">
              <Field label="status" value={response.status} />
              <Field label="route" value={response.route} />
              <Field label="fail_stage" value={response.fail_stage} />
              <Field label="retries" value={response.retries} />
              <Field label="blocked_ungrounded" value={response.blocked_ungrounded} />
              <Field label="trace_id" value={response.trace_id} />
              <Field label="analysis_id" value={response.analysis_id} />
              <Field
                label="query_trace_ids"
                value={(response.query_trace_ids || []).join(", ") || undefined}
              />
              <Field label="session_id" value={sessionId} />
            </section>

            {findings.length ? (
              <section data-testid="debug-findings">
                <p className="mb-1 font-medium">findings 内部字段</p>
                {findings.map((f, i) => (
                  <pre key={i} className="mb-2 overflow-x-auto rounded-md bg-muted p-2 font-mono">
                    {JSON.stringify(
                      {
                        metric_id: f.metric_id,
                        value: f.value,
                        time_range: f.time_range,
                        evidence_ids: f.evidence_ids,
                      },
                      null,
                      2,
                    )}
                  </pre>
                ))}
              </section>
            ) : null}

            {suggestions.length ? (
              <section data-testid="debug-suggestions">
                <p className="mb-1 font-medium">建议内部字段</p>
                {suggestions.map((s, i) => (
                  <pre key={i} className="mb-2 overflow-x-auto rounded-md bg-muted p-2 font-mono">
                    {JSON.stringify(
                      {
                        kind: s.kind,
                        basis_finding_ids: s.basis_finding_ids,
                        ticket_id: s.ticket_id,
                        ticket_status: s.ticket_status,
                      },
                      null,
                      2,
                    )}
                  </pre>
                ))}
              </section>
            ) : null}

            {tickets.length ? (
              <section data-testid="debug-tickets">
                <p className="mb-1 font-medium">审批原始 JSON</p>
                {tickets.map((t: Ticket) => (
                  <div key={t.id} className="mb-2 space-y-2">
                    <pre className="overflow-x-auto rounded-md bg-muted p-2 font-mono">
                      {JSON.stringify(t.payload || {}, null, 2)}
                    </pre>
                    {receipts[t.id] ? (
                      <pre className="overflow-x-auto rounded-md bg-muted p-2 font-mono">
                        {JSON.stringify(receipts[t.id], null, 2)}
                      </pre>
                    ) : null}
                  </div>
                ))}
              </section>
            ) : null}

            <section className="flex flex-col gap-2" data-testid="debug-trace-lookup">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="debug_trace_id">trace_id</Label>
                <div className="flex gap-2">
                  <Input
                    id="debug_trace_id"
                    value={traceIdInput}
                    placeholder={response.trace_id || ""}
                    disabled={busy}
                    onChange={(e) => setTraceIdInput(e.target.value)}
                  />
                  <Button size="sm" variant="secondary" disabled={busy} onClick={() => void runTrace()}>
                    查问数
                  </Button>
                </div>
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="debug_analysis_id">analysis_id</Label>
                <div className="flex gap-2">
                  <Input
                    id="debug_analysis_id"
                    value={analysisIdInput}
                    placeholder={response.analysis_id || ""}
                    disabled={busy}
                    onChange={(e) => setAnalysisIdInput(e.target.value)}
                  />
                  <Button size="sm" variant="secondary" disabled={busy} onClick={() => void runAnalysis()}>
                    查分析
                  </Button>
                </div>
              </div>
              {traceSummary ? (
                <pre
                  className="overflow-x-auto rounded-md bg-muted p-2 font-mono"
                  data-testid="trace-summary"
                >
                  {JSON.stringify(traceSummary, null, 2)}
                </pre>
              ) : null}
            </section>
          </>
        )}
      </CollapsibleContent>
    </Collapsible>
  )
}

function Field({ label, value }: { label: string; value: unknown }) {
  if (value == null || value === "") return null
  return (
    <p>
      <span className="text-muted-foreground">{label}=</span>
      {String(value)}
    </p>
  )
}
