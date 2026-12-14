export const ACTION_TYPE_LABELS: Record<string, string> = {
  title_draft: "标题草稿",
  price_plan: "价格方案",
  mark_followup: "标记跟进",
  action_item: "待办事项",
}

export const TICKET_STATUS_LABELS: Record<string, string> = {
  pending_approval: "待批准",
  executed: "已执行",
  rejected: "已拒绝",
}

export function actionTypeLabel(v?: string | null): string {
  if (!v) return "未知动作"
  return ACTION_TYPE_LABELS[v] || v
}

export function ticketStatusLabel(v?: string | null): string {
  if (!v) return "未知状态"
  return TICKET_STATUS_LABELS[v] || v
}

const PAYLOAD_FIELD_LABELS: Record<string, string> = {
  product_id: "商品",
  seller_id: "卖家",
  draft_text: "草稿内容",
  proposed_price: "建议价格",
  currency: "币种",
  object_type: "对象类型",
  object_id: "对象",
  priority: "优先级",
  reason_summary: "原因",
  body: "内容",
  role: "角色",
}

export function readablePayloadEntries(payload?: Record<string, unknown> | null): [string, string][] {
  if (!payload || typeof payload !== "object") return []
  return Object.entries(payload).map(([k, v]) => [
    PAYLOAD_FIELD_LABELS[k] || k,
    v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v),
  ])
}
