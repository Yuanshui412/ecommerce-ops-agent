import { useEffect, useMemo, useState } from "react"
import { toast } from "sonner"
import { Composer } from "@/components/Composer"
import { DetailPanel } from "@/components/DetailPanel"
import { LeftRail } from "@/components/LeftRail"
import { MessageThread } from "@/components/MessageThread"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"
import { getAnalysis, getTrace, postAsk, postTicketDecision } from "@/lib/api"
import { createSessionId, shouldRotateSession } from "@/lib/session"
import type {
  AnalysisSummary,
  Role,
  ThreadTurn,
  TicketDecisionResponse,
  TraceSummary,
} from "@/types/api"
import { MenuIcon, PanelRightIcon } from "lucide-react"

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
  const [composerError, setComposerError] = useState<string | null>(null)
  const [turns, setTurns] = useState<ThreadTurn[]>([])
  const [receipts, setReceipts] = useState<Record<number, TicketDecisionResponse>>({})
  const [rightOpen, setRightOpen] = useState(false)
  const [debugOpen, setDebugOpen] = useState(false)
  const [selectedTurnId, setSelectedTurnId] = useState<string | null>(null)
  const [leftSheetOpen, setLeftSheetOpen] = useState(false)
  const [rightSheetOpen, setRightSheetOpen] = useState(false)
  const [traceSummary, setTraceSummary] = useState<TraceSummary | AnalysisSummary | null>(null)

  const normalizedSeller = useMemo(() => sellerId.trim() || null, [sellerId])

  const selectedTurn = useMemo(() => {
    if (!turns.length) return null
    if (selectedTurnId) {
      return turns.find((t) => t.id === selectedTurnId) || turns[turns.length - 1]
    }
    return turns[turns.length - 1]
  }, [turns, selectedTurnId])

  useEffect(() => {
    if (!turns.length) {
      setSelectedTurnId(null)
      return
    }
    if (!selectedTurnId || !turns.some((t) => t.id === selectedTurnId)) {
      setSelectedTurnId(turns[turns.length - 1].id)
    }
  }, [turns, selectedTurnId])

  function clearConversation() {
    setTurns([])
    setReceipts({})
    setSelectedTurnId(null)
    setTraceSummary(null)
    setDebugOpen(false)
  }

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
      clearConversation()
    }
    setPrevScope({ role, seller: normalizedSeller })
    return next
  }

  function openRightDesktop() {
    setRightOpen(true)
    setDebugOpen(false)
  }

  function toggleRightDesktop() {
    if (rightOpen) {
      setRightOpen(false)
      setDebugOpen(false)
    } else {
      openRightDesktop()
    }
  }

  function openRightMobile() {
    setRightSheetOpen(true)
    setDebugOpen(false)
  }

  async function handleAsk(raw?: string) {
    const q = (raw ?? question).trim()
    if (!q) return
    if (role === "merchant" && !sellerId.trim()) {
      setQuestion(q)
      setComposerError("商家角色必须填写卖家 ID")
      toast.error("商家角色必须填写卖家 ID")
      return
    }
    setComposerError(null)
    const sid = ensureSession()
    setBusy(true)
    try {
      const response = await postAsk({
        question: q,
        role,
        seller_id: normalizedSeller,
        as_of_date: asOfDate.trim() || null,
        session_id: sid,
      })
      const turnId = createSessionId()
      setTurns((prev) => [
        ...prev,
        {
          id: turnId,
          question: q,
          response,
          at: new Date().toISOString(),
        },
      ])
      setSelectedTurnId(turnId)
      setQuestion("")
      // Do not auto-open right rail or debug
    } catch (err) {
      const msg = String(err)
      setComposerError(msg)
      if (raw) setQuestion(q)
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
    const body = {
      decision: args.decision,
      note: args.note,
      role: args.role,
      seller_id: args.seller_id,
    }
    const data = await postTicketDecision(args.ticketId, body)
    setReceipts((prev) => ({ ...prev, [args.ticketId]: data }))
    toast.success(data.message || (data.wrote ? "已写入本地商家库" : "已拒绝，未写库"))
  }

  async function fetchTrace(id: string) {
    const data = await getTrace(id)
    setTraceSummary(data)
  }

  async function fetchAnalysis(id: string) {
    const data = await getAnalysis(id)
    setTraceSummary(data)
  }

  const leftControls = (
    <LeftRail
      role={role}
      sellerId={sellerId}
      asOfDate={asOfDate}
      disabled={busy}
      onRoleChange={setRole}
      onSellerIdChange={setSellerId}
      onAsOfDateChange={setAsOfDate}
    />
  )

  const detail = (
    <DetailPanel
      turn={selectedTurn}
      sessionId={sessionId}
      receipts={receipts}
      debugOpen={debugOpen}
      onDebugOpenChange={setDebugOpen}
      onClose={() => {
        setRightOpen(false)
        setRightSheetOpen(false)
        setDebugOpen(false)
      }}
      onFetchTrace={fetchTrace}
      onFetchAnalysis={fetchAnalysis}
      traceSummary={traceSummary}
    />
  )

  const headerTitle =
    busy && question.trim() ? question.trim() : (turns[turns.length - 1]?.question ?? "新对话")
  const scopeLabel =
    role === "merchant" ? normalizedSeller || "未填卖家" : normalizedSeller || "全平台"

  return (
    <div className="flex h-svh w-full overflow-hidden bg-background">
      <div className="hidden md:flex">{leftControls}</div>

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 px-3">
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label="打开角色与范围"
            onClick={() => setLeftSheetOpen(true)}
          >
            <MenuIcon />
          </Button>
          <p className="min-w-0 flex-1 truncate text-sm font-medium">{headerTitle}</p>
          <Badge variant="secondary">{role === "merchant" ? "商家" : "运营"}</Badge>
          <span className="hidden max-w-36 truncate text-xs text-muted-foreground md:inline">{scopeLabel}</span>
          <Button
            variant="ghost"
            size="icon"
            className="hidden md:inline-flex"
            aria-label={rightOpen ? "收起详情" : "展开详情"}
            data-testid="toggle-right"
            onClick={toggleRightDesktop}
          >
            <PanelRightIcon />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label="展开详情"
            data-testid="toggle-right-mobile"
            onClick={openRightMobile}
          >
            <PanelRightIcon />
          </Button>
        </header>
        <Separator />

        <MessageThread
          turns={turns}
          role={role}
          sellerId={sellerId}
          receipts={receipts}
          selectedTurnId={selectedTurnId}
          pending={busy}
          onSelectTurn={setSelectedTurnId}
          onDecide={handleDecide}
          onPrompt={(text) => void handleAsk(text)}
        />

        <Composer
          value={question}
          disabled={busy}
          error={composerError}
          onChange={setQuestion}
          onSubmit={() => void handleAsk()}
        />
      </main>

      {rightOpen ? <div className="hidden md:flex">{detail}</div> : null}

      <Sheet open={leftSheetOpen} onOpenChange={setLeftSheetOpen}>
        <SheetContent side="left" className="w-72 p-0">
          <SheetTitle className="sr-only">角色与范围</SheetTitle>
          {leftControls}
        </SheetContent>
      </Sheet>

      <Sheet open={rightSheetOpen} onOpenChange={setRightSheetOpen}>
        <SheetContent side="right" className="w-full max-w-sm p-0 sm:max-w-sm">
          <SheetTitle className="sr-only">详情</SheetTitle>
          {detail}
        </SheetContent>
      </Sheet>
    </div>
  )
}
