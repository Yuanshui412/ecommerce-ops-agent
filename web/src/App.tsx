import { useMemo, useState } from "react"
import { toast } from "sonner"
import { Composer } from "@/components/Composer"
import { ContextBar } from "@/components/ContextBar"
import { MessageThread } from "@/components/MessageThread"
import { TracePanel } from "@/components/TracePanel"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { getAnalysis, getTrace, postAsk, postTicketDecision } from "@/lib/api"
import { createSessionId, shouldRotateSession } from "@/lib/session"
import type {
  AnalysisSummary,
  Role,
  ThreadTurn,
  TicketDecisionResponse,
  TraceSummary,
} from "@/types/api"

export default function App() {
  const [role, setRole] = useState<Role>("ops")
  const [sellerId, setSellerId] = useState("")
  const [asOfDate, setAsOfDate] = useState("")
  const [sessionId, setSessionId] = useState(() => createSessionId())
  const [prevScope, setPrevScope] = useState<{ role: Role | null; seller: string | null }>({
    role: null,
    seller: null,
  })
  const [question, setQuestion] = useState("")
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState("就绪")
  const [turns, setTurns] = useState<ThreadTurn[]>([])
  const [receipts, setReceipts] = useState<Record<number, TicketDecisionResponse>>({})
  const [lastTraceId, setLastTraceId] = useState<string | null>(null)
  const [lastAnalysisId, setLastAnalysisId] = useState<string | null>(null)
  const [traceIdInput, setTraceIdInput] = useState("")
  const [analysisIdInput, setAnalysisIdInput] = useState("")
  const [traceOpen, setTraceOpen] = useState(false)
  const [traceTitle, setTraceTitle] = useState("追踪摘要")
  const [traceData, setTraceData] = useState<TraceSummary | AnalysisSummary | null>(null)

  const normalizedSeller = useMemo(() => sellerId.trim() || null, [sellerId])

  function ensureSession(): string {
    const rotate = shouldRotateSession({
      prevRole: prevScope.role,
      prevSeller: prevScope.seller,
      role,
      seller: normalizedSeller,
    })
    let next = sessionId
    if (rotate) {
      next = createSessionId()
      setSessionId(next)
      setTurns([])
      setReceipts({})
      setLastTraceId(null)
      setLastAnalysisId(null)
    }
    setPrevScope({ role, seller: normalizedSeller })
    return next
  }

  async function handleAsk() {
    const q = question.trim()
    if (!q) return
    if (role === "merchant" && !sellerId.trim()) {
      setStatus("商家角色必须填写卖家 ID")
      toast.error("商家角色必须填写卖家 ID")
      return
    }
    const sid = ensureSession()
    setBusy(true)
    setStatus("请求中…")
    try {
      const response = await postAsk({
        question: q,
        role,
        seller_id: normalizedSeller,
        as_of_date: asOfDate.trim() || null,
        session_id: sid,
      })
      // session_id owned by client; do not overwrite from response
      setLastTraceId(response.trace_id || null)
      setLastAnalysisId(response.analysis_id || null)
      setTurns((prev) => [
        ...prev,
        {
          id: createSessionId(),
          question: q,
          response,
          at: new Date().toISOString(),
        },
      ])
      setQuestion("")
      setStatus(
        `status=${response.status || ""} route=${response.route || ""} session=${response.session_id || sid}`,
      )
    } catch (err) {
      const msg = String(err)
      setStatus(msg)
      toast.error(msg)
    } finally {
      setBusy(false)
    }
  }

  async function handleDecide(args: {
    ticketId: number
    decision: "approve" | "reject"
    note: string | null
    role: Role
    seller_id: string | null
  }) {
    setStatus("提交审批决定…")
    const body = {
      decision: args.decision,
      note: args.note,
      role: args.role,
      seller_id: args.seller_id,
    }
    const data = await postTicketDecision(args.ticketId, body)
    setReceipts((prev) => ({ ...prev, [args.ticketId]: data }))
    setStatus(data.message || `decision=${args.decision}`)
    toast.success(data.message || (data.wrote ? "已写入本地商家库" : "已拒绝，未写库"))
  }

  async function openTrace() {
    const id = traceIdInput.trim() || lastTraceId
    if (!id) {
      toast.message("暂无 trace_id，可先提问，或输入 trace_id")
      return
    }
    try {
      const data = await getTrace(id)
      setTraceTitle(`问数追踪 ${id}`)
      setTraceData(data)
      setTraceOpen(true)
      setStatus(`已加载追踪 ${id}`)
    } catch (err) {
      toast.error(String(err))
      setStatus(String(err))
    }
  }

  async function openAnalysis() {
    const id = analysisIdInput.trim() || lastAnalysisId
    if (!id) {
      toast.message("暂无 analysis_id，可先提问，或输入 analysis_id")
      return
    }
    try {
      const data = await getAnalysis(id)
      setTraceTitle(`分析追踪 ${id}`)
      setTraceData(data)
      setTraceOpen(true)
      setStatus(`已加载分析 ${id}`)
    } catch (err) {
      toast.error(String(err))
      setStatus(String(err))
    }
  }

  return (
    <div className="mx-auto flex min-h-svh w-full max-w-5xl flex-col gap-4 p-4 md:p-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-xl font-semibold tracking-tight">电商经营问数 / 分析 Agent</h1>
        <p className="text-sm text-muted-foreground">
          独立 shadcn 前端，经现有 HTTP 接口调用后端。同一浏览会话保持 session_id 支持多轮追问；切换角色或卖家会更换
          session。数据为 Olist 公开数据集；可执行建议须人工批准后才写入本地商家库；拒绝不写库；写入不会同步任何电商平台。
        </p>
      </header>

      <ContextBar
        role={role}
        sellerId={sellerId}
        asOfDate={asOfDate}
        sessionId={sessionId}
        disabled={busy}
        onRoleChange={setRole}
        onSellerIdChange={setSellerId}
        onAsOfDateChange={setAsOfDate}
      />

      <div className="flex flex-wrap items-end gap-2">
        <div className="flex min-w-48 flex-col gap-1.5">
          <Label htmlFor="trace_id_input">trace_id（可选）</Label>
          <Input
            id="trace_id_input"
            value={traceIdInput}
            placeholder="留空则查看最近一次"
            disabled={busy}
            onChange={(e) => setTraceIdInput(e.target.value)}
          />
        </div>
        <Button variant="secondary" disabled={busy} onClick={() => void openTrace()}>
          查看问数追踪
        </Button>
        <div className="flex min-w-48 flex-col gap-1.5">
          <Label htmlFor="analysis_id_input">analysis_id（可选）</Label>
          <Input
            id="analysis_id_input"
            value={analysisIdInput}
            placeholder="留空则查看最近一次"
            disabled={busy}
            onChange={(e) => setAnalysisIdInput(e.target.value)}
          />
        </div>
        <Button variant="secondary" disabled={busy} onClick={() => void openAnalysis()}>
          查看分析追踪
        </Button>
        <p className="self-center text-sm text-muted-foreground" data-testid="status">
          {status}
        </p>
      </div>

      <MessageThread
        turns={turns}
        role={role}
        sellerId={sellerId}
        receipts={receipts}
        onDecide={handleDecide}
      />

      <div className="sticky bottom-0 mt-auto bg-background/95 py-2 backdrop-blur">
        <Composer value={question} disabled={busy} onChange={setQuestion} onSubmit={() => void handleAsk()} />
      </div>

      <TracePanel
        open={traceOpen}
        onOpenChange={setTraceOpen}
        title={traceTitle}
        description="来自 GET /traces/{id} 或 GET /analyses/{id} 的摘要字段"
        data={traceData}
      />
    </div>
  )
}
