## Why

第一阶段（M1–M5）已归档验收，但 FR-15 多轮对话与结构化指标直查仍是已决定保留的可选 P1：现有 `POST /ask` 接受 `session_id` 却只回显，不保存上一轮意图，评测 followup（dev-q-086～090）因此无法按「那 2 月呢」类依赖上文作答；同时缺少按指标 ID 跳过自然语言理解的直查入口。本变更只规划这两项，不扩展更丰富的本地执行动作。

## What Changes

- 实现会话上下文（进程内）：按 `session_id` 保存上一轮成功解析的结构化意图中可复用字段；追问只覆盖用户改动的部分，未改字段从上一轮保留。
- 扩展意图路由：多轮合并后仍由系统填入 `scope`（role / seller_id）；模型不得改写商家范围；会话不得把卖家 A 的上文串到卖家 B。
- 新增结构化指标直查 HTTP 接口：入参为指标 ID + 时间/维度/过滤等，跳过自然语言意图理解，复用现有口径目录、问数校验、只读执行与商家范围；不另建第二套口径。
- 评测与单测：为 followup 086～090 接入真实多轮（或等价会话注入）；为会话范围隔离与直查路径补充不依赖大模型的确定性测试。规划阶段不跑会调用真实模型的评测。
- **不做：** PRD 3.3「更丰富的本地执行动作」；不改三份设计文档；不改已归档变更；不引入 MCP / 多 Agent / LangChain/LangGraph / 微调 / Graph RAG / 数据标注。

## Capabilities

### New Capabilities

<!-- 无新能力目录；会话与直查落在既有模块增量上 -->

### Modified Capabilities

- `intent-routing`: 增加多轮意图合并（FR-15）；明确 session 上下文不得成为 scope 来源。
- `agent-interface`: `session_id` 从回显升级为会话读写；新增结构化指标直查接口；界面可选透传 session。
- `query-engine`: 增加「由指标 ID 构造意图 → 既有问数流水线」的直查入口，与自然语言问数共用校验/执行/范围。
- `evaluation`: followup 题按多轮评测；直查路径可测；继续禁止虚构正确率；规划阶段不跑耗 key 的模型评测。

## Impact

- 代码：`api.py`、`pipeline/ask.py`、`intent/*`、新建会话模块、`query`/`analysis/fetch` 复用边界、`scripts/eval_query.py`、前端 session 透传；不改 Olist 导入与 merchant 执行白名单动作类型。
- API：`POST /ask` 行为扩展（同 session 可追问）；新增直查路由（建议 `POST /metrics/query`，最终路径在 design 锁定）。
- 数据：无新 schema 表（会话第一期仍内存，与已归档设计一致）；仍只写 `merchant`，不改 Olist。
- 依赖：无新框架依赖；仍用现有 FastAPI / Pydantic / sqlglot / 口径 YAML / OpenAI 兼容客户端。
- 约束：Olist CC BY-NC-SA 4.0；文案不写淘宝/天猫/真实店铺同步；正确率只写实测。
