import { useEffect, useRef } from "react"
import { AssistantTurn } from "@/components/AssistantTurn"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import type { Role, ThreadTurn, TicketDecisionResponse } from "@/types/api"
import { MessagesSquareIcon } from "lucide-react"
import type { ComponentProps } from "react"

const PROMPTS = [
  { label: "7 月商品销售额", question: "2018年7月的商品销售额是多少？" },
  { label: "类目销量排名", question: "按类目看2018年7月的销量排名" },
  { label: "为什么销售额下降", question: "为什么2018年8月商品销售额相对7月下降了？" },
  { label: "生成经营报告", question: "请生成2018年7月的经营报告，要有图表" },
]

export function MessageThread({
  turns,
  role,
  sellerId,
  receipts,
  selectedTurnId,
  pending,
  onSelectTurn,
  onDecide,
  onPrompt,
}: {
  turns: ThreadTurn[]
  role: Role
  sellerId: string
  receipts: Record<number, TicketDecisionResponse>
  selectedTurnId: string | null
  pending?: boolean
  onSelectTurn: (id: string) => void
  onDecide: ComponentProps<typeof AssistantTurn>["onDecide"]
  onPrompt: (question: string) => void
}) {
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" })
  }, [turns.length, pending])

  if (!turns.length && !pending) {
    return (
      <Empty className="border-0" data-testid="message-thread-empty">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MessagesSquareIcon />
          </EmptyMedia>
          <EmptyTitle>从一句问题开始</EmptyTitle>
          <EmptyDescription>
            查指标、看原因，或生成带图报告。
            <br />
            写入本地商家库前会先审批。
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent className="max-w-lg">
          <div className="flex flex-wrap justify-center gap-2">
            {PROMPTS.map((item) => (
              <Button
                key={item.question}
                variant="outline"
                size="sm"
                onClick={() => onPrompt(item.question)}
              >
                {item.label}
              </Button>
            ))}
          </div>
        </EmptyContent>
      </Empty>
    )
  }

  const markSelection = turns.length > 1

  return (
    <ScrollArea className="min-h-0 flex-1" data-testid="message-thread">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 py-6">
        {turns.map((turn) => (
          <div key={turn.id} className="flex flex-col gap-4">
            <div className="flex justify-end">
              <div className="max-w-[80%] rounded-2xl bg-secondary px-3.5 py-2 text-sm leading-6 text-secondary-foreground">
                {turn.question}
              </div>
            </div>
            <AssistantTurn
              turn={turn}
              role={role}
              sellerId={sellerId}
              receipts={receipts}
              selected={markSelection && selectedTurnId === turn.id}
              onSelect={() => onSelectTurn(turn.id)}
              onDecide={onDecide}
            />
          </div>
        ))}
        {pending ? <PendingTurn /> : null}
        <div ref={endRef} />
      </div>
    </ScrollArea>
  )
}

function PendingTurn() {
  return (
    <div className="flex items-start gap-3" data-testid="pending-turn">
      <Avatar size="sm">
        <AvatarFallback>营</AvatarFallback>
      </Avatar>
      <div className="flex min-w-0 flex-1 flex-col gap-2 pt-1">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner />
          正在查询
        </div>
        <Skeleton className="h-3 w-3/4" />
        <Skeleton className="h-3 w-1/2" />
      </div>
    </div>
  )
}
