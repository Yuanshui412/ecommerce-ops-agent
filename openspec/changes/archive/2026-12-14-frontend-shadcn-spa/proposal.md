## Why

第十节可选任务（10.1 多轮对话、10.2 结构化指标直查）已验收归档，但对外演示界面仍是 `static/index.html` 原生单页：信息层次弱、组件不可复用，也不符合前后端分离的常见交付形态。用户已决定在第十节完成后，用 shadcn 把前端重写成正式、完整的独立界面；本变更只做该前端改造的规划与规格，实现须在提案审核通过后开始。

## What Changes

- 将前端从「FastAPI 托管的原生 HTML 单页」升级为独立前端工程（Vite + React + TypeScript + shadcn/ui），单独目录，经 HTTP 调用现有后端。
- 新界面覆盖现有样例页已具备的能力，并接上第十节完成后的多轮追问：角色/卖家选择、提问、回答/口径/SQL/结果表/分析结论/建议、审批卡片（批准/拒绝与回执）、追踪摘要查看、同 session 多轮追问（如「那 6 月呢」）。
- **继续沿用现有接口，不为换前端改后端行为：** `POST /ask`、`POST /tickets/{id}/decision`、`GET /tickets/{id}`、`GET /traces/{trace_id}`、`GET /analyses/{analysis_id}`。
- 更新 `docs/技术选型.md` 第 7 节及相关总览/依赖表述，记录「前后端分离 + shadcn」这一已决定事项；不改 `docs/PRD.md`、`docs/项目设计.md`，不改已归档 OpenSpec。
- 新前端验收前保留 `static/index.html`；验收通过后再决定是否停止以原生页作为主演示入口（规划阶段不删除）。
- **不做：** 图表/BI、完整历史会话产品、登录账号体系、改 Olist 原始数据、跳过审批、为前端新增业务接口或改写后端语义。

## Capabilities

### New Capabilities

<!-- 无新能力目录；前端交付落在 agent-interface 增量上 -->

### Modified Capabilities

- `agent-interface`: 将「简单原生单页」要求升级为独立 shadcn 前端工程，明确页面结构、现有 API 字段对应、多轮 session 行为、审批与追踪交互，以及验收方式；后端路由契约保持不变。

## Impact

- 文档：`docs/技术选型.md`（仅前端相关表述）、`docs/项目进度.md`、本变更 proposal/design/tasks/增量 specs。
- 代码（实现阶段，非本规划）：新建 `web/`（或等价）前端工程；不改 `src/ecommerce_ops_agent/api.py` 的请求/响应语义；保留 `static/index.html` 至新前端验收。
- API：无新路由要求；直查 `POST /metrics/query` 已存在，本变更界面**不强制**提供直查表单（非现有样例页能力）。
- 依赖（实现阶段）：Node.js + pnpm/npm、Vite、React、TypeScript、Tailwind、shadcn/ui 组件；后端 Python 依赖不变。
- 约束：商家范围与审批门仍由后端强制；文案不得出现「已同步淘宝/天猫/线上店铺」；正确率只写实测；规划阶段不实现、不提交、不推送、不调用真实模型评测。
