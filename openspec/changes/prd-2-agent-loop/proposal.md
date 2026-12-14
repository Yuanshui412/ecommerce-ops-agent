## Why

第一阶段和可选 P1 已完成自然语言问数、原因分析与建议、人工审批后写入本地商家库、追踪、评测、多轮追问和结构化指标直查。现行依据是 `docs/PRD-2.0.md`、`docs/项目设计-2.0.md`、`docs/技术选型-2.0.md`。旧版 `docs/PRD.md`、`docs/项目设计.md`、`docs/技术选型.md` 已过期，不作为本变更依据。

PRD 2.0 已确认下一阶段把现有能力演进为受约束的领域 Agent：以 Pi 作为外层工具调用循环，只暴露业务工具白名单，失败重试有上限；对话中的问数结果补充 ChatBI 图表（shadcn + Recharts）；新增对话内带图经营报告。本变更只做这一阶段的 OpenSpec 规划，审核通过前不写实现代码。

## What Changes

- 在现有 Python 意图识别和角色/卖家范围检查之后，对需要业务工具的请求启动 Pi 外层循环。`clarify`、`unsupported`、`irrelevant` 不启动 Pi，直接返回。
- Pi 只注册四个业务工具：查指标口径、问数、经营分析、生成经营报告。不向模型开放 Pi 默认的文件和命令工具。
- 业务工具经本机 HTTP 调用现有 Python 能力。角色和卖家由服务端带入，模型不能填写或改写。
- 铁律：Pi 选工具，Python 管真相与写库。批准、拒绝、写库不是工具，只走 `POST /tickets/{id}/decision`。
- 保留问数内部固定阶段和分析内部固定阶段。问数 SQL 生成最多重试 2 次，校验或执行失败后的修复最多重试 2 次，两笔预算分开。分析结论合成最多重试 2 次。其他工具最多重试 2 次，且只重试可恢复错误。外层每轮用户提问最多 8 次工具调用。
- ChatBI：保留表格，用 shadcn 图表组件 + Recharts 补充图表。图类型由代码按同一次已校验查询的结果形态决定，不由模型生成。
- 智能报表：在现有对话中触发，固定包含周期、数据基准日、角色和卖家范围、指标表、图表、引用了查询结果的分析结论、建议。要写库的建议仍生成审批卡片。
- 在现有 `agent_ops` 追踪上扩展意图识别结果和工具调用记录，不另建追踪体系。
- **不做：** Multi-agent、LangGraph、改成 DeepSeek Harness 插件、完整 BI 看板、报告导出/定时/保存/分享。不改三份 2.0 依据文档，不改旧版三份文档，不改 `docs/项目进度.md`，不改已归档 OpenSpec，不改、不归档 `openspec/changes/frontend-chat-layout`，不动未提交的三栏前端改动。不提交，不推送。

## Capabilities

### New Capabilities

- `agent-loop`: Pi 外层工具循环、业务工具白名单、服务端范围绑定、有上限重试与每轮工具调用上限。
- `business-report`: 对话内带图经营报告的固定结构、数据来源、商家范围和审批卡片。
- `chatbi-charts`: 对话问数结果和报告图表的类型规则，以及图表与同次已校验查询结果一致。

### Modified Capabilities

- `intent-routing`: 意图识别仍在进入工具之前由 Python 完成；报告请求增加报告相关路由；`clarify`、`unsupported`、`irrelevant` 不启动 Pi。
- `agent-interface`: 浏览器仍只调用现有 FastAPI；`POST /ask` 在需要业务工具时由服务端启动 Pi；不新增面向浏览器的图表专用必达字段。
- `ops-tracing`: 扩展现有追踪，使意图识别结果和工具调用记录可查看。
- `approval-execution`: 明确批准、拒绝和写库不是 Pi 工具，仍只走 `POST /tickets/{id}/decision`。
- `evaluation`: AC2-1 至 AC2-8 的测试策略；硬边界用非 LLM 测试；规划阶段不调用真实大模型。

## Impact

- 规划产物仅位于 `openspec/changes/prd-2-agent-loop/`。
- 实现阶段才会改 Python 服务、Pi 接入、`agent_ops` 追踪扩展和 `web/` 图表。本规划不改这些代码。
- 数据仍是 Olist 公开数据集，许可 CC BY-NC-SA 4.0。执行仍只写本地商家库，不修改 Olist 原始数据。
- 依赖：实现时再安装并核对本机 Pi。本机当前没有 `pi` 命令。npm 上核对到的现行包名是 `@earendil-works/pi-coding-agent`，登记处 latest 为 `1.10.0`；旧包名 `@mariozechner/pi-coding-agent` 的 latest 为 `0.73.1`。版本不在规划中锁定，实现时再核对实际安装版本。
