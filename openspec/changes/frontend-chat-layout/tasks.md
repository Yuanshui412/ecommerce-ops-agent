## 1. 规划与文档（本阶段）

- [x] 1.1 阅读当前 `web/src` 页面（App、ContextBar、ResultCard、MessageThread、Composer、ApprovalCard、TracePanel），列出直接暴露的开发信息与次要标签
- [x] 1.2 阅读已归档 `openspec/changes/archive/2026-12-14-frontend-shadcn-spa` 的 proposal/design/tasks/spec 与 `docs/项目进度.md` 前端部分（不修改归档文件）
- [x] 1.3 交互调研：三栏聊天布局、右侧详情面板、调试信息按需展开；逐个打开核对链接，写入 design 调研表
- [x] 1.4 撰写 proposal / design / tasks / 增量 specs
- [x] 1.5 更新 `docs/项目进度.md`（UTF-8 BOM + CRLF，标题保持第一行）
- [x] 1.6 运行 `openspec validate --strict`；不实现前端、不改 `web/`、不改后端、不提交、不推送、不调用模型

## 2. 审核门（实现前）

- [x] 2.1 审核本变更 proposal/design/调研表/内容划分与接口对应
- [x] 2.2 审核通过前不得修改 `web/`、`static/index.html`、后端与已归档变更

## 3. 三栏布局（审核通过后）

- [x] 3.1 页面改为三栏：左栏当前角色与范围（角色、卖家 ID、可选基准日），中栏聊天，右栏详情默认收起
- [x] 3.2 左栏移除 session 徽标与 session 说明；角色选项显示中文，不带英文原值
- [x] 3.3 中栏：顶部只放右栏开关图标；问答轮次为用户气泡 + 助手回答；底部固定输入框；移除页头说明段、状态行、输入框下方说明
- [x] 3.4 窄屏时左栏与右栏改为 Sheet，中栏保持主视图
- [x] 3.5 按需添加 shadcn `sidebar` 等现成组件，不自研组件库

## 4. 内容划分

- [x] 4.1 中栏助手回答只显示 `answer`/`clarification`、findings 的 statement、suggestions 的 text；移除分区标题与内部字段行
- [x] 4.2 审批卡片留在对话内：中文动作名、依据摘要、可读 payload 字段、中文状态、备注、批准（二次确认）/拒绝、一行回执；不显示 payload JSON 与回执 JSON
- [x] 4.3 右栏详情显示选中轮次（默认最近一轮，点击某轮切换）：结果表与审批内容明细
- [x] 4.4 右栏内「调试」折叠区默认折叠：SQL、口径/假设、status/route/fail_stage/retries、trace_id/analysis_id/query_trace_ids、findings 与建议内部字段、审批与回执原始 JSON、session_id、指定 id 查询、追踪摘要
- [x] 4.5 提问与追问不自动展开右栏或调试区

## 5. 行为保持

- [x] 5.1 `session_id` 仍由前端持有；切换角色或卖家时更换并清空对话与右栏详情
- [x] 5.2 商家未填卖家时就近提示且不发送
- [x] 5.3 审批请求体仍含 decision/note/role/seller_id；不提供跳过审批入口
- [x] 5.4 文案不出现「已同步淘宝/天猫/线上店铺」；不做图表与历史会话列表

## 6. 验收与收尾（实现阶段）

- [x] 6.1 按 design D6 改写/新增 vitest 夹具测试并运行；记录实测通过数（不调用真实模型）
- [x] 6.2 `npm run build` 通过
- [x] 6.3 HTTP 冒烟：开发页 200、代理 404 行为一致、后端 `GET /` 仍为原生页
- [x] 6.4 确认只改 `web/` 与文档；`src/`、`static/index.html`、已归档变更未改
- [ ] 6.5 更新 `docs/项目进度.md`；验收后按项目惯例归档
- [x] 6.6 未获用户明确要求前不提交、不推送

## 规划阶段完成标准

- [x] 调研表含项目名、链接、参考文档、借鉴点，且链接已实际打开；未能核对的来源已注明
- [x] proposal/design/tasks/增量 specs 已写入
- [x] `docs/项目进度.md` 已记录新变更已写提案、尚未实现
- [x] OpenSpec validate 通过
- [x] 未实现前端、未改 `web/`、未改后端、未提交推送、未调用模型
