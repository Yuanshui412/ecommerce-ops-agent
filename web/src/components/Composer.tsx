import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupTextarea } from "@/components/ui/input-group"
import { Spinner } from "@/components/ui/spinner"
import { ArrowUpIcon } from "lucide-react"

export interface ComposerProps {
  value: string
  disabled?: boolean
  error?: string | null
  onChange: (value: string) => void
  onSubmit: () => void
}

export function Composer({ value, disabled, error, onChange, onSubmit }: ComposerProps) {
  const canSend = !disabled && value.trim().length > 0
  return (
    <div className="px-4 pt-2 pb-4">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-2">
        {error ? (
          <p className="text-sm text-destructive" data-testid="composer-error">
            {error}
          </p>
        ) : null}
        <InputGroup>
          <InputGroupTextarea
            value={value}
            disabled={disabled}
            placeholder="输入问题"
            aria-invalid={error ? true : undefined}
            className="min-h-16 max-h-40"
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault()
                if (canSend) onSubmit()
              }
            }}
          />
          <InputGroupAddon align="block-end" className="justify-end">
            <InputGroupButton
              variant="default"
              size="icon-sm"
              disabled={!canSend}
              aria-label="提问"
              onClick={onSubmit}
            >
              {disabled ? <Spinner /> : <ArrowUpIcon />}
            </InputGroupButton>
          </InputGroupAddon>
        </InputGroup>
      </div>
    </div>
  )
}
