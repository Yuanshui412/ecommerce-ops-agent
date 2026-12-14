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

const COLUMN_LABELS: Record<string, string> = {
  gmv: "商品销售额",
  gmv_with_freight: "含运费成交额",
  freight: "运费金额",
  units_sold: "销量",
  order_count: "订单数",
  aov: "客单价",
  unit_price: "件单价",
  canceled_orders: "取消订单数",
  cancel_rate: "取消率",
  unavailable_orders: "无法履约订单数",
  avg_review_score: "平均评分",
  review_count: "评价数",
  bad_review_count: "差评数",
  bad_review_rate: "差评率",
  good_review_rate: "好评率",
  delivered_orders: "已送达订单数",
  late_delivery_count: "延迟送达订单数",
  late_delivery_rate: "延迟送达率",
  avg_delivery_days: "平均送达天数",
  customer_count: "客户数",
  repeat_customer_count: "复购客户数",
  payment_type_orders: "支付方式订单数",
  payment_type_value: "支付方式金额",
  avg_credit_installments: "信用卡平均分期数",
  day: "日",
  week: "周",
  month: "月",
  quarter: "季",
  product_id: "商品",
  category: "类目",
  seller_id: "卖家",
  customer_state: "客户州",
  seller_state: "卖家州",
  order_status: "订单状态",
  payment_type: "支付方式",
  period: "时期",
}

export function columnLabel(key: string): string {
  return COLUMN_LABELS[key] || key
}

export function formatDisplayNumber(n: number): string {
  if (!Number.isFinite(n)) return String(n)
  const sign = n < 0 ? "-" : ""
  const [int, frac] = Math.abs(n).toString().split(".")
  const grouped = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 0 }).format(Number(int))
  return frac ? `${sign}${grouped}.${frac}` : `${sign}${grouped}`
}
