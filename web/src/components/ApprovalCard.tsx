import { useState } from "react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import type { Role, Ticket, TicketDecisionResponse } from "@/types/api"

export interface ApprovalCardProps {
  ticket: Ticket
  role: Role
  sellerId: string
  disabled?: boolean
  receipt?: TicketDecisionResponse
  onDecide: (args: {
    ticketId: number
    decision: "approve" | "reject"
    note: string | null
    role: Role
    seller_id: string | null
  }) => Promise<void>
}

export function ApprovalCard({
  ticket,
  role,
  sellerId,
  disabled,
  receipt,
  onDecide,
}: ApprovalCardProps) {
  const [note, setNote] = useState("")
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const status = receipt?.ticket?.status || ticket.status || "pending_approval"
  const pending = status === "pending_approval"

  async function run(decision: "approve" | "reject") {
    setBusy(true)
    try {
      await onDecide({
        ticketId: ticket.id,
        decision,
        note: note.trim() || null,
        role,
        seller_id: sellerId.trim() || null,
      })
    } finally {
      setBusy(false)
      setConfirmOpen(false)
    }
  }

  return (
    <Card className="border-amber-200 bg-amber-50/40 dark:border-amber-900 dark:bg-amber-950/20">
      <CardHeader>
        <CardTitle className="text-base">
          执行单 #{ticket.id} · {ticket.action_type || "(未知动作)"}
        </CardTitle>
        <CardDescription className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">{status}</Badge>
          <span>{ticket.basis_summary || "无依据摘要"}</span>
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <pre className="overflow-x-auto rounded-lg bg-zinc-950 p-3 text-xs text-zinc-100">
          {JSON.stringify(ticket.payload || {}, null, 2)}
        </pre>
        {pending ? (
          <Input
            value={note}
            placeholder="可选备注"
            disabled={disabled || busy}
            onChange={(e) => setNote(e.target.value)}
          />
        ) : (
          <p className="text-sm text-muted-foreground">
            状态已更新为 {status}；拒绝不写库，批准仅写本地商家库。
          </p>
        )}
        {receipt ? (
          <div
            className={
              receipt.wrote
                ? "rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm dark:border-emerald-900 dark:bg-emerald-950/30"
                : "rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm dark:border-rose-900 dark:bg-rose-950/30"
            }
            data-testid={`receipt-${ticket.id}`}
          >
            <p className="font-medium">回执</p>
            <p>{receipt.message || (receipt.wrote ? "已写入本地商家库" : "未写库")}</p>
            <pre className="mt-2 overflow-x-auto rounded bg-zinc-950 p-2 text-xs text-zinc-100">
              {JSON.stringify(receipt, null, 2)}
            </pre>
          </div>
        ) : null}
      </CardContent>
      {pending ? (
        <CardFooter className="flex flex-wrap gap-2">
          <Button
            variant="default"
            disabled={disabled || busy}
            onClick={() => setConfirmOpen(true)}
            data-testid={`approve-${ticket.id}`}
          >
            批准
          </Button>
          <Button
            variant="destructive"
            disabled={disabled || busy}
            onClick={() => void run("reject")}
            data-testid={`reject-${ticket.id}`}
          >
            拒绝
          </Button>
        </CardFooter>
      ) : null}

      <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>确认批准执行单 #{ticket.id}？</AlertDialogTitle>
            <AlertDialogDescription>
              批准后将写入本地商家库，不会同步任何电商平台；不会修改 Olist 原始数据。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>取消</AlertDialogCancel>
            <AlertDialogAction
              disabled={busy}
              onClick={(e) => {
                e.preventDefault()
                void run("approve")
              }}
            >
              确认批准
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Card>
  )
}
