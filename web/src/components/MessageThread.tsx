import { AssistantTurn } from "@/components/AssistantTurn"
import { ScrollArea } from "@/components/ui/scroll-area"
import type { Role, ThreadTurn, TicketDecisionResponse } from "@/types/api"
import type { ComponentProps } from "react"

export function MessageThread({
  turns,
  role,
  sellerId,
  receipts,
  selectedTurnId,
  onSelectTurn,
  onDecide,
}: {
  turns: ThreadTurn[]
  role: Role
  sellerId: string
  receipts: Record<number, TicketDecisionResponse>
  selectedTurnId: string | null
  onSelectTurn: (id: string) => void
  onDecide: ComponentProps<typeof AssistantTurn>["onDecide"]
}) {
  if (!turns.length) {
    return (
      <div
        className="flex flex-1 items-center justify-center text-sm text-muted-foreground"
        data-testid="message-thread-empty"
      >
        输入问题开始
      </div>
    )
  }

  return (
    <ScrollArea className="flex-1" data-testid="message-thread">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6">
        {turns.map((turn) => (
          <div key={turn.id} className="flex flex-col gap-3">
            <div className="ml-auto max-w-[85%] rounded-2xl bg-primary px-4 py-2 text-sm text-primary-foreground">
              {turn.question}
            </div>
            <AssistantTurn
              turn={turn}
              role={role}
              sellerId={sellerId}
              receipts={receipts}
              selected={selectedTurnId === turn.id}
              onSelect={() => onSelectTurn(turn.id)}
              onDecide={onDecide}
            />
          </div>
        ))}
      </div>
    </ScrollArea>
  )
}
