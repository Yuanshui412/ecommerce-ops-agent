import { cleanup, render, screen, waitFor } from "@testing-library/react"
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
  const box = screen.getByPlaceholderText(/为什么最近一个月/)
  await user.clear(box)
  await user.type(box, text)
  await user.click(screen.getByRole("button", { name: "提问" }))
}

describe("App fixtures", () => {
  it("renders query answer, assumptions, sql and result table", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(queryFixture)
    render(<App />)

    await ask(user, "2018年7月商品销售额")
    await waitFor(() => expect(screen.getByTestId("result-card")).toBeInTheDocument())
    expect(screen.getAllByText(/837895.43/).length).toBeGreaterThan(0)
    expect(screen.getByText("口径：gmv")).toBeInTheDocument()
    expect(screen.getByTestId("sql")).toHaveTextContent("SELECT 1 AS gmv")
    expect(screen.getByTestId("result-table")).toHaveTextContent("837895.43")

    const body = postAsk.mock.calls[0][0]
    expect(body.question).toContain("2018年7月商品销售额")
    expect(body.session_id).toBeTruthy()
  })

  it("renders analyze findings, suggestions and approval card; approve payload includes role/seller", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(analyzeFixture)
    postTicketDecision.mockResolvedValueOnce(approveReceipt)
    render(<App />)

    await ask(user, "为什么销售额下降")
    await waitFor(() => expect(screen.getByTestId("findings")).toBeInTheDocument())
    expect(screen.getByTestId("suggestions")).toHaveTextContent("executable")
    expect(screen.getByTestId("tickets")).toHaveTextContent("title_draft")

    await user.click(screen.getByTestId("approve-42"))
    await user.click(screen.getByRole("button", { name: "确认批准" }))

    await waitFor(() => expect(postTicketDecision).toHaveBeenCalled())
    expect(postTicketDecision.mock.calls[0][0]).toBe(42)
    expect(postTicketDecision.mock.calls[0][1]).toMatchObject({
      decision: "approve",
      role: "ops",
      seller_id: null,
    })
    expect(await screen.findByTestId("receipt-42")).toHaveTextContent("已写入本地商家库")
  })

  it("reject request includes decision/role/seller_id and shows receipt", async () => {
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

  it("trace panel shows summary from GET fixture", async () => {
    const user = userEvent.setup()
    postAsk.mockResolvedValueOnce(queryFixture)
    getTrace.mockResolvedValueOnce({
      trace_id: "trace-query-1",
      status: "ok",
      question: "q",
      sql: "SELECT 1",
    })
    render(<App />)
    await ask(user, "问数")
    await waitFor(() => screen.getByTestId("result-card"))
    await user.click(screen.getByRole("button", { name: "查看问数追踪" }))
    await waitFor(() => expect(screen.getByTestId("trace-summary")).toHaveTextContent("trace-query-1"))
  })

  it("follow-up reuses the same session_id", async () => {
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
    await waitFor(() => screen.getAllByText(/837895.43/).length)
    await ask(user, "那 6 月呢")
    await waitFor(() => expect(postAsk).toHaveBeenCalledTimes(2))

    expect(postAsk.mock.calls[0][0].session_id).toBe(postAsk.mock.calls[1][0].session_id)
    expect(postAsk.mock.calls[1][0].question).toContain("那 6 月呢")
  })

  it("changing seller rotates session_id", async () => {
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

    await user.clear(seller)
    await user.type(seller, "seller-B")
    await ask(user, "B 的问题")
    await waitFor(() => expect(postAsk).toHaveBeenCalledTimes(2))
    const secondSession = postAsk.mock.calls[1][0].session_id as string

    expect(secondSession).not.toBe(firstSession)
    expect(postAsk.mock.calls[1][0].seller_id).toBe("seller-B")
  })

  it("can open a typed trace_id without a previous ask", async () => {
    const user = userEvent.setup()
    getTrace.mockResolvedValueOnce({
      trace_id: "trace-manual-1",
      status: "ok",
      question: "manual",
    })
    render(<App />)
    await user.type(screen.getByLabelText(/trace_id/), "trace-manual-1")
    await user.click(screen.getByRole("button", { name: "查看问数追踪" }))
    await waitFor(() => expect(getTrace).toHaveBeenCalledWith("trace-manual-1"))
    expect(await screen.findByTestId("trace-summary")).toHaveTextContent("trace-manual-1")
  })
})
