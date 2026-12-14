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

export interface LeftRailProps {
  role: Role
  sellerId: string
  asOfDate: string
  disabled?: boolean
  onRoleChange: (role: Role) => void
  onSellerIdChange: (value: string) => void
  onAsOfDateChange: (value: string) => void
}

export function LeftRail({
  role,
  sellerId,
  asOfDate,
  disabled,
  onRoleChange,
  onSellerIdChange,
  onAsOfDateChange,
}: LeftRailProps) {
  return (
    <aside
      className="flex h-full w-64 shrink-0 flex-col gap-4 border-r bg-background p-4"
      data-testid="left-rail"
    >
      <h1 className="text-sm font-semibold tracking-tight">电商经营 Agent</h1>
      <div className="flex flex-col gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="role">角色</Label>
          <Select
            value={role}
            onValueChange={(v) => {
              if (v === "ops" || v === "merchant") onRoleChange(v)
            }}
            disabled={disabled}
          >
            <SelectTrigger id="role" className="w-full">
              <SelectValue>{role === "merchant" ? "商家" : "运营"}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="ops">运营</SelectItem>
                <SelectItem value="merchant">商家</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="seller_id">卖家 ID{role === "merchant" ? "（必填）" : ""}</Label>
          <Input
            id="seller_id"
            value={sellerId}
            placeholder="sample_s1"
            disabled={disabled}
            onChange={(e) => onSellerIdChange(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="as_of_date">基准日</Label>
          <Input
            id="as_of_date"
            value={asOfDate}
            placeholder="2018-08-31"
            disabled={disabled}
            onChange={(e) => onAsOfDateChange(e.target.value)}
          />
        </div>
      </div>
    </aside>
  )
}
