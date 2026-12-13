## Why

电商商家与平台运营需要用自然语言查经营数字、弄清变化原因、并在人工确认后落地可核对的本地动作；现状依赖手工 SQL 或口头判断，口径不一致且写库缺少审批与留痕。本变更按 PRD / 项目设计 / 技术选型，在同一仓库内落地「问数 → 分析 → 审批 → 本地商家库执行」完整链路（问数是取数能力，不是独立产品），数据采用 Olist 公开数据集（CC BY-NC-SA 4.0）。

## What Changes

- 新增基于 PostgreSQL 多 schema 的数据底座：导入 Olist 8 张表与问数视图、`merchant` 本地商家库、`agent_ops` 追踪库；应用对 Olist 只读，写操作只进本地商家库。
- 新增 YAML 指标口径目录，作为问数回答与分析引用的唯一口径来源。
- 新增方案 B 固定阶段流水线：意图理解与路由、问数支路、分析支路、审批与执行支路；校验 / 范围 / 审批门 / 写库 / 追踪由代码强制，模型不能绕过。
- 新增自然语言经营问数（对齐口径、生成 SQL、sqlglot 校验、只读执行、结果校验、最多重试 2 次、追问、拒答、解释）。
- 新增经营原因拆解与建议生成：仅允许数据支持的原因维度；可执行建议必须经人工审批后写入本地商家库（跟进标记、调价方案、标题草稿、行动项）。
- 新增全链路追踪、失败案例归档，以及问数 / 分析与执行评测脚本（正确率只报告实测，规划阶段不预设数值）。
- 新增简单问答界面与 FastAPI 接口（`/ask`、`/tickets/{id}/decision`）。
- 明确不引入：MCP、多 Agent、LangChain / LangGraph、微调、Graph RAG、数据标注；不接入淘宝 / 天猫或真实线上店铺；不修改 Olist 原始数据。
- 第一期不做：登录账号体系、图表 BI、评价文本情感分析、多轮对话（P1）、生产级多租户权限。

## Capabilities

### New Capabilities
- `data-foundation`: Olist 导入、问数视图、多 schema 与 DB 角色隔离、本地商家库表结构
- `metric-catalog`: 指标口径目录（定义、同义词、默认过滤、注意事项）
- `intent-routing`: 问题理解与路由、歧义追问、数据不支持与无关问题处理、相对时间按基准日换算
- `query-engine`: 经营问数（取数）流水线：SQL 生成、执行前校验、只读执行、结果校验、重试与解释；商家范围强制过滤
- `analysis-engine`: 原因拆解规划与取数复用、依据校验、允许/禁止维度、只读与可执行建议生成
- `approval-execution`: 执行单、人工审批门、本地商家库白名单写入与回执
- `ops-tracing`: 问数 / 分析 / 审批执行记录与失败案例归档
- `evaluation`: 问数问题集与分析执行问题集、评测脚本与报告（实测指标，不编造正确率）
- `agent-interface`: FastAPI 接口与简单问答 / 审批界面

### Modified Capabilities
<!-- 仓库尚无 openspec/specs 基线，本次全部为新增能力 -->

## Impact

- 代码：新建 Python + FastAPI 后端、自研固定阶段流水线模块、导入脚本、YAML 口径、评测脚本与简单前端；无既有业务代码可改。
- 数据：依赖 Olist 公开 CSV（需另行准备）；PostgreSQL 实例含 `olist` / `merchant` / `agent_ops`；许可按 CC BY-NC-SA 4.0。
- 依赖：PostgreSQL、sqlglot、Pydantic、PyYAML、OpenAI 兼容 HTTP 客户端；可选 Docker Compose 仅拉起 PostgreSQL。
- 外部系统：仅大模型 API；不接入真实电商平台。
- 约束：执行只写 `merchant`；标题草稿为新建（Olist 无原标题）；规划与实现文档中不得出现虚构正确率数字。
