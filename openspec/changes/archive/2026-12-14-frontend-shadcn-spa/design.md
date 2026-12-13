## Context

- HEAD `624bfba`：第十节 10.1/10.2 已验收并归档；主规格 `openspec/specs/agent-interface` 已要求简单界面 + session 多轮，但实现仍是 `static/index.html`。
- 现有样例页能力（来自代码，非猜测）：角色 `ops|merchant`、卖家 ID、可选基准日、问题输入；`POST /ask` 带 `session_id`；展示 `answer`、`assumptions`、`findings`、`suggestions`、`tickets`、`sql`、`columns`/`rows`、`trace_id`/`analysis_id`；`POST /tickets/{id}/decision` 批准/拒绝与回执；`GET /traces/{trace_id}`、`GET /analyses/{analysis_id}` 查看追踪 JSON。
- `docs/技术选型.md` 第 7 节仍写「原生 HTML + JS」「React / Vue 对本需求过重」。用户已决定第十节后改为前后端分离 + shadcn，并授权在开始本工作时写入技术选型与本 OpenSpec 变更。
- 权威顺序：`docs/PRD.md` → `docs/项目设计.md` → `docs/技术选型.md` → 本变更。PRD FR-14 只规定界面能力与非目标（不做图表、不做完整历史会话），未锁定原生 HTML，故**不必改 PRD/项目设计**。

## Goals / Non-Goals

**Goals:**

- 交付可审核的交互调研结论与 OpenSpec 规划（proposal / design / tasks / 增量 specs）。
- 锁定独立前端目录、shadcn 组件优先、现有 API 字段对应、页面信息架构与验收方式。
- 把「前后端分离 + shadcn」写入技术选型（仅前端相关段）。

**Non-Goals:**

- 本阶段不创建前端工程、不改 `static/index.html`、不改后端代码、不提交、不推送、不调用真实模型。
- 不做图表/BI、不做可翻阅的全部历史会话产品、不做登录。
- 不为换前端新增业务 API，不改审批白名单、不改 Olist、不把直查表单列为必须覆盖项。

## Research Notes（已实际打开核对）

借鉴只用于布局、信息层次、提问与结果展示、审批、追踪；不引入参考产品的额外功能。

| 参考 | 链接（已打开） | 参考文档 | 借鉴的具体交互 | 明确不借鉴 |
| --- | --- | --- | --- | --- |
| shadcn/ui Chat（AI Elements） | https://ui.shadcn.com/docs/ai-elements/base/chat | Chat：Message Scroller / Message / Bubble / Prompt Input | 主区为对话线程；用户消息作 scroll anchor；底部固定输入；回复在问题下方展开 | 不强制流式打字机；不引入脚本化 demo chat |
| Vercel AI SDK UI Chatbot | https://sdk.vercel.ai/docs/ai-sdk-ui/chatbot | Chatbot：`useChat` 的 messages / status / error / input | 提问中的 loading/disabled、错误展示、消息列表与输入解耦的状态分层 | 不接 AI SDK 流式传输；后端仍是一次请求一次 JSON |
| Metabase Table | https://www.metabase.com/docs/latest/questions/visualizations/table | Tables 文档 | 结果以表格为默认可读形态；列清晰、可滚动查看 | 不做列隐藏/条件格式/图表切换等 BI |
| Metabase SQL editor | https://www.metabase.com/docs/latest/questions/native-editor/writing-sql | SQL editor 文档 | SQL 作为可核对信息单独展示（等宽、可复制），与自然语言回答分层 | 不做可编辑 SQL 工作台、不做 Metabot |
| GitHub Actions 部署审阅 | https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments | Reviewing deployments | 待审卡片：可选备注 + Approve / Reject；拒绝失败路径明确 | 不做「管理员绕过保护规则」；审批不能跳过 |
| LangSmith View traces | https://docs.langchain.com/langsmith/view-traces | View traces | 点选一次请求后，侧栏/面板看追踪摘要，而不是淹没在主回答里 | 不做完整可观测产品、过滤器、Trajectory 全套 |
| Dify Chat Interface（DeepWiki） | https://deepwiki.com/langgenius/dify/10.2-chat-interface-and-message-interactions | Chat Interface and Message Interactions | 当前会话内消息列表 + 底部 composer；角色/范围放在会话上下文区 | 不做会话侧栏历史库、置顶/重命名等完整历史会话产品 |
| shadcn Card / Table / Alert Dialog | https://ui.shadcn.com/docs/components/card 、 https://ui.shadcn.com/docs/components/table 、 https://ui.shadcn.com/docs/components/alert-dialog | 组件文档 | 审批与结果块用 Card；结果表用 Table；高风险确认可用 Alert Dialog | 不自研组件库 |

## Decisions

### D1 前端技术栈与目录

- **选择：** `web/` 目录，Vite + React + TypeScript + Tailwind CSS + shadcn/ui。
- **理由：** 与用户决定一致；shadcn 提供 Card/Table/Button/Select/Textarea/Alert Dialog 等现成件；TypeScript 便于对齐后端 JSON 字段。
- **备选否决：** 继续原生页（不满足正式界面）；Streamlit（非前后端分离）；自研组件库（禁止）。

### D2 与后端的集成方式

- 开发：Vite dev server 将 `/ask`、`/tickets`、`/traces`、`/analyses` 代理到 FastAPI（默认 `http://127.0.0.1:8000` 或项目既有端口）。
- 生产/演示：静态构建产物可由独立静态服务器提供，或后续由 FastAPI 挂载 `web/dist`（实现阶段二选一，**不得改变 API 语义**）。
- `GET /` 在新前端验收前继续返回 `static/index.html`。

### D3 页面信息架构（单页，非多产品）

1. **顶栏 / 上下文条：** 角色 Select、卖家 Input（商家必填）、可选基准日、当前 `session_id` 只读提示；切换角色或卖家时更换 `session_id`（与现页一致，防串范围）。
2. **主线程：** 当前浏览器会话内的问答轮次（用户气泡 + 助手结果卡）。助手卡按信息层次折叠分区：回答 → 口径/假设 → findings → suggestions → 审批卡片 → SQL → 结果表 → trace/analysis id。
3. **底部 composer：** 多行输入 + 发送；请求中禁用发送。
4. **追踪面板：** 「查看问数追踪 / 查看分析追踪」打开 Sheet/侧栏，渲染 `GET /traces/{id}` 或 `GET /analyses/{id}` 的摘要字段。

说明：主线程展示「当前 session 内轮次」是为了多轮追问可读，**不等于**完整历史会话产品（无跨天会话库、无会话列表 CRUD）。

### D4 接口字段对应（来自 `api.py` / `pipeline/ask.py` / `execution/tickets.py`）

**`POST /ask` 请求：** `question`、`role`（`merchant`|`ops`）、`seller_id?`、`session_id?`、`as_of_date?`。商家缺 `seller_id` → HTTP 400。

**`POST /ask` 响应（按 route 组合，界面须能降级显示缺失字段）：**

- 共用：`status`、`route`、`answer`、`assumptions`、`scope`、`intent?`、`session_id?`
- query：`sql`、`columns`、`rows`、`trace_id`、`fail_stage?`、`retries?`
- analyze：`analysis_id`、`findings`、`suggestions`、`tickets`、`query_trace_ids`、`trace_id?`、`blocked_ungrounded?`、`meta?`
- clarify：`clarification`；unsupported/irrelevant：说明性 `answer`

**`POST /tickets/{ticket_id}/decision` 请求：** `decision`=`approve`|`reject`、`note?`、`role?`、`seller_id?`。

**决策响应（界面回执）：** `ticket`、`wrote`、`message`、可选 `execution_result` 等；批准成功 `wrote=true`；拒绝 `wrote=false` 且文案表明未写库。

**Ticket 展示字段：** `id`、`action_type`、`status`、`basis_summary`、`payload`。

**`GET /traces/{trace_id}`：** `trace_id`、`question`、`role`、`seller_id`、`status`、`fail_stage`、`retries`、`latency_ms`、`sql`、`validation`、`result_preview`、`created_at`。

**`GET /analyses/{analysis_id}`：** `analysis_id`、`question`、`status`、`fail_stage`、`blocked_ungrounded`、`query_trace_ids`、`findings`、`suggestions`、`created_at`、`extra`。

**`GET /tickets/{ticket_id}`：** 可选用于刷新单票；现样例页主路径不依赖它，新前端同样以 `/ask` 返回的 tickets + decision 回执为主。

### D5 组件选型（shadcn 优先）

- 布局/输入：`Select`、`Input`、`Textarea`、`Button`、`Label`、`Badge`
- 结果：`Card`、`Table`、`Accordion` 或 `Collapsible`（SQL/大表默认折叠）
- 审批：`Card` + `Button`（approve/reject）+ 可选 `AlertDialog` 二次确认；备注 `Input`
- 追踪：`Sheet` 或 `Dialog` + 只读描述列表
- 对话骨架：可用 shadcn AI Elements 的 Message/Bubble/MessageScroller **或** 等价自组布局；不引入第二套设计系统

### D6 安全与文案

- 范围与审批仍只信任后端；前端传 `role`/`seller_id`，不把「界面隐藏」当权限。
- 文案：批准回执强调「已写入本地商家库；未同步任何电商平台」类既有语义；禁止淘宝/天猫已同步表述。
- 不提供跳过审批的入口。

### D7 技术选型文档修订范围（已授权）

仅改：总览表「前端」行、第 7 节正文、第 11 节前端依赖句、第 13 节修订记录。不改数据库/模型/编排等其他已确认结论。

### D8 验收方式（实现阶段执行；规划阶段只定义）

1. 手工验收清单覆盖现有样例页能力 + 多轮追问（见 tasks）。
2. 前端单测/组件测（可选）与 Playwright/等效冒烟（推荐）：提问成功渲染表；追问带同一 `session_id`；批准/拒绝后回执；追踪面板可打开。
3. 回归：若未改后端则不必因本变更重跑全量 pytest；若误改 API 则按项目规则跑相关测试。
4. 禁止用真实模型刷评测来「证明前端」；前端验收优先用 mock 或响应夹具。

## Risks / Trade-offs

- **[Risk] 误改后端迁就前端** → 规格写死现有路由与字段；审核检查 `api.py` 无行为变更。
- **[Risk] 做成聊天产品** → Non-goal 与场景明确禁止会话库/历史侧栏 CRUD。
- **[Risk] shadcn AI Elements 与非流式后端不匹配** → 只借布局；数据层自写 fetch JSON。
- **[Trade-off] 双前端并存一段时间** → 验收前保留 `static/index.html`，避免演示中断。
- **[Trade-off] 直查 UI 不做** → 直查已有 HTTP；本变更对齐「现有界面能力」，避免范围膨胀。

## Open Questions

无阻塞 P0。下列非 P0 已在实现期决定（见 Implementation Notes）：

1. 演示用 Vite `npm run dev`，暂不挂载 `web/dist`。
2. 批准默认 AlertDialog 二次确认；拒绝不二次确认。


## Implementation Notes（实现期）

### 审核门

- **2.1 审核通过（2026-12-14，全栈资深开发专家）：** 调研表在 design.md；直查表单非必达；开发期用 Vite 代理且不加 CORS；可开始实现，无需再等用户确认。

### 非 P0 实现决定

1. **演示方式：** 开发/演示用 Vite `npm run dev`（代理到 FastAPI）；暂不由 FastAPI 挂载 `web/dist`（验收前原生 `GET /` 仍返回 `static/index.html`）。
2. **批准二次确认：** 批准默认弹出 AlertDialog；拒绝不弹二次确认。
3. **session_id 归属：** 由前端生成并持有；切换角色/卖家时更换；不以 `POST /ask` 响应中的 `session_id` 覆盖已发送的会话（与原生页一致）。
4. **直查表单：** 不做 `POST /metrics/query` UI（非必达）。
5. **CORS：** 不加；开发代理覆盖 `/ask`、`/tickets`、`/traces`、`/analyses`。

### 验收记录（实测）

时间：2026-12-14 00:15 前后（香港时间）。未调用真实大模型 key；未跑 followup / 正式库 100 题 / 分析执行评测。

| 项 | 结果 |
| --- | --- |
| `npm run build`（`tsc -b && vite build`） | 通过 |
| `npm test`（vitest + 响应夹具/mock） | 实现阶段 **10 passed**；独立复核后 **11 passed**（新增指定 trace_id 查询） |
| 问数夹具渲染 answer / assumptions / SQL / 结果表 | 通过 |
| 分析夹具渲染 findings / suggestions / 审批卡 | 通过 |
| 批准请求体含 decision/note/role/seller_id，展示回执 | 通过 |
| 拒绝请求体含 decision/role/seller_id，展示回执 | 通过 |
| 追踪面板展示 GET 摘要 | 通过 |
| 追问复用同一 session_id | 通过 |
| 切换卖家后 session_id 改变 | 通过 |
| `static/index.html` 仍在；相对 HEAD `624bfba` 未改 | 通过 |
| `src/ecommerce_ops_agent/api.py` 未改 | 通过 |
| 提交 / 推送 | **未做** |
| 独立复核 | 通过。补上指定 trace_id / analysis_id 查询；进度文档标题前的误插入行已删除 |
| 归档 | 验收通过后按项目惯例归档 |

6. **指定追踪编号：** 原生页在没有最近一次 id 时可用 prompt 输入 `trace_id` / `analysis_id`。独立复核发现新前端只能看最近一次，已补可选输入框，填写优先，留空则用最近一次。这是对齐现有样例页能力，不新增接口。
