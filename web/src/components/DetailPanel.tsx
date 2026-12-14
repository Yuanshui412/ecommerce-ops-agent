import { DebugPanel } from "@/components/DebugPanel"
import { ResultChart } from "@/components/ResultChart"
import { ResultTable } from "@/components/ResultTable"
import { ScalarResult } from "@/components/ScalarResult"
import { actionTypeLabel, readablePayloadEntries } from "@/lib/labels"
import type { AnalysisSummary, ThreadTurn, TicketDecisionResponse, TraceSummary } from "@/types/api"
import { XIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"

export function DetailPanel({
  turn,
  sessionId,
  receipts,
  debugOpen,
  onDebugOpenChange,
  onClose,
  onFetchTrace,
  onFetchAnalysis,
  traceSummary,
}: {
  turn: ThreadTurn | null
  sessionId: string
  receipts: Record<number, TicketDecisionResponse>
  debugOpen: boolean
  onDebugOpenChange: (open: boolean) => void
  onClose?: () => void
  onFetchTrace: (id: string) => Promise<void>
  onFetchAnalysis: (id: string) => Promise<void>
  traceSummary: TraceSummary | AnalysisSummary | null
}) {
  const response = turn?.response
  const tickets = response?.tickets || []
  const hasTable = Boolean(response?.columns?.length)

  return (
    <aside
      className="flex h-full w-80 shrink-0 flex-col border-l bg-background"
      data-testid="detail-panel"
    >
      <div className="flex items-center justify-between border-b px-3 py-2">
        <span className="text-sm font-medium">详情</span>
        {onClose ? (
          <Button variant="ghost" size="icon-sm" aria-label="收起详情" onClick={onClose}>
            <XIcon className="size-4" />
          </Button>
        ) : null}
      </div>
      <ScrollArea className="flex-1">
        <div className="flex flex-col gap-4 p-3">
          {!turn ? (
            <p className="text-sm text-muted-foreground">选择一轮对话查看详情</p>
          ) : (
            <>
              {hasTable ? (
                <section className="flex flex-col gap-3">
                  <ScalarResult columns={response?.columns} rows={response?.rows} />
                  <ResultTable columns={response?.columns} rows={response?.rows} />
                  <ResultChart
                    columns={response?.columns}
                    rows={response?.rows}
                    resultShape={
                      typeof response?.result_shape === "string" ? response.result_shape : null
                    }
                  />
                </section>
              ) : null}

              {tickets.length ? (
                <section className="flex flex-col gap-3" data-testid="detail-tickets">
                  {tickets.map((t) => {
                    const entries = readablePayloadEntries(t.payload)
                    return (
                      <div key={t.id} className="rounded-lg border p-3 text-sm">
                        <p className="font-medium">{actionTypeLabel(t.action_type)}</p>
                        {entries.length ? (
                          <dl className="mt-2 grid gap-1">
                            {entries.map(([k, v]) => (
                              <div key={k} className="grid grid-cols-[auto_1fr] gap-x-2">
                                <dt className="text-muted-foreground">{k}</dt>
                                <dd className="break-all">{v}</dd>
                              </div>
                            ))}
                          </dl>
                        ) : null}
                      </div>
                    )
                  })}
                </section>
              ) : null}

              <DebugPanel
                response={response || null}
                sessionId={sessionId}
                receipts={receipts}
                open={debugOpen}
                onOpenChange={onDebugOpenChange}
                onFetchTrace={onFetchTrace}
                onFetchAnalysis={onFetchAnalysis}
                traceSummary={traceSummary}
              />
            </>
          )}
        </div>
      </ScrollArea>
    </aside>
  )
}
