import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Separator } from "@/components/ui/separator"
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
      className="flex h-full w-64 shrink-0 flex-col gap-4 border-r border-sidebar-border bg-sidebar p-4 text-sidebar-foreground"
      data-testid="left-rail"
    >
      <div className="flex items-center gap-2">
        <div className="flex size-8 items-center justify-center rounded-lg bg-sidebar-primary text-sm font-medium text-sidebar-primary-foreground">
          营
        </div>
        <div className="flex min-w-0 flex-col">
          <h1 className="text-sm font-medium">电商经营</h1>
          <p className="text-xs text-muted-foreground">问数、分析、审批</p>
        </div>
      </div>
      <Separator />
      <FieldGroup className="gap-4">
        <Field data-disabled={disabled ? true : undefined}>
          <FieldLabel htmlFor="role">角色</FieldLabel>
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
        </Field>
        <Field data-disabled={disabled ? true : undefined}>
          <FieldLabel htmlFor="seller_id">卖家 ID{role === "merchant" ? "（必填）" : ""}</FieldLabel>
          <Input
            id="seller_id"
            value={sellerId}
            placeholder="sample_s1"
            disabled={disabled}
            onChange={(e) => onSellerIdChange(e.target.value)}
          />
          {role === "merchant" ? null : <FieldDescription>留空表示全平台</FieldDescription>}
        </Field>
        <Field data-disabled={disabled ? true : undefined}>
          <FieldLabel htmlFor="as_of_date">基准日</FieldLabel>
          <Input
            id="as_of_date"
            value={asOfDate}
            placeholder="2018-08-31"
            disabled={disabled}
            onChange={(e) => onAsOfDateChange(e.target.value)}
          />
          <FieldDescription>相对时间按这一天解释</FieldDescription>
        </Field>
      </FieldGroup>
    </aside>
  )
}
