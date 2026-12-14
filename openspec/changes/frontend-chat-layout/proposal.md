## Why

上次前端改造（已归档 `openspec/changes/archive/2026-12-14-frontend-shadcn-spa`）把现有界面能力接到了独立 shadcn 前端 `web/`，但页面仍按接口返回字段逐项铺开：页头有架构与数据来源说明；上下文条显示 session_id 徽标和「切换角色或卖家会更换 session」说明；页面上方有 trace_id / analysis_id 输入框、两个追踪按钮和 `status=… route=… session=…` 状态行；回答卡带 `status`、`route` 徽标，「口径 / 假设」「分析结论 findings」「建议 suggestions」等分区标题，findings 下方有 `metric_id=… value=… 时间=…`，建议下方有 `依据 findings: […]`、`ticket_id=…`；SQL 与结果表在有内容时默认展开；卡片底部显示 trace_id / analysis_id；审批卡直接展示 payload JSON 和回执 JSON；输入框下方有快捷键和写入范围说明。开发信息和用户信息混在一起，次要标签和说明文字偏多，看起来不像可正常对话的产品界面。

用户 2026-12-14 表示对当前前端不满意，并确认了目标：做成类似 Grok Bot 聊天的三栏界面——左边栏是当前角色与商家选择，中间是聊天框（提问、看回答、继续追问，审批卡片出现在对话里），右侧栏默认收起，展开后看详情；调试阶段给开发人员看的信息（SQL、指标口径、trace 等）可以保留，但默认收起、点开才显示；其余部分站在用户角度设计；整体简约，避免不必要的次要标签和说明，让布局本身传达信息。

本变更只做交互调研与 OpenSpec 规划，实现须在提案审核通过后开始。

## What Changes

- 将 `web/` 单栏页面改为三栏聊天布局：
  - **左栏（当前角色与范围）：** 角色选择、卖家 ID、可选基准日。不显示 session_id 徽标和 session 说明文字。左栏不是会话历史列表。
  - **中栏（聊天框）：** 当前 session 内的问答轮次（用户消息 + 助手回答），底部固定输入框。助手回答只放用户关心的内容：回答文本（含追问澄清、拒答说明）、分析结论、建议、对话内审批卡片及回执。
  - **右栏（详情，默认收起）：** 展开后显示当前选中轮次的用户详情（结果表、审批内容明细），以及默认折叠的「调试」区（SQL、口径/假设、trace 等）。
- 调试信息从主对话移入右侧详情栏的折叠「调试」区：默认收起，点击后展开。包括 SQL、口径/假设、status/route、trace_id、analysis_id、query_trace_ids、findings 的 metric_id/evidence_ids、建议的 kind/basis_finding_ids/ticket 内部字段、审批 payload 原始 JSON、回执原始 JSON、session_id、指定 trace_id / analysis_id 查询入口、追踪摘要。
- 去掉或收进调试区的次要标签与说明：页头架构/数据说明段、「回答」「口径 / 假设」「分析结论 findings」「建议 suggestions」「审批卡片」等分区标题、状态行、session 说明、输入框下方说明、空态里的 session 说明。
- **能力不减少：** 仍覆盖选角色与卖家、输入问题；回答、口径、SQL、结果表、分析结论和建议；审批卡片批准或拒绝并展示回执；查看追踪摘要（含指定 id）；同一 session 多轮追问。只是重新分配到三栏与折叠层级。
- **继续沿用现有接口，不改后端：** `POST /ask`、`POST /tickets/{id}/decision`、`GET /tickets/{id}`、`GET /traces/{trace_id}`、`GET /analyses/{analysis_id}`。
- **不做：** 图表/BI、完整历史会话产品（会话列表、跨会话历史库）、登录账号体系、改 Olist 原始数据、跳过审批、为前端新增或改写后端接口。

## Capabilities

### New Capabilities

<!-- 无新能力目录；布局调整落在 agent-interface 增量上 -->

### Modified Capabilities

- `agent-interface`：在保持现有界面能力与后端契约不变的前提下，规定三栏聊天布局、右侧详情栏默认收起、调试信息默认折叠，以及用户可见内容与调试内容的划分。

## Impact

- 文档：`docs/项目进度.md`、本变更 proposal/design/tasks/增量 specs。不改 `docs/PRD.md`、`docs/项目设计.md`、`docs/技术选型.md`，不改已归档 OpenSpec。
- 代码（实现阶段，非本规划）：只改 `web/src` 前端组件与前端测试；可能按需添加 shadcn `sidebar` 组件。不改 `src/` 后端，不改 `static/index.html`。
- API：无新路由，无字段变更。
- 约束：商家范围与审批门仍由后端强制；文案不得出现「已同步淘宝/天猫/线上店铺」；规划阶段不实现、不提交、不推送、不调用真实模型。
