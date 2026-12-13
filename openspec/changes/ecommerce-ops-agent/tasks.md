## 1. 工程脚手架与运行环境（M1 前置）

- [x] 1.1 初始化 Python 项目结构（src 包、配置、`requirements.txt`/`pyproject.toml`）、`.env.example`（API 地址/密钥/模型名占位，不提交真实密钥）
- [x] 1.2 编写 Docker Compose（可选）仅启动 PostgreSQL，或文档说明本机 PostgreSQL 14+ 连接方式
- [x] 1.3 创建数据库角色与三 schema：`olist`（只读应用角色）、`merchant`、`agent_ops`（可写），验证只读角色无法写 olist
- [x] 1.4 添加核心依赖：fastapi、uvicorn、psycopg、sqlglot、pydantic、pyyaml、httpx/OpenAI 兼容 SDK；确认不引入 LangChain/LangGraph/MCP/多 Agent 等禁用组件
- [x] 1.5 准备 Olist 八张 CSV 的本地放置路径与 README 数据获取说明（许可 CC BY-NC-SA 4.0；仓库当前若无 CSV 需手动准备）

## 2. 数据导入与问数视图（M1 / data-foundation）

- [x] 2.1 实现可重复执行的导入脚本：导入 8 张表，保留原始表名字段名，核对 AC-1 行数，记录来源/许可/导入时间
- [x] 2.2 确认不导入 geolocation；导入后抽查关键字段类型与样例行
- [x] 2.3 创建问数视图 `v_order_items`、`v_orders`、`v_order_reviews`、`v_payments`（含类目英文名、延迟/送达天数、取消不可用标记等派生字段）
- [x] 2.4 按项目设计 §5.2 落实一单多卖家归属、评价去重、缺失送达时间排除等规则
- [x] 2.5 创建 `merchant` 表：followups、price_plans、title_drafts、action_items、execution_tickets
- [x] 2.6 创建 `agent_ops` 表：query_traces、analysis_traces、execution_traces（及评测运行元数据表占位）

## 3. 指标口径目录（M1 / metric-catalog）

- [x] 3.1 编写 YAML 口径目录骨架与加载模块（名称、同义词、定义、公式、粒度、默认过滤、时间字段、单位、注意事项、是否派生）
- [x] 3.2 录入销售类口径（商品销售额、含运费成交额、运费、销量、订单数、客单价、件单价）及默认时间字段/BRL；客单价按默认口径「含运费成交额 / 订单数」录入并注明回答中说明，件单价按「商品销售额 / 销量」录入
- [x] 3.3 录入订单状态、评价、履约、客户地区、支付（运营）类口径与维度说明
- [x] 3.4 录入禁止维度/禁止词表与「退款不支持、可选取消近似」注意事项
- [x] 3.5 单元测试：目录可加载、关键指标字段齐全、销售额默认不含运费、客单价默认 = 含运费成交额 / 订单数、件单价 = 商品销售额 / 销量、客户数使用 `customer_unique_id`

## 4. 意图理解与路由（M1–M2 / intent-routing）

- [x] 4.1 定义结构化意图 Pydantic 模型（route、metrics、时间、对比、维度过滤、scope 仅系统填入等）
- [x] 4.2 实现意图理解调用（OpenAI 兼容、低温、JSON 解析校验）与路由分发骨架
- [x] 4.3 实现相对时间按基准日（默认 2018-08-31）换算，并在 assumptions 中声明
- [x] 4.4 实现 clarify：一次一问带选项；仅缺时间/运费时用默认并声明
- [x] 4.5 实现 unsupported/irrelevant：流量/库存/利润/转化/按商品名等拒答，不编造
- [x] 4.6 测试：典型问数/分析/追问/拒答路由与商家 scope 不被模型改写

## 5. 问数引擎（M1–M2 / query-engine）

- [x] 5.1 实现 SQL 生成提示与视图/口径上下文注入（只针对问数视图）
- [x] 5.2 实现 sqlglot 执行前校验：单条、只读、表白名单、字段、商家 seller 过滤、LIMIT
- [x] 5.3 实现只读账号执行与超时；结果校验（列、空结果、异常值、单值多行等）
- [x] 5.4 实现失败修正重试（最多 2 次）与超限 failed（不返回猜测数字）
- [x] 5.5 实现结果解释：数字来自结果；声明口径、时间、范围、状态过滤、是否含运费
- [x] 5.6 商家范围强制过滤与越权测试题（AC-4）
- [x] 5.7 将每次取数写入 query_traces（trace_id、sql、校验、重试、状态、fail_stage、耗时）

## 6. 问数评测与简单界面（M2 / evaluation + agent-interface）

- [x] 6.1 建立问数 JSONL 问题集（≥80，建议约 100），含开发/测试划分与标准 SQL 字段
- [x] 6.2 实现问数评测脚本：跑题、比对 SQL 结果与返回数值、追问/拒答判定、输出汇总与失败明细（不写虚构正确率）
- [x] 6.3 实现 `POST /ask` 最小可用（query/clarify/unsupported 路径）
- [x] 6.4 实现简单前端（已决定：原生 HTML + JavaScript 单页，不用 Streamlit）：角色/卖家选择、提问、展示回答/口径/SQL/表格
- [x] 6.5 界面可查看单次请求追踪摘要（基于 query_traces）
- [x] 6.6 跑通 M1–M2 手工验收：AC-1–AC-7、AC-13 相关项

## 7. 分析引擎与建议（M3 / analysis-engine）

- [x] 7.1 实现分析规划：根据问题生成允许维度内的取数任务列表
- [x] 7.2 实现进程内结构化取数入口，复用问数引擎并挂到同一 analysis_id
- [x] 7.3 实现原因合成 + 代码依据校验（引用指标 ID 与数值 ⊆ 取数结果）
- [x] 7.4 实现禁止维度/禁止词扫描；命中则剔除或有限次重试
- [x] 7.5 实现建议分级：只读建议直接返回；可执行建议按动作 schema 生成 pending_approval 执行单
- [x] 7.6 写入 analysis_traces（query_trace_ids、findings、suggestions、blocked_ungrounded 等）
- [x] 7.7 扩展 `/ask` 与界面展示 findings、suggestions、待审批 tickets（AC-8、AC-9）

## 8. 审批门与本地执行（M4 / approval-execution）

- [x] 8.1 实现 execution_tickets 状态机：pending_approval → approved/rejected → executed/failed
- [x] 8.2 实现 `POST /tickets/{id}/decision`；拒绝不写库；批准后事务写入 merchant
- [x] 8.3 执行器入口断言 status==approved 且未过期；白名单 action_type + payload schema 校验
- [x] 8.4 实现四类写入：followups、price_plans、title_drafts（新建草稿）、action_items
- [x] 8.5 验证批准后 olist 行数与内容不变；文案无「已同步平台」表述（AC-10、AC-11）
- [x] 8.6 界面审批卡片：展示动作/载荷/依据；批准/拒绝后展示回执
- [x] 8.7 写入 execution_traces 并关联 analysis/query traces（AC-12）

## 9. 分析与审批评测、失败案例（M5 / evaluation + ops-tracing）

- [x] 9.1 建立分析与执行 JSONL 问题集（建议 ≥30），覆盖有依据原因、伪原因拒答、建议越界、审批拦截、拒绝不写、Olist 不变
- [x] 9.2 实现分析/执行评测脚本：依据合格、禁止维度出现、审批拦截、范围违规等实测报告
- [x] 9.3 实现失败案例归档导出（按 fail_stage，可回溯记录 ID）
- [x] 9.4 评测运行元数据记录模型名、口径版本、提示词版本、时间
- [x] 9.5 整理 README：数据来源与 CC BY-NC-SA 4.0、本地执行边界、简历表述注意事项（不写虚构正确率）
- [x] 9.6 全量回归：问数集 + 分析执行集 + pytest 确定性用例；确认 M1–M5 交付物齐全

## 10. 可选（P1，已决定保留为可选任务，不阻塞 M1–M5）

- [ ] 10.1 FR-15 多轮对话：保留上一轮未改意图字段，支持「那 6 月呢」类追问
- [ ] 10.2 结构化指标直查内部/外部接口（跳过自然语言）
