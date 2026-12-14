import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { SendIcon } from "lucide-react"

export interface ComposerProps {
  value: string
  disabled?: boolean
  error?: string | null
  onChange: (value: string) => void
  onSubmit: () => void
}

export function Composer({ value, disabled, error, onChange, onSubmit }: ComposerProps) {
  return (
    <div className="flex flex-col gap-2 border-t bg-background p-3">
      {error ? (
        <p className="text-sm text-destructive" data-testid="composer-error">
          {error}
        </p>
      ) : null}
      <div className="flex items-end gap-2">
        <Textarea
          value={value}
          disabled={disabled}
          placeholder="输入问题"
          className="min-h-12 flex-1 resize-none"
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
              e.preventDefault()
              if (!disabled && value.trim()) onSubmit()
            }
          }}
        />
        <Button disabled={disabled || !value.trim()} onClick={onSubmit} aria-label="提问">
          <SendIcon />
          提问
        </Button>
      </div>
    </div>
  )
}
