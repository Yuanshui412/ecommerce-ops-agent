export type Role = "ops" | "merchant"

export interface AskRequest {
  question: string
  role: Role
  seller_id?: string | null
  session_id?: string | null
  as_of_date?: string | null
}

export interface Finding {
  statement?: string
  metric_id?: string
  value?: unknown
  time_range?: { start?: string; end?: string }
  evidence_ids?: string[]
  [key: string]: unknown
}

export interface Suggestion {
  kind?: string
  text?: string
  ticket_id?: number | null
  ticket_status?: string
  basis_finding_ids?: string[]
  [key: string]: unknown
}

export interface Ticket {
  id: number
  action_type?: string
  status?: string
  basis_summary?: string
  payload?: Record<string, unknown>
  [key: string]: unknown
}

export interface AskResponse {
  status?: string
  route?: string
  answer?: string
  assumptions?: string[]
  scope?: unknown
  intent?: unknown
  session_id?: string
  sql?: string
  columns?: string[]
  rows?: Record<string, unknown>[]
  result_shape?: string
  tables?: Array<Record<string, unknown>>
  trace_id?: string
  analysis_id?: string
  fail_stage?: string
  retries?: number
  findings?: Finding[]
  suggestions?: Suggestion[]
  tickets?: Ticket[]
  query_trace_ids?: string[]
  blocked_ungrounded?: boolean
  clarification?: string
  meta?: unknown
  [key: string]: unknown
}

export interface TicketDecisionRequest {
  decision: "approve" | "reject"
  note?: string | null
  role?: Role | null
  seller_id?: string | null
}

export interface TicketDecisionResponse {
  ticket?: Ticket
  wrote?: boolean
  message?: string
  execution_result?: unknown
  [key: string]: unknown
}

export interface TraceSummary {
  trace_id?: string
  question?: string
  role?: string
  seller_id?: string | null
  status?: string
  fail_stage?: string | null
  retries?: number
  latency_ms?: number
  sql?: string
  validation?: unknown
  result_preview?: unknown
  created_at?: string
  [key: string]: unknown
}

export interface AnalysisSummary {
  analysis_id?: string
  question?: string
  status?: string
  fail_stage?: string | null
  blocked_ungrounded?: boolean
  query_trace_ids?: string[]
  findings?: Finding[]
  suggestions?: Suggestion[]
  created_at?: string
  extra?: unknown
  [key: string]: unknown
}

export interface ThreadTurn {
  id: string
  question: string
  response: AskResponse
  at: string
}
