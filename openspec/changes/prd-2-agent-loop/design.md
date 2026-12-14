## Context

本变更只规划 PRD 2.0 下一阶段，不写实现代码。依据顺序：

1. `docs/PRD-2.0.md`
2. `docs/项目设计-2.0.md`
3. `docs/技术选型-2.0.md`

旧版 `docs/PRD.md`、`docs/项目设计.md`、`docs/技术选型.md` 已过期，不作为依据，也不修改。本规划不改上述 2.0 文档，不改 `docs/项目进度.md`，不改已归档 OpenSpec，不改、不归档 `openspec/changes/frontend-chat-layout`，不动未提交的三栏前端改动。不提交，不推送。规划阶段不调用真实大模型。

当前代码事实（规划时核对，HEAD `2604f4e`）：

- 对外接口仍是 `POST /ask`、`POST /metrics/query`、`POST /tickets/{id}/decision`、`GET /tickets/{id}`、`GET /traces/{trace_id}`、`GET /analyses/{analysis_id}`。
- 意图路由枚举为 `query`、`analyze`、`clarify`、`unsupported`、`irrelevant`、`execute_followup`。`clarify`、`unsupported`、`irrelevant` 已在 `pipeline/ask.py` 直接返回。`execute_followup` 当前返回尚未实现的说明，不写库。
- 问数内部已把 SQL 生成重试和校验/执行修复重试分成两笔预算，各最多 2 次。分析结论合成 `MAX_SYNTH_RETRIES = 2`。
- 追踪表在 `agent_ops`：`query_traces`（含 `intent JSONB`）、`analysis_traces`、`execution_traces`、`eval_runs`。
- 口径目录在 `config/metrics.yaml`，由 `metrics/loader.py` 的 `load_metric_catalog` 加载。
- `web/package.json` 已有 shadcn，尚无 Recharts。
- 本机 PATH 上没有 `pi`。项目依赖中没有 Pi。

审核方已定为非 P0 的实现细节，直接写入本设计，不为此停下来：

1. 不新增图表专用接口字段作为必达。
2. Pi 包名和版本写规划时核对到的实际名称；核对不到则标成实现时再核对。
3. 「查指标口径」包装现有 YAML 口径目录，供 Pi 经本机 HTTP 调用，不新增面向浏览器的产品接口。
4. 「生成经营报告」入参是用户问题和周期；角色和卖家由服务端带入。
5. 报告图表与 ChatBI 同一规则。
6. 工具调用记录扩展现有 `agent_ops` 追踪。
7. `clarify`、`unsupported`、`irrelevant` 不启动 Pi，直接返回。

## Goals / Non-Goals

**Goals:**

- 受约束的领域 Agent：Pi 外层工具循环，只注册业务工具白名单，失败重试有上限。
- 意图识别和角色/卖家范围检查仍在进入工具之前，由现有 Python 路由完成。
- ChatBI：保留表格，用 shadcn 图表组件 + Recharts 补充图表。
- 对话内带图经营报告，不另做报表中心。
- 意图识别结果和工具调用记录可在现有追踪中查看。

**Non-Goals:**

- 不做 Multi-agent，不引入 LangGraph / LangChain，不引入 MCP，不改成 DeepSeek Harness 插件。
- 不做完整 BI 看板。
- 不做报告导出、定时生成、保存、分享。
- 不把批准、拒绝、写库做成工具。
- 不把意图识别做成模型可自由调用的工具。
- 不拆出单独的建议工具。
- 不修改 Olist 原始数据。
- 不把问数拆成另一个产品。

## Decisions

### 1. 铁律：Pi 选工具，Python 管真相与写库

Pi 只决定下一步调用哪个业务工具，并组织自然语言。口径校验、SQL 只读校验、商家范围、重试上限、待审批执行单生成和写库，都以 Python 服务返回的结构化结果为准。

自然语言组织不能覆盖结构化结果。回答中的数字、口径、结论依据和待审批内容必须能对上 Python 返回的结果，不能补造或改写。若 Pi 组织的文字与结构化结果冲突，对外回答以 Python 结构化结果为准。

批准、拒绝、写库不是工具，只走 `POST /tickets/{id}/decision`。业务工具不提供任何直接写库入口。可执行建议仍由现有逻辑在分析或报告结果里生成 `pending_approval` 执行单，不单独交给模型决定。没有「已批准」状态的执行单，写入路径直接拒绝。

### 2. 接入方式

```
浏览器（只调 FastAPI）
        │
        ▼
POST /ask
        │
        ▼
Python：意图识别 + 角色/卖家范围检查（scope 仅服务端按当前请求填入）
        │
        ├── clarify / unsupported / irrelevant ──► 不启动 Pi，直接返回
        │
        ├── execute_followup ──► 不启动 Pi，保持现有直接返回，不写库
        │
        └── query / analyze / report ──► Python 经 RPC 启动 Pi
                              │
                              │ Pi 只注册四个业务工具
                              │ 工具经本机 HTTP 调 Python
                              │ 每轮用户提问最多 8 次工具调用
                              ▼
                    Python 结构化结果为准
                              │
                              ▼
                    返回回答 + 表格/图表所用的已校验结果 + tickets
                              │
              用户批准/拒绝 ──┘  仅经 POST /tickets/{id}/decision
```

- 浏览器不直接连接 Pi。
- 前端继续只调用现有 FastAPI。
- Pi 可由 Python 服务通过 RPC 拉起。规划时对照的公开 RPC 方式是 `pi --mode rpc --no-session`，stdin/stdout 使用 JSONL，只按 LF 分行。实现时按实际安装版本的 RPC 文档再核对。
- 内部固定阶段保持不变。Pi 不改变问数、分析、审批和写入的内部顺序。

### 3. Pi 包名与版本

规划时在 npm 登记处核对到：

- 现行包名：`@earendil-works/pi-coding-agent`
- 该包登记处 latest：`1.10.0`（规划当日查询结果，不是本机已安装版本）
- 可执行名：`pi`，bin 指向 `dist/bundle/cli.js`
- 旧包名：`@mariozechner/pi-coding-agent`，登记处 latest 为 `0.73.1`
- 本机没有安装 `pi`，项目也没有 Pi 依赖

因此规划不锁定安装版本。实现时再核对本机实际安装的包名和版本，并核对该版本是否提供关闭内置工具、只保留扩展工具的参数。公开 CLI 说明中有 `--no-builtin-tools`（`-nbt`）、`--tools`、`--exclude-tools`、`--no-tools`。Pi 默认工具是 `read`、`bash`、`edit`、`write`。自定义工具通过扩展 `pi.registerTool()` 注册。实现时必须让模型只能看到四个业务工具，默认文件和命令工具不可被模型调用。不使用 MCP。

### 4. 业务工具白名单与本机 HTTP

模型只能看到并调用：

| 工具 | 注册名（规划用名，实现可保持） | 本机 HTTP | 作用 |
| --- | --- | --- | --- |
| 查指标口径 | `lookup_metric_catalog` | `POST /internal/agent-tools/metric-catalog` | 包装现有 YAML 口径目录，只读 |
| 问数 | `query_metrics` | `POST /internal/agent-tools/query` | 进入现有问数支路，只读取数 |
| 经营分析 | `analyze_ops` | `POST /internal/agent-tools/analyze` | 进入现有分析支路，可附带待审批执行单，不直接写库 |
| 生成经营报告 | `generate_ops_report` | `POST /internal/agent-tools/report` | 生成固定结构的带图报告，可附带待审批执行单，不直接写库 |

这些路径只给本机 Pi 调用，绑定回环地址。它们不是面向浏览器的产品接口，也不新增浏览器可调用的口径查询产品接口。「查指标口径」直接调用现有 `load_metric_catalog`，读取 `config/metrics.yaml`。

约束：

- 每个工具有固定输入输出。参数不合法就拒绝，不重试。
- 服务端为当前用户提问签发本轮 `turn_id`，并把当前请求的 `role`、`seller_id` 绑定到该轮。工具请求携带 `turn_id`。服务端按绑定范围执行，忽略并拒绝模型在工具参数里填写的 `role` 或 `seller_id`。
- 工具请求若来自非本机，或 `turn_id` 无效、已结束，直接拒绝。
- 建议包含在分析里，不另拆建议工具。

「生成经营报告」的模型可填入参只有用户问题和周期。角色和卖家由服务端从本轮绑定带入，模型不能填写。

### 5. 意图路由

意图识别放在进入工具之前，由现有 Python 路由完成，不作为模型可自由调用的工具。识别结果驱动后续是否启动 Pi。

- 新增报告相关路由 `report`。用户在对话中要求经营报告，例如「生成 2018 年 7 月的经营报告」，路由为 `report`，然后启动 Pi，由 Pi 调用「生成经营报告」。
- `query`、`analyze` 启动 Pi。
- `clarify`、`unsupported`、`irrelevant` 不启动 Pi，直接返回。
- `execute_followup` 不启动 Pi。当前实现对该路由返回尚未实现的说明。本阶段不把它改成批准、拒绝或写库工具，也不通过 Pi 执行审批。审批仍只走 `POST /tickets/{id}/decision`。

### 6. 重试与外层上限

| 范围 | 上限 |
| --- | --- |
| 问数 SQL 生成 | 最多重试 2 次 |
| 问数校验或执行失败后的修复 | 最多重试 2 次，与生成预算分开 |
| 分析结论合成 | 最多重试 2 次 |
| 其他工具（查指标口径、生成经营报告的可恢复失败） | 最多重试 2 次，且只重试可恢复错误 |
| 外层每轮用户提问的工具调用 | 最多 8 次 |

可恢复错误仅包括输出无法解析、超时。口径不支持、越权、参数错误、审批未通过，不重试。

外层计数：Pi 每调用一次业务工具计 1 次。工具内部的问数生成重试、修复重试和分析合成重试不另计为外层工具调用。Pi 再次调用同一工具，再计 1 次。达到 8 次后停止，并说明停在哪一步。8 是设计上限，不是实测值。

问数超限后仍为 `failed`，说明失败阶段，不返回猜测数字。

### 7. ChatBI 图表

- 保留现有表格。图表是补充。
- 方案：shadcn 图表组件 + Recharts。实现时再把 Recharts 加入 `web/`，本规划不安装。
- 不新增图表专用接口字段作为必达。前端根据同一次已校验查询的 `columns`/`rows` 和结果形态，由代码决定图类型。
- 若现有返回不足以判断形态，可以由 Python 根据已校验结果补一个代码计算的形态标记 `result_shape`。该标记不是必达字段，不能由模型生成，也不能由模型指定图类型或图表数据。
- `result_shape` 若补充，取值仅为：`scalar`、`time_trend`、`ranking_or_category`、`period_compare`、`table_only`。
- 规则：
  - 单个数值：只显示数字和表格，不画图。
  - 按时间的趋势：折线图。
  - 排名和类目对比：柱状图。
  - 两个时期的对比：分组柱状图。
- 图表数据只用同一次已校验查询的结果，不另行计算或补造。
- 图表只出现在对话结果中，不构成完整 BI 看板。
- `openspec/changes/frontend-chat-layout` 的范围写明不做图表。本变更的图表属于 PRD 2.0，不修改、不归档该前端变更，也不改未提交的三栏前端文件。实现图表时如何接到当时的对话界面，留待审核后的实现安排，规划阶段不改那些文件。

### 8. 对话内带图经营报告

- 在现有对话里触发，由外层循环调用「生成经营报告」，不另做报表中心。
- 报告内容固定为：周期、数据基准日、角色和卖家范围、指标表、图表、引用了查询结果的分析结论、建议。
- 报告数字来自已校验的查询结果。结论必须引用查询结果。不得出现流量、库存、利润、成本、退款、商品标题正文等数据中没有的内容。
- 商家报告只包含该商家自己的数据。
- 要写库的建议仍生成审批卡片。
- 报告图表与 ChatBI 同一规则：代码按已校验结果决定类型。
- 不做导出、定时生成、保存、分享。
- 相对时间按固定数据基准日解释，默认 `2018-08-31`。报告写明基准日和实际时间范围。

报告在 `POST /ask` 的现有响应轮廓内返回。报告正文放在 `answer` 可展示的结构中，指标表复用已校验的 `columns`/`rows`。若一次报告包含多张表，用已有结果结构的列表承载各张已校验表，不新增图表专用必达字段。待审批单仍放在 `tickets`。

### 9. 追踪字段

不另建追踪体系。在现有 `agent_ops.query_traces` 和 `agent_ops.analysis_traces` 上扩展。

`query_traces` 已有 `intent JSONB`，继续保存意图识别结果，包括 `route` 和系统填入的 `scope`。

两张表现有行都增加可空字段：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `turn_id` | TEXT | 本轮用户提问的服务端标识。同一轮产生的查询追踪和分析追踪共用 |
| `pi_started` | BOOLEAN | 本轮是否启动了 Pi。`clarify`、`unsupported`、`irrelevant`、`execute_followup` 为 false |
| `outer_tool_calls` | INTEGER | 本轮外层业务工具调用次数，不含工具内部重试 |
| `stop_reason` | TEXT | 正常结束为空；达到外层 8 次上限时写明停在哪一步；其他提前停止写明原因 |
| `tool_calls` | JSONB | 本轮按顺序记录的工具调用列表 |

`analysis_traces` 另增可空 `intent JSONB`，保存进入分析前的意图识别结果，便于从分析追踪查看。

`tool_calls` 每一项包含：

| 字段 | 含义 |
| --- | --- |
| `seq` | 本轮内从 1 开始的调用顺序 |
| `tool_name` | `lookup_metric_catalog`、`query_metrics`、`analyze_ops`、`generate_ops_report` 之一 |
| `tool_label` | 对应中文名：查指标口径、问数、经营分析、生成经营报告 |
| `status` | `ok`、`rejected`、`failed`、`stopped` |
| `retry_count` | 这一次工具调用内部实际发生的重试次数 |
| `error_kind` | 空，或 `unparseable_output`、`timeout`、`unsupported_metric`、`privilege_violation`、`bad_parameters`、`approval_not_granted`、`tool_limit`、`other` |
| `role` | 服务端绑定的角色，不是模型填写的角色 |
| `seller_id` | 服务端绑定的卖家，不是模型填写的卖家 |
| `related_trace_id` | 这次调用产生或关联的查询 `trace_id`，没有则为空 |
| `related_analysis_id` | 这次调用产生或关联的 `analysis_id`，没有则为空 |
| `related_ticket_ids` | 这次调用结果中的待审批执行单编号，没有则为空列表 |

只有口径查询、没有问数的一轮，仍写入一条 `query_traces`，以便工具调用记录可查看。报告轮次把上述字段写在该轮第一条查询追踪上；若报告没有单独查询追踪，则补写一条 `query_traces` 承载本轮记录。

现有 `GET /traces/{trace_id}` 和 `GET /analyses/{analysis_id}` 返回这些扩展字段。不新增面向浏览器的追踪产品接口。

### 10. 测试策略

- 小改动只跑相关单元测试。
- 硬边界用非 LLM 测试：工具白名单、默认文件和命令工具不可调用、商家隔离、非只读 SQL 拦截、未批准不写库、拒绝后数据不变、重试上限、外层 8 次上限、图表与同次查询结果一致、报告范围、Olist 原始表不变、`clarify` / `unsupported` / `irrelevant` 不启动 Pi。
- 真实模型调用留给关键链路和阶段验收，使用专用小题集。
- 共享问数逻辑没改时，不重跑正式库 100 题。
- 正确率只写实测结果，不预设通过率。
- 本规划阶段不调用真实大模型，不跑评测。

## Risks / Trade-offs

- Pi 未安装在本机，关闭内置工具的参数以实现时安装版本的帮助信息为准。若该版本无法只暴露业务工具，停下来交给审核方，不改用默认文件和命令工具。
- 未提交的三栏前端与图表实现可能改到同一批 `web/` 文件。规划不改那些文件。实现前若必须改动它们，先交给审核方确认。
- 形态标记只在 `columns`/`rows` 不足以判断时补充，避免把图表类型交给模型。

## Migration Plan

本变更当前只新增 `openspec/changes/prd-2-agent-loop/` 下的规划文件。审核通过前不实现、不迁移数据库、不安装 Pi、不提交、不推送。

## Open Questions

无。审核方列出的 7 条非 P0 决定已写入本设计。`execute_followup` 不启动 Pi、不成为写库工具，是本规划的记录假设，不改变审批接口。

## Assumptions

- 本机工具 HTTP 路径名 `/internal/agent-tools/...` 是规划用名，只服务本机 Pi，不是浏览器产品接口。
- 报告路由名 `report` 对应设计 2.0 所说的「报告相关路由」。
- `@earendil-works/pi-coding-agent` 的 `1.10.0` 只是规划时登记处 latest，不是已安装或已锁定的版本。
- `execute_followup` 保持现有直接返回，不启动 Pi。
