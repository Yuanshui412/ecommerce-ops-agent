# agent-interface Specification

## Purpose
提供 FastAPI 结构化接口与从简问答界面，支撑角色选择、提问、结果展示、审批决定与追踪摘要查看。
## Requirements
### Requirement: 提问接口
系统 SHALL 提供 `POST /ask`（或等价）接口，入参至少包括 question、role、可选 seller_id、可选 session_id、可选 as_of_date。当提供 session_id 时，系统 MUST 在该会话下读取/写入可复用的上一轮意图（见 intent-routing 多轮合并），不得仅回显 session_id 而不保存上下文。出参 MUST 能表达：status、route、answer、metrics、assumptions、time_range、scope、可选 sql 与结果表、可选 findings/suggestions/tickets、可选 clarification/caveats，以及 trace_id 和/或 analysis_id；若请求含 session_id，响应 MUST 回传同一 session_id。

#### Scenario: 问数请求返回可核对载荷
- **WHEN** 客户端对可支持的问数问题调用 /ask
- **THEN** 响应包含回答、口径相关字段、范围与 trace_id，并在成功时含结果数据

#### Scenario: 追问响应
- **WHEN** 问题触发 clarify
- **THEN** 响应 route 为 clarify，并包含 clarification 问题与选项，不含猜测业务数字

#### Scenario: 同 session 第二轮追问
- **WHEN** 客户端先以某 session_id 完成一轮可支持问数，再以同一 session_id 发送依赖上文的短追问
- **THEN** 系统基于保存的上一轮意图合并后作答或按规则 clarify，响应中的 session_id 与请求一致

### Requirement: 执行单决策接口
系统 SHALL 提供 `POST /tickets/{id}/decision`（或等价），入参含 decision=approve|reject 与可选 note。出参 MUST 返回 ticket 状态与可选 execution_result。

#### Scenario: 通过接口批准执行单
- **WHEN** 客户端对 pending_approval 票据提交 approve
- **THEN** 系统按审批-执行规则处理并返回更新后的 ticket 状态

### Requirement: 简单界面能力
界面 SHALL 以独立前端工程形式交付（推荐目录 `web/`，Vite + React + TypeScript + shadcn/ui），通过 HTTP 调用后端，而 MUST NOT 再把原生 `static/index.html` 作为唯一正式界面实现。界面 SHALL 支持：选择角色与卖家、输入问题、展示回答/口径/SQL/结果表/分析结论/建议；对可执行建议展示批准/拒绝控件并展示回执；查看某次请求的追踪摘要；在同一浏览会话内保持 `session_id` 以支持多轮追问（例如「那 6 月呢」）。切换角色或卖家时，界面 MUST 更换 `session_id`（或等价清空上文），避免跨商家范围复用会话。新前端验收完成前，仓库 MUST 保留 `static/index.html`；移除或停用原生页不得早于新前端验收。第一期 MUST NOT 要求图表 BI 或完整历史会话产品（不得做可翻阅的跨会话历史库/会话列表 CRUD）。界面与 API 文案 MUST NOT 出现「已同步淘宝/天猫/线上店铺」等表述。界面 MUST NOT 为了展示而要求后端新增业务路由或改变既有 `/ask`、`/tickets/{id}/decision`、`/tickets/{id}`、`/traces/{trace_id}`、`/analyses/{analysis_id}` 的语义。

#### Scenario: 界面完成审批闭环
- **WHEN** 用户在界面看到待审批建议并点击批准或拒绝
- **THEN** 界面展示决策后的状态与回执；批准则显示本地执行结果且表明写入本地商家库，拒绝则明确未改库

#### Scenario: 界面多轮追问
- **WHEN** 用户在同一界面会话中先问「2018年1月商品销售额」，再问「那2月呢？」或「那 6 月呢」
- **THEN** 第二次请求携带同一 session_id，界面展示基于上文合并后的问数结果或明确的追问/失败说明

#### Scenario: 独立前端调用既有接口
- **WHEN** 用户在新前端完成一次问数或分析提问
- **THEN** 浏览器仅通过既有 HTTP API 与后端交互，响应中的回答、口径、SQL、结果表或 findings/suggestions/tickets 按字段展示，且不依赖修改后端契约

#### Scenario: 切换卖家更换会话
- **WHEN** 用户在界面将商家卖家从 A 改为 B 后继续提问
- **THEN** 界面使用新的 session_id 发请求，不得把卖家 A 的会话上文带到卖家 B

#### Scenario: 新前端验收前保留原生页
- **WHEN** 新前端尚未验收通过
- **THEN** 仓库中仍存在 `static/index.html`，且 `GET /` 仍可返回该原生页（除非另有已审核变更明确改变挂载策略）

### Requirement: 角色选择而无登录体系
第一期 MUST NOT 实现完整登录与账号体系；角色与卖家由界面选择，后端仍 MUST 按所选范围强制过滤查询与约束本地写入。

#### Scenario: 切换商家卖家后范围生效
- **WHEN** 用户在界面将角色设为商家并选择某 seller_id 后提问
- **THEN** 后续问数与可执行写入均约束在该卖家范围

### Requirement: 结构化指标直查接口
系统 SHALL 提供结构化指标直查 HTTP 接口 `POST /metrics/query`，入参至少包括：metric_id（口径目录中的 id）、role、可选 seller_id、时间范围或表达式、可选 dimensions/filters/order_by/limit、可选 as_of_date。该接口 MUST 跳过自然语言意图理解，将入参映射为结构化意图后进入与自然语言问数相同的问数校验、只读执行、结果校验与商家范围强制逻辑；MUST 使用同一 YAML 口径目录，不得维护第二套指标定义。未知 metric_id、商家缺 seller_id、或数据不支持的指标 MUST 明确失败/拒答，不得编造数字。

#### Scenario: 按指标 ID 直查商品销售额
- **WHEN** 运营角色调用直查接口，metric_id=gmv，时间范围为 2018-07 完整月
- **THEN** 系统返回与口径目录一致的商品销售额结果、可核对 SQL 或等价执行信息，且未调用自然语言意图理解

#### Scenario: 商家直查强制卖家范围
- **WHEN** 商家角色带 seller_id=A 调用直查接口查询 gmv
- **THEN** 执行前校验与结果均限制在 seller_id=A；不得返回其他卖家数据

#### Scenario: 未知指标 ID
- **WHEN** 直查请求的 metric_id 不在口径目录中
- **THEN** 接口返回错误说明，不执行猜测性 SQL，不编造数值

### Requirement: 前端工程与 shadcn 组件优先
系统 SHALL 在独立前端目录中使用 shadcn/ui（及项目选定的 Vite/React/TypeScript 工具链）构建正式界面；优先组合现成 shadcn 组件（如 Card、Table、Button、Select、Textarea、Alert Dialog、Sheet），MUST NOT 自研平行组件库。结构化指标直查接口 `POST /metrics/query` 可存在于后端，但本前端变更 MUST NOT 将直查调试表单列为验收必达项。

#### Scenario: 结果表与审批使用现成组件
- **WHEN** 界面渲染问数结果表或待审批执行单
- **THEN** 使用 shadcn Table/Card（或同类现成组件）展示，而不是项目内自研的另一套基础组件体系

#### Scenario: 直查表单非必达
- **WHEN** 进行本前端变更验收
- **THEN** 即使界面未提供 `POST /metrics/query` 表单，只要 FR-14 能力与多轮追问已覆盖，不得仅因缺少直查表单判定失败

