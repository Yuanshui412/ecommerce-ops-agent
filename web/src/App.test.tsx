import { cleanup, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import App from "@/App"
import type { AskResponse, TicketDecisionResponse } from "@/types/api"

const postAsk = vi.fn()
const postTicketDecision = vi.fn()
const getTrace = vi.fn()
const getAnalysis = vi.fn()

vi.mock("@/lib/api", () => ({
  postAsk: (...args: unknown[]) => postAsk(...args),
  postTicketDecision: (...args: unknown[]) => postTicketDecision(...args),
  getTrace: (...args: unknown[]) => getTrace(...args),
  getAnalysis: (...args: unknown[]) => getAnalysis(...args),
}))

vi.mock("sonner", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
    message: vi.fn(),
  },
}))

const queryFixture: AskResponse = {
  status: "ok",
  route: "query",
  answer: "2018年7月商品销售额为 837895.43",
  assumptions: ["口径：gmv", "时间：2018-07"],
  sql: "SELECT 1 AS gmv",
  columns: ["gmv"],
  rows: [{ gmv: 837895.43 }],
  trace_id: "trace-query-1",
  session_id: "sess-fixed",
}

const analyzeFixture: AskResponse = {
  status: "ok",
  route: "analyze",
  answer: "销售额下降主要由订单数减少驱动",
  assumptions: ["对比 7 月与 8 月"],
  findings: [
    {
      statement: "8 月订单数低于 7 月",
      metric_id: "order_count",
      value: 100,
      time_range: { start: "2018-08-01", end: "2018-09-01" },
      evidence_ids: ["e1"],
    },
  ],
  suggestions: [
    {
      kind: "executable",
      text: "起草标题优化草稿",
      ticket_id: 42,
      ticket_status: "pending_approval",
      basis_finding_ids: ["e1"],
    },
  ],
  tickets: [
    {
      id: 42,
      action_type: "title_draft",
      status: "pending_approval",
      basis_summary: "依据订单数下降",
      payload: { product_id: "p1", draft_title: "新标题" },
    },
  ],
  analysis_id: "analysis-1",
  trace_id: "trace-analyze-1",
  session_id: "sess-fixed",
}

const approveReceipt: TicketDecisionResponse = {
  wrote: true,
  message: "已写入本地商家库；未同步任何电商平台",
  ticket: { id: 42, status: "executed", action_type: "title_draft" },
}

afterEach(() => {
  cleanup()
})

beforeEach(() => {
  postAsk.mockReset()
  postTicketDecision.mockReset()
  getTrace.mockReset()
  getAnalysis.mockReset()
})

async function ask(user: ReturnType<typeof userEvent.setup>, text: string) {
  const box = screen.getByPlaceholderText("输入问题")
  await user.clear(box)
  await user.type(box, text)
  await user.click(screen.getByRole("button", { name: "提问" }))
}

describe("App three-column chat layout", () => {
  it("initial render shows left controls and composer; right rail closed; no session/trace/status chrome", () => {
    render(<App />)
    expect(screen.getByTestId("left-rail")).toBeInTheDocument()
    expect(screen.getByLabelText("角色")).toBeInTheDocument()
    expect(screen.getByLabelText("角色")).toHaveTextContent("运营")
    expect(screen.getByLabelText("角色")).not.toHaveTextContent("ops")
    expect(screen.getByLabelText(/卖家 ID/)).toBeInTheDocument()
    expect(screen.getByPlaceholderText("输入问题")).toBeInTheDocument()
    expect(screen.queryByTestId("detail-panel")).not.toBeInTheDocument()
    expect(screen.queryByText(/当前 session/)).not.toBeInTheDocument()
    expect(screen.queryByLabelText(/trace_id/)).not.toBeInTheDocument()
    expect(screen.queryByTestId("status")).not.toBeInTheDocument()
    expect(screen.queryByText(/独立 shadcn 前端/)).not.toBeInTheDocument()
  })

  it("query answer stays user-facing; debug fields require expanding right then debug", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(queryFixture)
    render(<App />)

    await ask(user, "2018年7月商品销售额")
    await waitFor(() => expect(screen.getByTestId("answer-text")).toHaveTextContent("837895.43"))
    expect(screen.queryByTestId("detail-panel")).not.toBeInTheDocument()
    expect(screen.queryByTestId("sql")).not.toBeInTheDocument()
    expect(screen.queryByText("口径：gmv")).not.toBeInTheDocument()
    expect(screen.queryByText(/trace-query-1/)).not.toBeInTheDocument()

    await user.click(screen.getByTestId("toggle-right"))
    const detail = await screen.findByTestId("detail-panel")
    expect(within(detail).getByTestId("result-table")).toHaveTextContent("837,895.43")
    expect(within(detail).queryByTestId("sql")).not.toBeInTheDocument()

    await user.click(within(detail).getByText("调试"))
    expect(await within(detail).findByTestId("sql")).toHaveTextContent("SELECT 1 AS gmv")
    expect(within(detail).getByText("口径：gmv")).toBeInTheDocument()
    expect(within(detail).getByTestId("debug-status")).toHaveTextContent("trace_id=trace-query-1")

    const body = postAsk.mock.calls[0][0]
    expect(body.question).toContain("2018年7月商品销售额")
    expect(body.session_id).toBeTruthy()
  })

  it("analyze shows statements and suggestion text; approval stays in thread with role/seller", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(analyzeFixture)
    postTicketDecision.mockResolvedValueOnce(approveReceipt)
    render(<App />)

    await ask(user, "为什么销售额下降")
    await waitFor(() => expect(screen.getByTestId("findings")).toHaveTextContent("8 月订单数低于 7 月"))
    expect(screen.getByTestId("suggestions")).toHaveTextContent("起草标题优化草稿")
    expect(screen.getByTestId("suggestions").textContent || "").not.toMatch(/executable/)
    expect(screen.queryByText(/metric_id=/)).not.toBeInTheDocument()
    expect(screen.queryByText(/依据 findings/)).not.toBeInTheDocument()
    expect(screen.getByTestId("tickets")).toHaveTextContent("标题草稿")

    await user.click(screen.getByTestId("approve-42"))
    await user.click(screen.getByRole("button", { name: "确认批准" }))

    await waitFor(() => expect(postTicketDecision).toHaveBeenCalled())
    expect(postTicketDecision.mock.calls[0][0]).toBe(42)
    expect(postTicketDecision.mock.calls[0][1]).toMatchObject({
      decision: "approve",
      role: "ops",
      seller_id: null,
    })
    const receipt = await screen.findByTestId("receipt-42")
    expect(receipt).toHaveTextContent("已写入本地商家库")
    expect(receipt.querySelector("pre")).toBeNull()
  })

  it("reject request includes decision/role/seller_id and shows receipt text only", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(analyzeFixture)
    postTicketDecision.mockResolvedValueOnce({
      wrote: false,
      message: "已拒绝，未写库",
      ticket: { id: 42, status: "rejected" },
    })
    render(<App />)

    await ask(user, "分析一下")
    await waitFor(() => screen.getByTestId("reject-42"))
    await user.click(screen.getByTestId("reject-42"))

    await waitFor(() => expect(postTicketDecision).toHaveBeenCalled())
    expect(postTicketDecision.mock.calls[0][1]).toMatchObject({
      decision: "reject",
      role: "ops",
      seller_id: null,
    })
    expect(await screen.findByTestId("receipt-42")).toHaveTextContent("未写库")
  })

  it("debug panel can fetch a typed trace_id", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(queryFixture)
    getTrace.mockResolvedValueOnce({
      trace_id: "trace-manual-1",
      status: "ok",
      question: "manual",
    })
    render(<App />)
    await ask(user, "问数")
    await waitFor(() => screen.getByTestId("answer-text"))
    await user.click(screen.getByTestId("toggle-right"))
    const detail = await screen.findByTestId("detail-panel")
    await user.click(within(detail).getByText("调试"))
    await user.type(within(detail).getByLabelText("trace_id"), "trace-manual-1")
    await user.click(within(detail).getByRole("button", { name: "查问数" }))
    await waitFor(() => expect(getTrace).toHaveBeenCalledWith("trace-manual-1"))
    expect(await within(detail).findByTestId("trace-summary")).toHaveTextContent("trace-manual-1")
  })

  it("follow-up reuses the same session_id and does not auto-open right rail", async () => {
    const user = userEvent.setup()
    postAsk
      .mockResolvedValueOnce({ ...queryFixture, session_id: "sess-keep" })
      .mockResolvedValueOnce({
        ...queryFixture,
        answer: "6 月结果",
        session_id: "sess-keep",
        rows: [{ gmv: 1 }],
      })
    render(<App />)

    await ask(user, "7月销售额")
    await waitFor(() => screen.getByTestId("answer-text"))
    expect(screen.queryByTestId("detail-panel")).not.toBeInTheDocument()
    await ask(user, "那 6 月呢")
    await waitFor(() => expect(postAsk).toHaveBeenCalledTimes(2))
    expect(screen.queryByTestId("detail-panel")).not.toBeInTheDocument()

    expect(postAsk.mock.calls[0][0].session_id).toBe(postAsk.mock.calls[1][0].session_id)
    expect(postAsk.mock.calls[1][0].question).toContain("那 6 月呢")
  })

  it("changing seller rotates session_id and clears the thread", async () => {
    const user = userEvent.setup()
    postAsk
      .mockResolvedValueOnce({ ...queryFixture, session_id: "sess-a" })
      .mockResolvedValueOnce({ ...queryFixture, answer: "B 的结果", session_id: "sess-b" })
    render(<App />)

    const seller = screen.getByLabelText(/卖家 ID/)
    await user.clear(seller)
    await user.type(seller, "seller-A")
    await ask(user, "A 的问题")
    await waitFor(() => expect(postAsk).toHaveBeenCalledTimes(1))
    const firstSession = postAsk.mock.calls[0][0].session_id as string
    expect(screen.getByTestId("answer-text")).toBeInTheDocument()

    await user.clear(seller)
    await user.type(seller, "seller-B")
    await ask(user, "B 的问题")
    await waitFor(() => expect(postAsk).toHaveBeenCalledTimes(2))
    const secondSession = postAsk.mock.calls[1][0].session_id as string

    expect(secondSession).not.toBe(firstSession)
    expect(postAsk.mock.calls[1][0].seller_id).toBe("seller-B")
    expect(screen.queryByText(/A 的问题/)).not.toBeInTheDocument()
    expect(screen.getAllByText("B 的问题").length).toBeGreaterThan(0)
  })

  it("blocks merchant ask without seller id", async () => {
    const user = userEvent.setup()
    render(<App />)
    // open role select - click trigger then merchant
    await user.click(screen.getByLabelText("角色"))
    await user.click(await screen.findByRole("option", { name: "商家" }))
    await ask(user, "我的销售额")
    expect(postAsk).not.toHaveBeenCalled()
    expect(screen.getByTestId("composer-error")).toHaveTextContent("卖家 ID")
  })
})
