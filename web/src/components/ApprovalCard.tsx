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
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { actionTypeLabel, readablePayloadEntries, ticketStatusLabel } from "@/lib/labels"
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
  const entries = readablePayloadEntries(ticket.payload)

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
    <Card className="border-border/80" data-testid={`ticket-${ticket.id}`}>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">
          {actionTypeLabel(ticket.action_type)}
          <span className="ml-2 font-normal text-muted-foreground">{ticketStatusLabel(status)}</span>
        </CardTitle>
        {ticket.basis_summary ? (
          <p className="text-sm text-muted-foreground">{ticket.basis_summary}</p>
        ) : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-3 pt-0">
        {entries.length ? (
          <dl className="grid gap-1 text-sm">
            {entries.map(([k, v]) => (
              <div key={k} className="grid grid-cols-[auto_1fr] gap-x-2">
                <dt className="text-muted-foreground">{k}</dt>
                <dd className="break-all">{v}</dd>
              </div>
            ))}
          </dl>
        ) : null}
        {pending ? (
          <Input
            value={note}
            placeholder="可选备注"
            disabled={disabled || busy}
            onChange={(e) => setNote(e.target.value)}
          />
        ) : null}
        {receipt ? (
          <p className="text-sm" data-testid={`receipt-${ticket.id}`}>
            {receipt.message || (receipt.wrote ? "已写入本地商家库；未同步任何电商平台" : "已拒绝，未写库")}
          </p>
        ) : null}
      </CardContent>
      {pending ? (
        <CardFooter className="flex flex-wrap gap-2 pt-0">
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
            <AlertDialogTitle>确认批准？</AlertDialogTitle>
            <AlertDialogDescription>
              批准后将写入本地商家库，不会同步任何电商平台。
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
