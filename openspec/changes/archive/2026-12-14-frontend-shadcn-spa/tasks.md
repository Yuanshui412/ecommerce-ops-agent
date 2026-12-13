## 1. 规划与文档（本阶段）

- [x] 1.1 完成交互调研：同类产品文档/界面说明实际打开核对，写入 design 调研表
- [x] 1.2 撰写 proposal / design / 增量 specs / tasks
- [x] 1.3 更新 `docs/技术选型.md` 前端相关表述（总览表、第 7 节、第 11 节依赖、修订记录）
- [x] 1.4 更新 `docs/项目进度.md`（UTF-8 BOM + CRLF）
- [x] 1.5 运行 OpenSpec validate；不实现前端、不改后端、不提交、不推送、不调用模型

## 2. 审核门（实现前）

- [x] 2.1 「全栈资深开发专家」审核本变更 proposal/design/调研表与接口对应
- [x] 2.2 审核通过前不得创建 `web/` 工程、不得改 `static/index.html`、不得改 API 语义

## 3. 前端工程脚手架（审核通过后）

- [x] 3.1 创建 `web/`：Vite + React + TypeScript + Tailwind；初始化 shadcn/ui
- [x] 3.2 配置开发代理到 FastAPI；README/`web/README.md` 写明启动方式（后端 + 前端）
- [x] 3.3 定义与 `AskRequest` / 响应字段对齐的 TypeScript 类型（字段以 `api.py` 为准）

## 4. 页面与能力覆盖

- [x] 4.1 上下文条：角色、卖家、基准日；商家未填卖家时前端提示且不发送（后端仍返回 400）
- [x] 4.2 composer + 当前 session 线程；生成/保持 `session_id`；切换角色或卖家时更换 session
- [x] 4.3 助手结果卡：回答、assumptions、SQL、结果表、findings、suggestions
- [x] 4.4 审批卡片：展示 action/payload/依据；批准/拒绝 + 可选备注；展示回执（wrote/message）
- [x] 4.5 追踪：基于最近一次 `trace_id`/`analysis_id` 调用 GET 接口并在面板展示摘要
- [x] 4.6 多轮：同一 session 发送「那 6 月呢」类追问，界面展示新一轮结果
- [x] 4.7 文案与非目标：无图表；无完整历史会话侧栏；无淘宝/天猫已同步表述

## 5. 验收与收尾（实现阶段）

- [x] 5.1 按 design D8 跑手工清单；记录实测结果（不含编造正确率）
- [x] 5.2 确认 `static/index.html` 仍在；确认未改后端行为；确认商家范围与审批仍由后端强制
- [x] 5.3 更新 `docs/项目进度.md`；OpenSpec 归档流程按项目惯例在验收后执行
- [x] 5.4 未获用户明确要求前不提交、不推送

## 规划阶段完成标准

- [x] 调研表含项目名、链接、文档、借鉴点，且链接已实际打开
- [x] 提案 proposal/design/tasks/增量 specs 已写入
- [x] 技术选型前端决定已落盘
- [x] OpenSpec validate 通过
- [x] 未实现业务前端、未改后端、未提交推送、未调用模型

## 实现阶段完成标准（截至验收记录）

- [x] `web/` 可 `npm run build` 通过
- [x] vitest 夹具验收：实现阶段 10 passed，独立复核后 11 passed（未调用真实模型）
- [x] `static/index.html` 保留；`api.py` 无行为变更
- [ ] 变更归档（验收通过后按项目惯例归档）
