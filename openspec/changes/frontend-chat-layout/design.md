## Context

- HEAD `2604f4e`（实现并归档前端改造：shadcn 独立前端）。`web/` 为 Vite + React + TypeScript + Tailwind + shadcn/ui；已安装组件：alert-dialog、badge、button、card、collapsible、input、label、scroll-area、select、separator、sheet、skeleton、sonner、table、textarea。
- 当前页面结构（读 `web/src/App.tsx` 与组件所得）：单栏 `max-w-5xl`。顺序为页头标题与说明段 → `ContextBar`（角色、卖家 ID、基准日、session 徽标与说明）→ trace_id / analysis_id 输入框与「查看问数追踪」「查看分析追踪」按钮及状态行 → `MessageThread`（用户气泡 + `ResultCard`）→ 底部 `Composer` → `TracePanel`（右侧 Sheet，JSON 原文）。
- 当前直接暴露的开发信息：
  - `ContextBar`：`当前 session` + session_id 徽标；「切换角色或卖家会更换 session，避免串范围。」
  - `App` 顶部：`trace_id（可选）`、`analysis_id（可选）` 输入框和两个按钮；状态行 `status=… route=… session=…`。
  - `ResultCard`：标题「回答」旁 `status`、`route` 徽标；「口径 / 假设」列表，空时显示「无」；「分析结论 findings」标题，findings 下 `metric_id=… value=… 时间=…`；「建议 suggestions」标题，建议显示 `kind` 原值，下方 `依据 findings: […]`、`ticket_id=… · status=…`；SQL 折叠块在有 SQL 时 `defaultOpen`；结果表折叠块在有列时 `defaultOpen`；底部 `trace_id: … · analysis_id: …`。
  - `ApprovalCard`：标题 `执行单 #id · action_type`；`status` 原值徽标；payload JSON 原文；处理后的说明「状态已更新为 …；拒绝不写库，批准仅写本地商家库。」；回执里再放一份回执 JSON。
  - `TracePanel`：描述「来自 GET /traces/{id} 或 GET /analyses/{id} 的摘要字段」，内容为 JSON 原文。
- 当前次要标签与说明文字：页头「独立 shadcn 前端，经现有 HTTP 接口调用后端……」整段；空态「在下方输入问题开始。同一浏览会话内可多轮追问；不做跨会话历史库。」；输入框下方「Ctrl/Cmd + Enter 发送。数据为 Olist 公开数据集；批准只写本地商家库，不会同步任何电商平台。」
- 用户已确认的目标：三栏，类似 Grok Bot 聊天；左栏当前角色与商家选择；中间聊天框；右侧栏默认收起、展开看详情；调试信息默认收起、点开才显示；其余站在用户角度；简约，少次要标签与说明，让布局本身传达信息。
- 权威顺序：`docs/PRD.md` → `docs/项目设计.md` → `docs/技术选型.md` → 本变更。PRD FR-14 规定界面能力与非目标，未锁定单栏布局，本变更不改 PRD/项目设计/技术选型。

## Goals / Non-Goals

**Goals:**

- 交付可审核的三栏聊天布局交互调研与 OpenSpec 规划。
- 锁定页面分区、默认收起规则、用户可见内容与调试折叠内容的划分、接口对应与验收方式。

**Non-Goals:**

- 本阶段不改 `web/`、不改后端、不改 `static/index.html`、不改已归档变更、不提交、不推送、不调用真实模型。
- 不做图表/BI、不做可翻阅的历史会话产品、不做登录。
- 不为布局新增业务 API，不改审批规则，不改 Olist。

## Research Notes（本次已实际打开核对，2026-12-14）

借鉴只限布局、信息层次、提问与结果展示、审批操作、追踪查看；不引入参考产品的额外功能。

| 参考 | 链接（已打开，HTTP 200） | 参考的设计或文档 | 准备借鉴的具体交互 | 明确不借鉴 |
| --- | --- | --- | --- | --- |
| shadcn/ui Chat（AI Elements） | https://ui.shadcn.com/docs/ai-elements/base/chat | Chat：Message Scroller / Message / Bubble / Prompt Input | 中栏是对话线程；每轮是一个 Message；用户消息作为滚动锚点，新问题落在靠上位置、回复在其下展开；输入区是底部 Prompt Input | 不强制流式打字机 |
| shadcn/ui Sidebar | https://ui.shadcn.com/docs/components/base/sidebar | Sidebar 组件文档：「A composable, themeable and customizable sidebar component」「A sidebar that collapses to icons」 | 左栏用可组合侧栏承载当前角色与范围；可折叠以给中栏留空间 | 不做导航菜单、项目切换、会话列表 |
| shadcn/ui Collapsible | https://ui.shadcn.com/docs/components/base/collapsible | Collapsible：「An interactive component which expands/collapses a panel」，示例为点击 Toggle details 展开 | 右栏内「调试」区用 Collapsible，默认收起，点击才展开 | — |
| shadcn/ui Trace | https://ui.shadcn.com/docs/components/base/trace | Trace：「A line can expand to show more detail」；「Use Trace for the steps an agent takes… Use Message for its reply」 | 追踪/调试步骤与助手回复分开呈现：回复在消息里，执行细节放可展开的行，而不是混在回答中 | 不引入推理过程、工具调用展示等本项目没有的内容；实现阶段可不安装该组件，用 Collapsible 达到同样效果 |
| Vercel AI SDK UI Chatbot | https://ai-sdk.dev/docs/ai-sdk-ui/chatbot （原 sdk.vercel.ai 链接已跳转到此） | Chatbot：`useChat` 管理 messages / status / error / input | 请求中禁用输入与发送、错误就近显示；消息列表与输入状态分开 | 不接 AI SDK 流式传输；后端仍一次请求一次 JSON |
| LangSmith View traces | https://docs.langchain.com/langsmith/view-traces | View traces：点击一行打开侧栏；侧栏分 Trajectory（对话层）与 Details（调试层：输入、输出、耗时、错误、元数据） | 详情在侧栏查看；对话内容与调试细节分层，调试信息作为单独一层而不是主回答 | 不做完整可观测产品、过滤、线程列表 |
| Dify Run History | https://docs.dify.ai/en/cloud/use-dify/debug/history-and-logs | Run History：一次运行点开后分 Result（用户看到的最终输出）、Detail（输入输出与系统元数据）、Tracing（执行过程） | 用户看到的结果与执行细节（追踪）分开；追踪归入调试层 | 不做运行历史列表、节点级追踪 |
| Dify Logs | https://docs.dify.ai/en/cloud/use-dify/monitor/logs | Logs：Inspect a Conversation，悬停回答后可看 token/耗时，并打开该回答背后的日志与 trace | 调试信息依附在某一轮回答上、按需打开，而不是默认摊开 | 不做反馈评分、标注、日志导出 |
| Claude Artifacts | https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them | Claude Help Center：「It opens beside your conversation」 | 详情在对话旁边的面板打开，对话本身保持为主区 | 不做 artifact 编辑、分享、模板 |

未能核对、因此不作为来源的：

- Grok Bot：用户以「你当前 grok bot 的聊天」为参照。检索到的是第三方课程页（403）和非官方页面，没有找到可核对的官方布局文档。三栏划分以用户确认的理解为准，不引用这些页面。
- 上次引用的 Dify Chat Interface（DeepWiki）：本次请求返回 HTTP 429，未能再次打开，不列入本次来源。
- OpenAI「Introducing canvas」可打开，但原文只说「opens in a separate window」，没有说明位于对话右侧，因此不作为右侧栏依据。

## Decisions

### D1 页面三栏分区

```
+----------------+----------------------------------+---------------------+
| 左栏：当前角色  | 中栏：聊天框                       | 右栏：详情（默认收起） |
|                |                                  |                     |
| 角色           |  用户消息（右对齐）                 |  结果表              |
| 卖家           |  助手回答                          |  审批内容明细         |
| 基准日（可选）  |    结论 / 建议                     |  > 调试（默认折叠）   |
|                |    [审批卡片：批准 / 拒绝]          |    SQL / 口径 / trace |
|                |                                  |                     |
|                |  [ 输入框                    发送 ] |                     |
+----------------+----------------------------------+---------------------+
```

- **左栏：** 角色选择（显示「运营」「商家」，不带 `ops`/`merchant` 英文）、卖家 ID、可选基准日。商家未填卖家时在输入框旁就近提示。左栏顶部可只放简短产品名，不放说明段。左栏不加「角色」「当前角色」以外的解释文字；字段本身的标签保留（可访问性需要）。
- **中栏：** 顶部一条窄栏，只放右侧详情栏的展开/收起图标按钮（带 aria-label，不显示文字标签）。主体为当前 session 的问答轮次：用户消息右对齐气泡；助手回答为左对齐纯文本块，不套带标题的大卡片。底部固定输入框，请求中禁用发送；快捷键沿用 Ctrl/Cmd + Enter，但不再用文字说明。
- **右栏：** 默认收起（宽度为 0，中栏占满剩余空间）。展开后显示「当前选中轮次」的详情；默认选中最近一轮，点击某轮回答即切换到该轮。右栏内下方为「调试」折叠区，默认折叠。
- **窄屏：** 左栏和右栏改为可打开的 Sheet（已安装），中栏聊天保持主视图。
- 面板宽度是否可拖动不作为要求；如需可加 shadcn Resizable，属实现细节。

### D2 默认收起规则

1. 首次进入页面：右栏收起，调试区折叠。
2. 提问、收到回答、继续追问：不自动展开右栏，不自动展开调试区。
3. 用户点击右栏开关后展开；再次点击收起。展开状态在同一浏览会话内保持，直到用户收起。
4. 调试区只在右栏已展开时可见；每次打开右栏时调试区回到折叠状态，或保持用户上次选择均可，但初始必须折叠。实现阶段取「打开右栏时调试区折叠」，更符合「默认收起」。
5. 审批操作不依赖右栏：批准、拒绝和回执都在对话内完成。

### D3 用户可见内容 vs 调试折叠内容

| 内容 | 来源字段 | 位置 | 呈现方式 |
| --- | --- | --- | --- |
| 用户问题 | 本轮输入 | 中栏 | 右对齐气泡 |
| 回答 | `answer`，无则 `clarification` | 中栏 | 纯文本，保留换行 |
| 追问澄清 | `clarification` | 中栏 | 作为助手回答显示 |
| 失败 / 拒答 / 不支持说明 | `answer`，`status` 非 ok | 中栏 | 显示后端给出的说明文本；不显示 `status`、`fail_stage` 原值 |
| 分析结论 | `findings[].statement` | 中栏 | 结论列表，不加「分析结论 findings」标题 |
| 建议 | `suggestions[].text` | 中栏 | 建议列表，不加「建议 suggestions」标题，不显示 `kind` |
| 审批卡片 | `tickets[]`：`action_type`、`basis_summary`、`payload`、`status` | 中栏，对应对话轮次内 | 动作类型显示为中文名称（title_draft 标题草稿、price_plan 价格方案、mark_followup 标记跟进、action_item 待办事项）；依据摘要；payload 以可读字段列出（如草稿内容、建议价格、对象）；状态显示为中文（待批准 / 已执行 / 已拒绝等）；可选备注；批准 / 拒绝按钮；批准保留二次确认 |
| 审批回执 | decision 响应 `message`、`wrote`、`ticket.status` | 中栏，卡片内 | 一行回执文字（如「已写入本地商家库；未同步任何电商平台」「已拒绝，未写库」），不显示回执 JSON |
| 结果表 | `columns`、`rows` | 右栏详情 | shadcn Table；无表格时不显示空提示 |
| 审批内容明细 | `tickets[].payload` | 右栏详情 | 可读字段列表；原始 JSON 放调试区 |
| SQL | `sql` | 右栏调试区 | 等宽文本 |
| 口径 / 假设 | `assumptions` | 右栏调试区 | 列表（样例为「口径：gmv」「时间：2018-07」类口径说明，按用户要求归入调试） |
| 状态与路由 | `status`、`route`、`fail_stage`、`retries`、`blocked_ungrounded` | 右栏调试区 | 字段名 + 值 |
| 追踪编号 | `trace_id`、`analysis_id`、`query_trace_ids` | 右栏调试区 | 字段名 + 值 |
| findings 内部字段 | `metric_id`、`value`、`time_range`、`evidence_ids` | 右栏调试区 | 按结论逐条列出 |
| 建议内部字段 | `kind`、`basis_finding_ids`、`ticket_id`、`ticket_status` | 右栏调试区 | 按建议逐条列出 |
| 审批原始数据 | ticket `payload` JSON、decision 回执 JSON、`execution_result` | 右栏调试区 | JSON |
| 会话编号 | `session_id` | 右栏调试区 | 字段名 + 值 |
| 指定编号查追踪 | 输入 trace_id / analysis_id | 右栏调试区 | 两个输入框与查询按钮，填写优先，留空用该轮（或最近一次）id |
| 追踪摘要 | `GET /traces/{id}`、`GET /analyses/{id}` | 右栏调试区 | 摘要以字段列表展示，原始 JSON 可再折叠 |

去掉的说明文字：页头架构/数据说明段、session 切换说明、状态行、「回答」「口径 / 假设」「分析结论 findings」「建议 suggestions」「审批卡片」等分区标题、空态里的 session/历史库说明、输入框下方快捷键与写入范围说明。空态只保留一句简短占位（如「输入问题开始」）或不显示文字。

保留的必要提示：商家未填卖家的提示；请求失败的错误提示；批准二次确认里「写入本地商家库，不会同步任何电商平台」的一句说明（这是审批决定前的必要告知，不是次要说明）。

### D4 接口对应（沿用，不改后端）

- `POST /ask`：请求 `question`、`role`、`seller_id?`、`session_id?`、`as_of_date?`。响应按 route 取字段，缺失字段降级不显示。`session_id` 仍由前端生成并持有，切换角色或卖家时更换并清空当前对话与右栏详情。
- `POST /tickets/{id}/decision`：请求 `decision`、`note?`、`role`、`seller_id`；响应回执在对话内审批卡片显示。
- `GET /tickets/{id}`：不作为主路径，保留可用。
- `GET /traces/{trace_id}`、`GET /analyses/{analysis_id}`：从右栏调试区触发，结果显示在调试区内，不再弹出独立 Sheet（能力不变，位置改变）。

### D5 组件（shadcn 优先）

- 左栏：shadcn `Sidebar`（按需安装）或等价的固定宽度栏 + `Select`、`Input`、`Label`。
- 中栏：现有 `ScrollArea`、`Textarea`、`Button`；对话气泡可用现有样式。
- 右栏：固定宽度栏（窄屏用 `Sheet`）；调试区用已安装的 `Collapsible`；结果表用 `Table`。
- 审批：现有 `Card`、`Button`、`AlertDialog`、`Input`。
- 不自研平行组件库，不引入第二套设计系统。

### D6 验收方式（实现阶段执行；规划阶段只定义）

1. 前端组件测试（vitest + Testing Library + 响应夹具/mock `@/lib/api`），不调用真实模型：
   - 初始渲染：存在左栏角色与卖家控件、中栏输入框；右栏详情不可见；页面上不出现 session 徽标、trace_id 输入框、状态行。
   - 问数夹具：中栏显示回答；默认看不到 SQL、口径、trace_id；展开右栏后看到结果表，调试区仍折叠；展开调试区后看到 SQL、口径、trace_id。
   - 分析夹具：中栏显示结论与建议文本，不显示 `metric_id=`、`依据 findings`、`executable`；审批卡片在对话内；批准/拒绝请求体仍含 decision/role/seller_id，回执文字显示，回执 JSON 默认不可见。
   - 调试区内按指定 trace_id / analysis_id 查询，调用对应 GET 并展示摘要。
   - 追问复用同一 session_id；切换卖家后 session_id 改变并清空对话。
2. 构建：`npm run build` 通过。
3. HTTP 冒烟（不调用模型）：Vite 开发页返回 200；经代理访问不存在的 `/traces/...` 返回 404；后端 `GET /` 仍返回原生页。
4. 代码范围：`git diff` 确认只改 `web/` 与文档，`src/`、`static/index.html`、已归档变更未改。
5. 视觉：由用户在浏览器中查看三栏与简约程度；实现阶段可附截图，但不以此替代上述测试。
6. 不因本变更重跑全量 pytest 或正式库 100 题（不改后端与共享查询逻辑）。

## 非 P0 决定（规划期）

1. **结果表放右栏详情：** 用户说右侧栏展开看详情，结果表属于回答的明细数据；用户最关心的数字通常已在回答文本中。若后续用户希望结果表直接出现在对话里，只需调整位置，不影响接口。
2. **口径/假设归入调试：** 用户明确把「指标口径」列为调试信息。
3. **findings 的 statement 和 suggestions 的 text 属于用户内容**，其 metric_id、evidence_ids、kind、basis_finding_ids 等内部字段归入调试。
4. **追踪从顶部工具条和独立 Sheet 移到右栏调试区**，包括指定 id 查询；保留能力，减少主界面元素。
5. **调试区按轮次组织：** 右栏显示选中轮次，默认最近一轮；多轮时点击某轮回答切换。
6. **状态原值不面向用户：** 失败时中栏显示后端说明文本，`status`/`route`/`fail_stage` 放调试区。
7. **基准日留在左栏：** 它是提问范围的一部分，属于上下文而非调试。
8. **不更新 `docs/技术选型.md`：** 技术栈与前后端分离决定不变，只调整布局。

## Risks / Trade-offs

- **[Risk] 把用户需要的信息也藏起来** → D3 明确结论、建议、审批与回执留在对话；结果表在右栏一层即可看到，不在调试折叠内。
- **[Risk] 右栏默认收起导致结果表不易发现** → 中栏顶部保留右栏开关图标；如用户反馈需要，可改为回答下方一个「详情」入口，属实现细节。
- **[Risk] 误改后端** → 规格写明沿用现有接口；验收检查 `src/` 无改动。
- **[Risk] 左栏被做成会话历史列表** → Non-goal 明确左栏只放当前角色与范围。
- **[Trade-off] 现有测试断言依赖旧标签与默认展开** → 实现阶段同步改写前端测试，断言改为新的可见性规则。

## Open Questions

无阻塞 P0。待审核确认：D3 中结果表放入右栏详情而非对话内（非 P0 决定 1）。

## 审核记录（2026-12-14，香港时间）

审核通过，可以开始实现。

- 三栏划分符合用户已确认的理解：左栏当前角色与商家选择，中栏聊天，右栏默认收起后展开看详情。
- 调试信息默认折叠，其余按用户角度呈现。结果表放在右栏详情、不放进调试折叠，接受为非 P0 决定。findings 的 statement 本身是带数字的结论文本，把 metric_id、value 等字段放进调试区不会把用户要看的结论藏掉。
- 调研链接抽查通过：shadcn/ui Trace、shadcn/ui Sidebar、Claude Artifacts（原文为 opens beside your conversation）、Dify Run History（Result 与 Detail / Tracing 分开）。
- 审核时发现 proposal、design、tasks、增量 spec 里的行内代码被写成了反斜杠加反引号。已去掉这些反斜杠，未改方案内容。修正后 openspec validate frontend-chat-layout --strict 仍通过。
- 不改后端，不改已归档变更，不调用真实模型。
