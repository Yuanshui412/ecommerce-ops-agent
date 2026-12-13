import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { SendIcon } from "lucide-react"

export interface ComposerProps {
  value: string
  disabled?: boolean
  onChange: (value: string) => void
  onSubmit: () => void
}

export function Composer({ value, disabled, onChange, onSubmit }: ComposerProps) {
  return (
    <div className="flex flex-col gap-2 rounded-xl border bg-card p-3 shadow-sm">
      <Textarea
        value={value}
        disabled={disabled}
        placeholder="例如：为什么最近一个月商品销售额下降了？追问可写「那 6 月呢」"
        className="min-h-20"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault()
            if (!disabled && value.trim()) onSubmit()
          }
        }}
      />
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">Ctrl/Cmd + Enter 发送。数据为 Olist 公开数据集；批准只写本地商家库，不会同步任何电商平台。</p>
        <Button disabled={disabled || !value.trim()} onClick={onSubmit}>
          <SendIcon data-icon="inline-start" />
          提问
        </Button>
      </div>
    </div>
  )
}
