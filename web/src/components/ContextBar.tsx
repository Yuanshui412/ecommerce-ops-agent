import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import type { Role } from "@/types/api"

export interface ContextBarProps {
  role: Role
  sellerId: string
  asOfDate: string
  sessionId: string
  disabled?: boolean
  onRoleChange: (role: Role) => void
  onSellerIdChange: (value: string) => void
  onAsOfDateChange: (value: string) => void
}

export function ContextBar({
  role,
  sellerId,
  asOfDate,
  sessionId,
  disabled,
  onRoleChange,
  onSellerIdChange,
  onAsOfDateChange,
}: ContextBarProps) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border bg-card p-4 text-card-foreground shadow-sm">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-40 flex-col gap-1.5">
          <Label htmlFor="role">角色</Label>
          <Select
            value={role}
            onValueChange={(v) => {
              if (v === "ops" || v === "merchant") onRoleChange(v)
            }}
            disabled={disabled}
          >
            <SelectTrigger id="role" className="w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="ops">运营 ops</SelectItem>
                <SelectItem value="merchant">商家 merchant</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <div className="flex min-w-56 flex-1 flex-col gap-1.5">
          <Label htmlFor="seller_id">卖家 ID{role === "merchant" ? "（必填）" : "（可选）"}</Label>
          <Input
            id="seller_id"
            value={sellerId}
            placeholder="例如 sample_s1"
            disabled={disabled}
            onChange={(e) => onSellerIdChange(e.target.value)}
          />
        </div>
        <div className="flex min-w-40 flex-col gap-1.5">
          <Label htmlFor="as_of_date">基准日（可选）</Label>
          <Input
            id="as_of_date"
            value={asOfDate}
            placeholder="2018-08-31"
            disabled={disabled}
            onChange={(e) => onAsOfDateChange(e.target.value)}
          />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        <span>当前 session</span>
        <Badge variant="secondary" className="font-mono text-xs">
          {sessionId}
        </Badge>
        <span>切换角色或卖家会更换 session，避免串范围。</span>
      </div>
    </div>
  )
}
