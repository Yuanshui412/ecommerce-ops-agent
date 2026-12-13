## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: 前端工程与 shadcn 组件优先
系统 SHALL 在独立前端目录中使用 shadcn/ui（及项目选定的 Vite/React/TypeScript 工具链）构建正式界面；优先组合现成 shadcn 组件（如 Card、Table、Button、Select、Textarea、Alert Dialog、Sheet），MUST NOT 自研平行组件库。结构化指标直查接口 `POST /metrics/query` 可存在于后端，但本前端变更 MUST NOT 将直查调试表单列为验收必达项。

#### Scenario: 结果表与审批使用现成组件
- **WHEN** 界面渲染问数结果表或待审批执行单
- **THEN** 使用 shadcn Table/Card（或同类现成组件）展示，而不是项目内自研的另一套基础组件体系

#### Scenario: 直查表单非必达
- **WHEN** 进行本前端变更验收
- **THEN** 即使界面未提供 `POST /metrics/query` 表单，只要 FR-14 能力与多轮追问已覆盖，不得仅因缺少直查表单判定失败
