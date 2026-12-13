import type {
  AnalysisSummary,
  AskRequest,
  AskResponse,
  TicketDecisionRequest,
  TicketDecisionResponse,
  TraceSummary,
} from "@/types/api"

async function readError(res: Response): Promise<string> {
  try {
    const data = await res.json()
    if (typeof data?.detail === "string") return data.detail
    if (data?.detail != null) return JSON.stringify(data.detail)
    return JSON.stringify(data)
  } catch {
    return res.statusText || `HTTP ${res.status}`
  }
}

export async function postAsk(body: AskRequest): Promise<AskResponse> {
  const res = await fetch("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(await readError(res))
  return (await res.json()) as AskResponse
}

export async function postTicketDecision(
  ticketId: number,
  body: TicketDecisionRequest,
): Promise<TicketDecisionResponse> {
  const res = await fetch(`/tickets/${encodeURIComponent(String(ticketId))}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(await readError(res))
  return (await res.json()) as TicketDecisionResponse
}

export async function getTrace(traceId: string): Promise<TraceSummary> {
  const res = await fetch(`/traces/${encodeURIComponent(traceId)}`)
  if (!res.ok) throw new Error(await readError(res))
  return (await res.json()) as TraceSummary
}

export async function getAnalysis(analysisId: string): Promise<AnalysisSummary> {
  const res = await fetch(`/analyses/${encodeURIComponent(analysisId)}`)
  if (!res.ok) throw new Error(await readError(res))
  return (await res.json()) as AnalysisSummary
}
