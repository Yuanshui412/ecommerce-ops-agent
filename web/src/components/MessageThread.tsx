import type { ComponentProps } from "react"
import { ResultCard } from "@/components/ResultCard"
import type { Role, ThreadTurn, TicketDecisionResponse } from "@/types/api"

export function MessageThread({
  turns,
  role,
  sellerId,
  receipts,
  onDecide,
}: {
  turns: ThreadTurn[]
  role: Role
  sellerId: string
  receipts: Record<number, TicketDecisionResponse>
  onDecide: ComponentProps<typeof ResultCard>["onDecide"]
}) {
  if (!turns.length) {
    return (
      <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
        在下方输入问题开始。同一浏览会话内可多轮追问；不做跨会话历史库。
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4" data-testid="message-thread">
      {turns.map((turn) => (
        <div key={turn.id} className="flex flex-col gap-2">
          <div className="ml-auto max-w-[85%] rounded-2xl bg-primary px-4 py-2 text-sm text-primary-foreground">
            {turn.question}
          </div>
          <ResultCard
            response={turn.response}
            role={role}
            sellerId={sellerId}
            receipts={receipts}
            onDecide={onDecide}
          />
        </div>
      ))}
    </div>
  )
}
