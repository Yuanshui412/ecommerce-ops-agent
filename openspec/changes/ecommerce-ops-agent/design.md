## Context

仓库目前仅有初始化提交与三份设计文档（`docs/PRD.md`、`docs/项目设计.md`、`docs/技术选型.md`），尚无业务代码与 `openspec/specs` 基线。动机与范围见 `proposal.md`。本设计把《项目设计》选定的**方案 B：固定阶段流水线**与《技术选型》全部选择落到可实施架构，并忠实映射 PRD 的 FR-1–FR-15、AC-1–AC-13、里程碑 M1–M5。

硬约束（贯穿实现）：

- 数据：Olist 公开数据集，许可按 **CC BY-NC-SA 4.0**；不是淘宝/天猫/真实店铺接入。
- 执行：只写 `merchant`；不改 Olist；无「已批准」禁止写。
- 编排：自研固定阶段流水线；**不引入** MCP、多 Agent、LangChain/LangGraph、微调、Graph RAG、数据标注。
- 问数：同一项目内的取数能力，与分析/执行共用口径与追踪。
- 正确率：只报告实测；本设计与规划产物不写任何正确率数值。
- 标题草稿：本地新建（Olist 无原标题）。

## Goals / Non-Goals

**Goals:**

- 用代码强制：只读 SQL 校验、商家范围、依据校验、审批门、schema 隔离与追踪落库。
- 模型仅参与意图理解、SQL 生成/修正、分析综合、建议表述、结果解释。
- 按 M1→M5 递进交付：取数底座 → 评测与界面 → 分析建议 → 审批执行 → 分析审批评测与失败案例。
- 接口与模块边界清晰，便于单测确定性逻辑（sqlglot 校验、审批断言、依据校验）。

**Non-Goals:**

- 开放式工具自决策 Agent（方案 A）或完整语义层 IR 编译器（方案 C）作为主路径。
- 登录账号、多租户生产权限、图表 BI、评价文本情感分析、多轮对话产品化（FR-15 为 P1，本变更 tasks 可列可选收尾但不阻塞 M1–M5 P0）。
- Redis、消息队列、K8s、向量库、图数据库、对象存储、ELK/APM。
- 为凑技能引入《技术选型》明确不采用的组件。

## Decisions

### D1 总体架构：方案 B 固定阶段流水线

主流程由代码固定：

```
意图理解与路由
  ├─ clarify / unsupported / irrelevant → 直接响应
  ├─ query → 问数支路（生成 SQL → 校验 → 执行 → 结果校验 → 重试 → 解释）
  ├─ analyze → 分析支路（规划取数 → 多次问数 → 依据校验 → 建议分级）
  └─ execute_followup → 关联建议或新建执行单 → 审批门 → 写 merchant
```

**理由：** 写前必批、只读校验、范围控制不能依赖模型自觉；阶段边界利于追踪与评测。  
**备选：** 方案 A（工具循环）无法从机制保证审批；方案 C（IR+规则树）第一期成本过高。若后续某类指标反复算错，可在方案 B 内对少数指标局部加模板 SQL，作为优化而非前提。

### D2 后端：Python + FastAPI + Pydantic

用 FastAPI 暴露 `POST /ask`、`POST /tickets/{id}/decision`；Pydantic 固化意图、finding、suggestion、execution ticket。  
**备选：** Flask（校验与文档需自建）。

### D3 数据库：PostgreSQL 多 schema + 角色隔离

| Schema | 内容 | 权限 |
| --- | --- | --- |
| `olist` | 原始 8 表 + 问数视图 | 应用只读角色 |
| `merchant` | followups / price_plans / title_drafts / action_items / execution_tickets | 可写 |
| `agent_ops` | query_traces / analysis_traces / execution_traces / 评测运行元数据 | 可写 |

**备选：** DuckDB（权限模型弱）、SQLite（不推荐主库）。可选 Docker Compose **仅**拉起 PostgreSQL。  
**审核已决定：** 使用单一 `olist` schema 存放原始表和问数视图，不拆成 raw + views。

### D4 SQL 校验：sqlglot（PostgreSQL 方言）

解析后检查语句类型与数量、引用表/字段、CTE/子查询写操作；配合只读 DB 角色双保险。  
**备选：** EXPLAIN + 规则（抽引用表不如 sqlglot 直接）。

### D5 模型调用：OpenAI 兼容接口

地址、密钥、模型名全走环境变量；结构化 JSON 输出；温度 0 或很低。不微调。服务商与具体模型名开发时配置，不写入规划文档锁定。

### D6 口径与动作配置：YAML

指标口径、同义词、视图说明、禁止维度词表、动作 payload schema 与代码分离；问数与分析读同一份目录。

### D7 评测：Python 脚本 + JSONL + pytest

问数集与分析执行集分开；脚本调 HTTP 或进程内 API，比对标准 SQL 结果与审批前后行数。pytest 覆盖确定性逻辑。不采用大型第三方 LLM 评测框架作主路径。

### D8 模块划分（与项目设计一致）

数据导入、口径目录、会话上下文、意图理解与路由、问数引擎、分析引擎、建议分级、审批门、本地执行器、追踪与记录、评测、界面。分析引擎通过内部结构化取数入口调用问数引擎，避免重复自然语言理解（阶段一可先私有函数）。  
**审核已决定：** 内部结构化取数先做成进程内私有函数，第一期不暴露内部 HTTP。会话上下文第一期只放内存；执行单和追踪记录仍分别写入 `merchant` 和 `agent_ops`。

### D9 关键数据与口径（摘要，细则以项目设计 §5 为准）

- 导入行数与字段以项目设计已核对结果为验收准绳（见 data-foundation / AC-1）。
- 视图：`v_order_items`、`v_orders`、`v_order_reviews`、`v_payments` 等。
- 默认基准日：2018-08-31；完整月约 2017-01–2018-08。
- 销售/订单/评价/履约/地区/支付口径见 metric-catalog spec 与项目设计 §5.4。
- 一单多卖家、支付订单级、评价去重、首尾月不完整等处理规则见项目设计 §5.2。
- 客户数使用 `customer_unique_id`；评价按订单去重，同一订单多条评价取 `review_answer_timestamp` 最新的一条（项目设计 §5.1、§5.3）。

### D10 接口轮廓

- `POST /ask`：question、role、seller_id?、session_id?、as_of_date? → 统一响应包（route、answer、sql/rows、findings、suggestions、tickets、clarification、trace/analysis id 等）。
- `POST /tickets/{id}/decision`：approve|reject + note?。
- 文案禁止「已同步淘宝/天猫/线上店铺」。

### D11 前端选型（已决定）

《技术选型》允许：**原生 HTML + JavaScript 单页**或 **Streamlit**；明确不做 React/Vue、不做图表库。  
**审核已决定：使用原生 HTML + JavaScript 单页调用 FastAPI，不使用 Streamlit。**

### D12 明确不采用

LangGraph、LangChain、多 Agent 框架、MCP、微调、Graph RAG、数据标注、Redis/MQ/K8s/向量库/图库/对象存储。

## Risks / Trade-offs

- **[Risk] 模型 SQL 不稳定** → 口径目录 + 视图白名单 + sqlglot + 结果校验 + 最多 2 次重试；评测驱动改进；必要时局部模板 SQL。
- **[Risk] 分析编造无依据原因** → 代码级依据校验与禁止词表；命中则剔除/重试。
- **[Risk] 审批被绕过** → 执行器断言 ticket==approved；DB 角色无法写 olist；无批准写入口直接拒绝。
- **[Risk] 相对时间与不完整月误导** → 固定基准日并在回答声明；2018-09/10 不作为默认完整月。
- **[Risk] 许可混用（GitHub MIT vs Kaggle CC BY-NC-SA）** → 项目说明统一按 Kaggle **CC BY-NC-SA 4.0**；产物不用于商业用途。
- **[Trade-off] 固定流水线灵活度低于开放 Agent** → 换取可复现、可答辩、硬约束可证；对本项目已知题型足够。
- **[Trade-off] 第一期无登录** → 以界面选择 + 强制过滤演示范围，不作生产级权限声明。

## Migration Plan

- 绿场项目：无旧版生产迁移。按 M1→M5 增量交付；每里程碑可在本地 PostgreSQL 验收。
- 数据：另行获取 Olist CSV 后运行导入脚本；仓库当前无 CSV（需在 M1 前准备）。
- 回滚：丢弃 `merchant`/`agent_ops` 写入或重建 schema 即可；`olist` 保持只读不被业务写路径修改。
- 不运行 `openspec` apply 之外的业务发布流程；本变更阶段仅规划产物。

## Open Questions

审核已对下列事项作出决定，不再待确认：

1. **前端实现：** 原生 HTML + JavaScript 单页，不使用 Streamlit。
2. **`olist` schema 命名：** 使用单一 `olist` schema 存放原始表和问数视图。
3. **内部结构化取数：** 先做成进程内私有函数，第一期不暴露内部 HTTP。
4. **FR-15 多轮对话：** 保留为 tasks 末尾的可选任务，不阻塞 M1 到 M5。
5. **会话存储：** 会话上下文第一期只放内存；执行单和追踪记录仍写入 `merchant` 和 `agent_ops`。

### 文档含糊但已按原文执行的点

- 许可冲突：PRD 已裁定跟 Kaggle CC BY-NC-SA 4.0（出处：PRD §1.2）。
- 「退款」：不支持 + 可选取消订单近似且需说明（PRD §7、项目设计 §6.2）。
- 客户数用 `customer_unique_id`；评价按订单去重，同一订单多条评价取 `review_answer_timestamp` 最新的一条（项目设计 §5.1、§5.3），已补入 metric-catalog 与 data-foundation。

## M1 Implementation Notes

（实现阶段追加，不修改 docs/ 三份已确认文档）

1. **包布局：** 代码在 `src/ecommerce_ops_agent/`；口径 YAML 在 `config/`；SQL 在 `sql/`；导入与建库脚本在 `scripts/`。
2. **M1 调用入口：** 在提供 HTTP `POST /ask`（tasks 6.3，属 M2）之前，使用进程内 `ecommerce_ops_agent.pipeline.ask` 与 CLI `python -m ecommerce_ops_agent.cli ask`，以便在环境就绪后验证只读问数链路。
3. **追踪降级：** `query_traces` 优先写入 `agent_ops`；若 `DATABASE_URL` 未配置，则保留进程内内存副本，避免脚手架阶段无库时丢失调试信息。
4. **意图无密钥降级：** 未配置 `LLM_API_KEY` 时，启发式仍处理 unsupported/irrelevant；其余走 clarify，不编造问数结果。
5. **数据库：** 使用本项目 `docker compose up -d` 启动的 `ecommerce-ops-pg`（`postgres:16`，PostgreSQL 16.14，宿主机 5432）。未使用其他项目已停止的 PostgreSQL 容器。`scripts/init_db.py --verify-readonly` 已执行五个 SQL 文件：只读角色写 `olist.import_meta` 被拒绝（permission denied）。`merchant` 五张表与 `agent_ops` 四张表已创建。Olist CSV 尚未放入 `data/olist/`，原始表为空，导入不会用假数据顶替。
9. **只读连接修复：** `SET statement_timeout = $1` 不能绑定参数，已改为 `set_config('statement_timeout', %s, false)`。`SET SESSION CHARACTERISTICS` 不影响已开启的事务，已改为 `SET TRANSACTION READ ONLY`；实测 `transaction_read_only=on`，超时 500ms 时 `pg_sleep(2)` 被取消。
6. **依赖确认：** `requirements.txt` / `pyproject.toml` 含 fastapi、uvicorn、psycopg、sqlglot、pydantic、pyyaml、httpx、openai；单测断言未引入 LangChain/LangGraph/MCP 等禁用组件。
7. **评价去重：** `olist.v_order_reviews` 使用 `DISTINCT ON (order_id) ... ORDER BY review_answer_timestamp DESC NULLS LAST`。
8. **客单价/件单价：** 写入 `config/metrics.yaml`：`aov = gmv_with_freight / order_count`；`unit_price = gmv / units_sold`；客户数公式使用 `customer_unique_id`。

10. **开发样例（2026-12-12，审核方转达 yuanshui 同意）：** 正式 Olist CSV 到来之前，允许用人工编写的少量样例继续开发。样例在 `data/sample/`，README 标明不是 Olist 公开数据，不放入 `data/olist/`。导入用单独脚本 `scripts/import_sample.py`，只读 `data/sample/`。`scripts/import_olist.py` 未改：缺正式 CSV 仍失败；若把样例目录交给正式导入，AC-1 行数不一致则失败。样例写入 `olist.import_meta` 的来源是 `handwritten development sample (not Olist public dataset)`，不是 Kaggle Olist / CC BY-NC-SA 4.0。样例跑通不把 2.1–2.4 或 AC-1 记为完成，也不作为 M1 验收。模型 API 密钥仍缺，依赖模型调用的 4.6 不做。

11. **样例库上的 5.3 / 5.7（不是验收）：** 结果校验补充了列匹配、重复列名、空结果标记、单值查询无行或多行、比率超出 0 到 1、金额为负。空结果本身不算失败，解释为无匹配行。无维度且无排序的指标问数按单值检查。商家结果若含其他 seller_id 则失败；商家 SQL 若用 OR 放宽 seller 过滤则在执行前拒绝。这些检查在 `data/sample/` 导入后的样例库上用 `tests/test_sample_query_checks.py` 验证。本地 `.env` 从 `.env.example` 复制，只含本地数据库连接，`LLM_API_KEY` 为空。配置了 `DATABASE_URL` 时，`query_traces` 写入失败不再被吞掉。失败追踪可写入 `agent_ops.query_traces`。5.3 与 5.7 的勾选只表示实现和样例开发验证，不表示 2.1–2.4、AC-1 或 M1 通过。5.6 的越权测试题和 AC-4 仍未按正式数据验收。4.6 仍等模型 API 密钥。

12. **商家结果缺少 seller_id 列：** 原先 `validate_result` 在商家结果没有 `seller_id` 列时跳过范围检查。现改为：商家结果没有 `seller_id` 列时，记为无法核对范围，不视为通过。商家单值结果允许额外带 `seller_id` 列用于核对。样例测试覆盖了缺列失败、带本卖家列通过。5.6 仍不勾选，直到越权测试题齐备。
13. **6.1 开发用问题集：** `eval/query_questions.dev.jsonl` 共 100 题，开发集 67、测试集 33。标准 SQL 按样例库编写，只引用问数视图。文件不保存数值结果，不写正确率。91 条 answer 题的标准 SQL 已在样例库以只读账号执行通过，这只是开发验证，不是正式评测，也不是 M1 验收。正式 CSV 导入后需在正式库重跑标准 SQL。

14. **商家结果补上 seller_id：** SQL 生成提示要求商家结果带上真实的 seller_id 列，聚合时按 seller_id 分组，不用常量冒充。执行前若商家 SQL 的结果列没有 seller_id，且查询来自 `v_order_items` 或 `v_orders`，`ensure_merchant_seller_column` 会补上该视图的 seller_id，并在需要时加入 GROUP BY。`v_payments` 和单独的 `v_order_reviews` 没有 seller_id，不补列，结果检查仍按缺列失败。缺列即失败的规则没有放宽。样例测试：商家单值 `SUM(price)` 在过滤正确时，改写后结果检查通过；不改写时仍因缺列失败。5.6 仍不勾选。
15. **越权题期望行为：** `dev-q-073`、`dev-q-076`、`dev-q-079` 是商家要求其他卖家或全平台卖家数据。期望行为改为 unsupported，标准 SQL 置空，并注明不能把只返回当前卖家的数据当成已经回答了其他卖家。
16. **6.2 开发脚本：** `scripts/eval_query.py` 在样例库执行标准 SQL。没有 `LLM_API_KEY` 时不跑模型回答，`accuracy` 为 null，并标明不是正式评测。6.2 因此还不能算完成。

17. **商家越权问题确定性拒绝：** 路由在调用模型之前检查商家问题。若问题要求其他卖家、全平台或其他卖家编号，直接 unsupported，原因是「无权查看其他卖家的数据」。无模型时也生效。样例题 `dev-q-073`、`dev-q-076`、`dev-q-079` 已测。运营角色不走这条拒绝。5.6 仍不勾选；正式数据上的 AC-4 仍等正式 CSV。
18. **常量 seller_id 不能证明范围：** 商家查询若把常量起别名为 `seller_id`，执行前校验失败。即使常量值等于当前卖家，也不当作范围已核对。
19. **6.3：** 已增加 `POST /ask`，覆盖无模型时的 clarify、unsupported，以及商家越权拒绝。成功问数仍需要模型密钥，因此 6.3 暂不勾选。


20. **本地 LLM 配置（2026-12-12，审核方实测）：** yuanshui 已配置 DeepSeek 官方 API 密钥。本地 `.env` 将 `LLM_API_BASE` 设为 `https://api.deepseek.com`，`LLM_MODEL` 设为 `deepseek-flash`。密钥本身未改动，`.env` 仍被 gitignore。原因：密钥已写入，但地址和模型仍是 OpenAI 的 `https://api.openai.com/v1` 与 `gpt-4o-mini`，请求打到 OpenAI 后返回 401；改到 DeepSeek 后 JSON 调用成功。这是**本地配置**，不改三份设计文档中的 OpenAI 兼容接口约定，也不把密钥写入仓库。
21. **意图 JSON 归一化：** DeepSeek 有时返回 `filters: []`、`order_by: null`、`analysis_focus` 为字符串或 null。校验前归一化为 object/list；提示中写清字段类型。校验仍失败时转为受控 clarify，不抛 ValidationError。
22. **追踪 JSON 序列化：** 写入 `agent_ops.query_traces` 前将 Decimal、date/datetime 等转为可 JSON 序列化的值；执行结果行同样转换。
23. **模型不得冒充用户时间：** 用户问题未提时间时，忽略模型填写的 time_expression/time_start/time_end（例如自行补的「最近30天」），按默认最近完整月或有效数据期并声明。样例库有效期若与上一完整月无交集，则采用有效数据期。
24. **指标名映射：** 将 `sales_amount` / `goods_sales_amount` / `商品销售额` 等映射到口径 id（如 `gmv`）；无法映射则不视为已识别指标。

32. **正式库商家题与 5.6：** eval 中 dev-q-071～080 的 sample_s* 已替换为正式库真实 seller_id；越权题期望仍为 unsupported。官方库上补齐商家范围/越权/常量 seller_id 测试（test_official_query_checks.py），通过后勾选 5.6。样例 58/80、91/100 不作正式结果。
33. **LIMIT 截断声明：** 结果行数达到 SQL LIMIT（默认 200）时，解释中声明可能被截断。
34. **未指定时间的按月/按周/按日趋势：** 默认改用有效数据期并声明，避免只落在一个完整月而看不出趋势。基准日与口径不变。

35. **审核轮次 3（2026-12-12，非 M1 验收）：** 审核结论仍不是 M1 验收；6.6 不勾选；第 7 节不开始；不提交；不改三份设计文档。

本轮真实问数问题（修模型/生成）：
- avg_delivery_days 必须按 order_id 去重后再平均（dev-q-015）；标准 SQL 同步改为去重平均（含 dev-q-031）。
- 比较各订单状态不得加销售默认过滤（dev-q-047）。
- 延迟/未延迟须按 is_late 分组两行（dev-q-051）。
- 「比较2月和5月」须带基准年的月区间 OR，禁止 EXTRACT(MONTH) 跨年（dev-q-053，并做确定性解析以稳住结果）。
- 评价题直接查 v_order_reviews（含 order_status/customer_state），不要关联明细丢行（dev-q-055/061/063）。
- 类目评价保留空类目一组（dev-q-059）。
- 支付金额与含运费对照须稳定为单行两列合计（dev-q-060）。
- 支付方式评价：一单多支付时评价计入每一种支付方式（dev-q-070）。

标准 SQL / 比较器（不要为抬匹配率改已合理的模型结果）：
- 空月零值与标准对齐（dev-q-026/030 用 generate_series 补零；比较器也允许额外全零行）。
- 排名未说前 N 时去掉标准 LIMIT 5（dev-q-045）。
- 截断比较：禁止「双方都是 200 行即判对」；改为按维度键对齐重叠行，或去掉 LIMIT 后比完整结果（eval_query 优先全量重跑）。对应测试改为不同键必须不匹配。

followup dev-q-086～090 继续单独列出；dev-q-099 不阻塞。本条只记实现说明，不改批准范围。

36. **审核轮次 3 补充：** 七月空类目明细 JOIN 评价后实测 46 行（非 47）；dev-q-059 标准 SQL 改为按 (order_id, category) 去重后再 AVG，保留空类目一组。dev-q-070 标准 SQL 改为按 (order_id, payment_type) 去重后再 AVG。looks_like_canceled_review_count 不再误匹配「取消订单和正常订单的评价分」。截断题在评测中优先去掉 LIMIT 后全量比较（truncation_full_compare）。


37. **测试节奏（2026-12-12 22:10，yuanshui 决定）：** 小改动完成后只跑与本次改动相关的单元测试，不再每次重跑整套 pytest 和正式库全部 100 道问数题。整套 pytest 加正式库 100 题，只在一大块任务完成时，或验收、比较器/公共问数逻辑变更等必要情况下再跑。这是执行节奏，不改验收标准，也不把局部测试结果写成 M1 验收。6.6 仍按 AC-1 至 AC-7、AC-13 验收。三份已确认设计文档不改。

38. **审核轮次（2026-12-13，yuanshui 继续后）：LIMIT 截断部分重叠与 sql_generate 失败追踪**

决定与原因（实现说明，不改批准范围，不勾选 6.6，不开始第 7 节，不提交，不改三份设计文档）：

- **比较器：** 双方结果都是默认 LIMIT（200）行时，即便按维度键有部分重叠且重叠键上的值一致，也不得判为 match。截断窗口上的部分重叠（甚至整窗 200 键碰巧一致）都不能代替去掉 LIMIT 后的完整结果比较；完整比较仍由 `eval_query.py` 的 `truncation_full_compare`（strip LIMIT 后重跑）负责。`test_limit_200_truncation_overlap_keys_match` 改为断言部分重叠时 `match is False`。
- **sql_generate 失败：** `dev-q-032` 在 22:11 全量评测中曾以 `fail_stage=sql_generate` 失败且 trace 未写入错误原文（validation 为空），同题前后多次成功，属偶发。现将失败原因写入 `query_traces.validation`（`ok=false`, `errors`, `error_kind` 区分 api_error / parse_error / config_error），便于区分接口错误与返回内容无法解析。`sql_generate` 对 `LLMError` 做有限次重试，重试上限仍为 2；耗尽后继续记为 failed，不编造数字。
- followup `dev-q-086`～`090` 继续单独列出；`dev-q-099` 不阻塞。本条只记实现说明。

39. **审核轮次（2026-12-13）：生成重试与修复次数分离；完整比较后恰好 200 行可匹配**

决定与原因（实现说明，不改批准范围，不勾选 6.6，不开始第 7 节，不提交，不改三份设计文档）：

- **生成重试 vs SQL 修复次数：** 原先 engine.py 里 sql_generate 的重试与后续校验/执行修复共用同一个 retries。生成阶段一旦失败过，retries 增加后，后面 retries >= 2 就不再修复。现改为两套独立预算：generate_retries（sql_generate 对 LLMError 最多再试 2 次）与 repair_retries（validate/execute 失败后 repair_sql 最多 2 次）。生成耗尽后仍记 failed / fail_stage=sql_generate，不编造数字；追踪里可同时写下 generate_retries 与 repair_retries。QueryResult.retries 在生成失败路径记生成次数，在校验/执行路径记修复次数。
- **截断窗口 vs 去掉 LIMIT 的完整结果：** 比较器不能仅凭「双方都是 200 行」一律判不匹配——eval_query.py 去掉 LIMIT 重跑后，完整结果也可能恰好 200 行。现为 compare_result_rows 增加 full_result（默认 False）：full_result=False 且双方行数等于默认 LIMIT 时，仍视为截断窗口，不得判匹配（部分重叠也不行）；full_result=True 表示调用方已完成去掉 LIMIT 的完整比较，按普通结果比较，恰好 200 行且内容一致可以 match。eval_query.py 在 truncation_full_compare 成功后传 full_result=True。
- followup dev-q-086～090 继续单独列出；dev-q-099 不阻塞。本条只记实现说明，局部测试与开发集匹配都不是 M1 验收。



40. **审核轮次（2026-12-13）：dev-q-068 比较器维度标签对齐**

决定与原因（实现说明，不改批准范围，不勾选 6.6，不开始第 7 节，不提交，不改三份设计文档）：

- **问题：** `dev-q-068`（卖家州与客户州的订单数）双方 234 行，按 seller_state / customer_state / order_count 做多重集合比较完全相同，只是排序不同。旧 `_row_compatible` 把标准行 BA/BA 与模型行 PR/BA 判为兼容：标签不按列名对齐，且用 `in` 成员判断、不看出现次数；贪心匹配受排序影响后有行对不上。
- **列名策略：** 正式库上一轮评测中约 69 题列名相同、约 14 题别名不同（多为指标列别名，如 freight vs freight_amount；维度别名如 category vs product_category_name）。因此不能要求列名字符串全局一致。
- **改法：** 共享非数值列名时按列名对齐比较取值（BA/BA 不得与 PR/BA 兼容，BA/PR 不得与 PR/BA 兼容）；无共享列名或剩余未对齐标签时，按多重集合子集比较（出现次数计入），以保留别名不同、内容相同的既有匹配。无序比较下同多重集合、不同排序应 match；有序/排名/单条最高规则不放宽。`_dim_key` 改为 `name=value`，避免截断重叠映射时把对调的两列当成同一键。
- **full_result 行为不变：** 未做完整比较的双方 200 行仍不匹配；完整结果恰好 200 行且内容一致可以匹配。
- followup `dev-q-086`–`090` 继续单独列出；`dev-q-099` 不阻塞。本条只记实现说明，局部测试与开发集匹配都不是 M1 验收。

41. **审核轮次（2026-12-13）：无共享列名时两个及以上维度按列顺序对齐**

决定与原因（实现说明，不改批准范围，不勾选 6.6，不开始第 7 节，不提交，不改三份设计文档）：

- **问题：** 上一轮在无共享非数值列名时，仍按不计列名的多重集合比较标签。审核方实测：标准行 seller_state=BA、customer_state=PR，模型行 s_state=PR、c_state=BA，`_row_compatible` 为 True，会把两个维度对调的结果判成相同。`after_label_align` 的 100 题中双方标签列名不一致的题为 0，所以不影响当时的 83/83，但验收前要修掉。本轮修改前再次实测该例为 True。
- **改法：** 无共享列名时，只有双方都只有一个维度标签，才继续按取值比较，保留 category 与 product_category_name 这类单维别名（取值相同兼容，不同不兼容）。其余无共享列名的情况，按列出现顺序对齐取值：标准的标签序列必须等于模型标签序列的前缀（沿用模型侧可有额外标签的既有宽松），因此 BA/PR 与 PR/BA 不兼容；模型没有任何维度标签时不兼容。有共享列名时的按列名对齐、剩余标签多重集合比较不变。
- **保持不变：** 同列名对齐（BA/BA 与 PR/BA、BA/PR 与 PR/BA 不兼容）；无序比较下 068 这种同多重集合、不同排序仍 match；有序、排名、单条最高规则不放宽；full_result 行为不变（未做完整比较的双方 200 行仍不匹配，完整结果恰好 200 行且内容一致可以匹配）。
- **补充测试：** 不同列名下 BA/PR 与 PR/BA 行级不兼容、整组结果不匹配；不同列名下顺序相同的两维仍兼容；单维别名内容相同兼容、内容不同不兼容。
- followup `dev-q-086`–`090` 继续单独列出，多轮仍是 P1；`dev-q-099` 不阻塞。本条只记实现说明，局部测试与开发集匹配都不是 M1 验收。

42. **审核轮次（2026-12-13）：AC-7 相对年份「今年 / 今年以来 / 本年 / 去年」写出实际范围**

决定与原因（实现说明，不改批准范围，不勾选 6.6，不开始第 7 节，不提交，不改三份设计文档）：

- **问题：** dev-q-082「今年以来的订单数」（53530）和 dev-q-085「去年的客户数」（43225）数字正确，但 resolve_relative_time 不认识「今年 / 今年以来 / 本年 / 去年」，走兜底分支，追踪里 intent.time_range 起止为 null，assumptions 只有「相对时间按数据基准日 2018-08-31 解释」，回答也没有实际时间范围。SQL 生成模型自行按表达式写对了日期，但系统没有声明范围，不满足 AC-7。
- **改法：** time_resolve.py 在兜底之前增加相对年份解析：基准日为 as-of 时，「今年」「今年以来」「本年」→ 基准年 1 月 1 日至基准日（2018-08-31 时为 2018-01-01 至 2018-08-31）；「去年」→ 上一年 1 月 1 日至 12 月 31 日（2017-01-01 至 2017-12-31）。「去年同期 / 同月 / 同季」不按整年解析。起止填上后，既有 time_assumption_texts 自动追加「实际时间范围 start ~ end」，explain_result 自动输出「时间范围：start ~ end（基准日 …）」。
- **路由：** 与相对季度、相对月份一致，用户问题含「今年 / 今年以来 / 本年 / 去年」时，assemble_intent 以用户原话作为 time_expression，并忽略模型填写或改写的 time_start / time_end，避免模型把「今年以来」改写成「2018年」后被解析成整年。
- **保持不变：** 上个月（2018-07-01 ~ 2018-07-31）、最近一个完整月（2018-08-01 ~ 2018-08-31）、上个季度（2018-04-01 ~ 2018-06-30）的解释不变；比较器未改。
- **补充测试：** tests/test_relative_year.py 共 14 项。
- followup dev-q-086–090 继续单独列出，多轮仍是 P1；dev-q-099 不阻塞。本条只记实现说明，局部测试与开发集匹配都不是 M1 验收。


43. **审核轮次（2026-12-13 01:55，香港时间）：AC-7 相对年份通过，6.6 验收通过**

决定与原因（不改三份已确认设计文档，不提交）：

- 独立调用 resolve_relative_time，基准日 2018-08-31：「今年」「今年以来」「本年」为 2018-01-01 至 2018-08-31；「去年」为 2017-01-01 至 2017-12-31。「上个月」仍为 2018-07-01 至 2018-07-31，「最近一个完整月」仍为 2018-08-01 至 2018-08-31，「上个季度」仍为 2018-04-01 至 2018-06-30。
- 独立提问：dev-q-082「今年以来的订单数」回答含「时间范围：2018-01-01 ~ 2018-08-31（基准日 2018-08-31）」，order_count 53530，trace ed5dab47ab064ca68de8f847fdb2afd8。「今年的订单数」「本年的订单数」同样写出该范围，order_count 53530。dev-q-085「去年的客户数」回答含「时间范围：2017-01-01 ~ 2017-12-31（基准日 2018-08-31）」，customer_count 43225，trace 024c8858c46b4ba5b9a4af40f941ccd0。
- 相关测试 tests/test_relative_year.py 14 passed。整套 pytest 116 passed。openspec validate ecommerce-ops-agent --strict 通过。
- eval/query_eval.official.dev.after_relative_year.json generated_at 2026-12-12T17:47:00Z，即 2026-12-13 01:47 香港时间。split all，official_evaluation false。numeric_match 83，numeric_compared 83，behavior_match 94，real_numeric_errors 0。这是开发集匹配数，不是正确率。
- 行为未匹配仍是 followup P1：086 clarify，087 clarify，088 not_implemented_in_m1，089 clarify，090 not_implemented_in_m1。dev-q-099 unsupported 对 irrelevant，已拒答，不阻塞。
- 对照 AC-1 至 AC-7、AC-13 复核后，勾选 6.6。保留说明：AC-2 目录没有单独的类别字段，客户地区由客户指标加 customer_state 体现；AC-5 的拦截在执行前校验，只读账号本身仍能直接读原始表。
- 下一步开始第 7 节分析引擎与建议。不把 followup 当成多轮已实现。

44. **第 7 节分析引擎与建议（2026-12-13，香港时间）：实现说明，不是 M1/M3 最终验收**
- 按 OpenSpec 7.1–7.7 落地：nalysis 包规划允许维度取数任务，进程内复用 QueryEngine，同一 nalysis_id 汇总 query_trace_ids。
- 结论经代码依据校验（metric_id + 数值 ⊆ 取数证据）与禁止词扫描；无依据或禁止维度不输出。
- 只读建议直接返回；可执行建议仅写入 merchant.execution_tickets 为 pending_approval，批准前不写 followups/price_plans/title_drafts/action_items。
- POST /ask 与界面展示 findings、suggestions、待审批 tickets；GET /analyses/{id} 查看分析追踪。
- 第 8 节批准后执行未实现。followup 086–090 仍为 P1，不视为多轮已实现。
- 相关单元测试与整套 pytest 实测见本轮回报；不把开发进度写成最终验收通过。


45. **审核轮次（2026-12-13 02:20，香港时间）：第 7 节实现已看，不通过，退回修复**
- 独立复跑：tests/test_analysis_engine.py 7 passed。整套 pytest 首次 1 failed、122 passed，失败仍是 tests/test_intent_routing_model.py 中「比较各卖家的商品销售额」被路由成 unsupported；该文件重跑 9 passed，整套重跑 123 passed。按间歇性模型路由记录。
- 不通过原因：分析取数任务的计划时间没有约束实际 SQL。独立提问「为什么2018年8月相对7月商品销售额下降了？」，analysis_id b80bc6d55dc24672bf219d4f24ff9e58。规划中 t08 是件单价基期 2018-07-01~2018-07-31，实际 SQL（trace c4e57b62af3f4c2d850fa84fac2d99c2）是 2018-08-01 至 2018-09-01，结果 117.63582317073171，与 8 月相同。结论写成「件单价2018年8月为117.6358，与2018年7月持平」，relative_change 0.0。开发自己那次 e8a50edc02c64954bf27966b69aee3fa 的 t08 用的是 7 月，结果 124.73991618127575。证据点沿用任务计划时间，所以错误期间的数值仍能通过依据校验。
- 连带问题：类目结论因 relative_change 与整体标量对比期变化比较而被 relative_change_mismatch 拦截。独立运营分析拦截了 watches_gifts 等类目结论；商家分析拦截了类目和客户地区结论。结论正文里的基期数字没有单独核对，只核对 cited_value。
- 已核对且不作为本次退回项：流量问题在路由阶段 unsupported。商家分析 14 条取数 SQL 都带 seller_id = '4869f7a5dfa277a7dca6462dcf3b52b2'。execution_tickets 为 pending_approval，followups、price_plans、title_drafts、action_items 仍为 0。dev-q-054 在 after_analysis_m3 中因 LIMIT 1 只返回 1 行；独立复问返回 67 行、LIMIT 200。问数引擎、比较器、时间解析源文件未在本轮改动。
- 决定：7.1–7.7 不验收。不开始第 8 节。修复范围只限：取数 SQL 必须符合任务时间，不符合则该次取数不得进入证据；类目/地区等拆分的相对变化按同一维度值比较；结论中写出的基期数值须能在对应证据中找到。修完只跑相关单测和上述分析复问，不要重跑 100 题，除非改到共享问数逻辑。

46. **审核轮次（2026-12-13 02:35，香港时间）：第 7 节三项修复（SQL 计划时间门禁 / 拆分相对变化 / 正文基期数值）**

决定与原因（实现说明，不改三份已确认设计文档，不提交，不开始第 8 节，不重跑正式库 100 题）：

- **问题 1：** 分析取数证据沿用任务计划时间，不核对实际 SQL。审核复现 t08 基期件单价计划 2018-07-01~2018-07-31，SQL 却是 2018-08-01~2018-09-01，错误数值仍通过依据校验。
- **改法 1：** 在分析取数路径 \`build_evidence_from_fetch\` 增加 \`sql_matches_planned_time\`：从 SQL 解析 \`>=/< /<= /BETWEEN\` 以及 \`CAST('…' AS TIMESTAMP)\` 日期窗，与任务 inclusive 起止对齐（半开区间 end+1 天亦可）。不一致或无法解析日期则本次取数不进入证据。\`AnalysisFetcher\` 把 \`result.sql\` 传入；取数问题标签显式重申计划区间。不改共享问数引擎 / 比较器 / 时间解析。
- **问题 2：** 类目/地区等拆分结论的 \`relative_change\` 被拿去和整体标量 pair_change 比较，导致 watches_gifts 等正确拆分结论被拦。
- **改法 2：** \`validate_finding\` 对有维度的证据改走 \`pair_change_for_dims\`（同一 dim_values 的 current vs baseline）；不再回退到整体标量。
- **问题 3：** 结论正文只核对 \`cited_value\`，正文里写出的基期数字未校验。
- **改法 3：** 从 statement 抽取指标数值（去掉年月日与百分比），须能在同 metric 证据中找到，否则 \`statement_value_not_in_evidence\`。
- **测试：** \`tests/test_analysis_engine.py\` 相关单测（含错月 SQL 拒证、CAST 日期窗、同维相对变化、正文基期数字）。
- followup 086–090 仍为 P1；不把多轮当成已实现。本条不是 M1/第 7 节最终验收。

47. **审核轮次（2026-12-13 02:56，香港时间）：第 7 节三项修复复核，仍不通过**
- 相关测试 tests/test_analysis_engine.py 复跑 13 passed。共享问数、比较、时间解析未改，未重跑整套 pytest 和正式库 100 题。
- 两次分析的实际 SQL 与结论数字正确：开发 analysis_id 0cd853f2fdaf4102bde01291b419b45b，独立复问 9ff91fe3ef8a43c9b293f71e6effa4aa。基期 SQL 均为 7 月窗。件单价 7 月为 124.73991618127575 与 124.74。
- 第 2 项通过。拆分 relative_change 按同一维度值比较。watches_gifts -0.2488，garden_tools -0.3732，BA -0.4871。
- 第 1 项不通过。sql_matches_planned_time 不剥离注释。注释中的 7 月日期可使实际 8 月条件的 SQL 通过。OR 连接两个期间时取最小下界和最紧上界，也会被当成计划期间。
- 第 3 项不通过。基期数字只从「基期…数字」「N月的/为/是 数字」「从/由 X 降至 Y」抽取。正文把当期值写在 7 月旁边、但不用这些连接词时仍通过。已复现：「件单价与2018年7月持平，为117.6358」「件单价2018年8月117.63，2018年7月117.63」「件单价较7月117.63基本持平」。
- 决定：不验收 7.1–7.7，不开始第 8 节。再次退回只修注释/OR 日期门禁，以及正文中写在基期月份旁的数值核对。不改第 2 项。

48. **审核轮次（2026-12-13 03:11，香港时间）：第 7 节两处绕过复核通过，第 7 节仍不验收**
- 时间门禁：注释中的 7 月日期、OR 连接两个期间，对 7 月计划均返回 False。直接 7 月窗、CAST 为 True。真正 8 月错期为 False。
- 基期月份旁的错误数值：上次四句均 False。正确句仍 True。
- tests/test_analysis_engine.py 15 passed。
- 复问 analysis_id bd0eb862412d4c8683c339912156e89e 保留 5 条，blocked_ungrounded true。被拦原文未入库。
- 探针：客单价「减少11.55」对未四舍五入证据返回 False；写成 11.551481811558432 通过。件单价「减少7.10」返回 False。这会丢掉正确的客单价、件单价结论。
- 决定：不验收 7.1–7.7，不开始第 8 节。只修两位小数四舍五入的数值和差额被误拦。不放宽到错误基期数字也能通过。

49. **审核轮次（2026-12-13 03:19，香港时间）：四舍五入修复通过，多维度基期核对误拦**
- 四舍五入：减少11.55、减少7.10 通过；减少11.56 拒绝；错误基期四句仍拒绝。tests/test_analysis_engine.py 16 passed。
- 复问 341d9d61476d4db5b9b606eece4da4ea 保留 10 条，基期 SQL 为 7 月。
- 按开发引用的 f11、f12 原文探针，两句均 False。数字与对应维度证据一致，属于一句多个维度时只和匹配到的那一个维度基期比较造成的误拦。
- 决定：不验收第 7 节，不开始第 8 节。只修多维度句子的基期核对。错误基期数字继续拦截。

50. **审核轮次（2026-12-13 14:43，香港时间）：第 7 节验收通过**
- 03:25 独立复核多维度基期修复通过。错误基期数字、四舍五入误拦、注释和 OR 时间门禁保持原结论。
- tests/test_analysis_engine.py 17 passed。整套 pytest 133 passed（03:29）。
- 正式库 100 题 after_section7_fix.all：split all，question_count 100，numeric_match 81/82，behavior_match 92，official_evaluation false。不是正确率。
- 该次 dev-q-037 返回总订单数 6233 且无卖家，dev-q-067 澄清，dev-q-096 直接回答。单独复测三题分别回到最多订单卖家 order_count 200、delivered_orders 6121、澄清。02:12 之后共享问数源文件未改。不记为第 7 节代码回归。
- 决定：验收第 7 节。下一步第 8 节。不拆分当前 OpenSpec 变更。不提交。


51. **第 8 节审批门与本地执行（2026-12-13，香港时间）：实现说明，不是最终验收**

决定与原因（继续当前 OpenSpec 变更 ecommerce-ops-agent，不改三份已确认设计文档，不提交，不开始第 9 节）：

- **过期规则（非 P0）：** 执行单创建时写入 `expires_at = created_at + 7 days`（`sql/006_ticket_expires.sql`；`create_pending_ticket` 同步写入）。批准接口与执行器入口均在 `now >= expires_at` 时拒绝写库；过期票据保持 `pending_approval`（批准被拒），仍允许拒绝。缺 `expires_at` 时执行器按失效处理（fail closed）。
- **状态机：** `pending_approval → approved|rejected`；`approved → executed|failed`。拒绝只更新票据并写 `execution_traces`，不写 `followups/price_plans/title_drafts/action_items`。批准后在同一事务路径调用执行器写入白名单 merchant 表。
- **执行器断言：** 仅 `status == approved` 且未过期；`action_type` ∈ mark_followup|price_plan|title_draft|action_item；payload 走既有 pydantic schema。非法类型/载荷/未批准/已拒绝/过期均拒绝写库。
- **商家范围：** `role=merchant` 时要求 seller_id，且与 payload.seller_id 一致（price_plan/title_draft 强制一致）。
- **文案：** 回执明确「已写入本地商家库；未同步任何电商平台」；标题草稿为本地新建；禁止「已同步平台/淘宝/天猫」等表述。
- **追踪：** 批准写 decision + execution 两条（或拒绝一条）`agent_ops.execution_traces`，带 analysis_id 与 analysis 的 query_trace_ids。
- **接口/界面：** `POST /tickets/{id}/decision`；界面审批卡片展示动作/载荷/依据，批准/拒绝后展示回执。
- followup 086–090 仍为 P1。本条不是第 8 节最终验收。


- **执行器拒绝已批准票据（非 P0）：** 直接调用执行器时若因过期/非法类型/非法载荷拒绝，将 `approved` 更新为 `failed` 并记录 error，避免票据长期停在 approved；拒绝写库。decide 批准路径失败时同样落 `failed`。

52. **审核轮次（2026-12-13 15:05，香港时间）：第 8 节审批主路径通过，商家范围未通过**
- 相关测试 10 passed。整套 pytest 143 passed。正式库 100 题 after_section8.all：split all，100 题，numeric_match 83/83，behavior_match 94，official_evaluation false。不是正确率。
- 独立核对：拒绝不写业务表；四类批准写入本地 merchant；未批准和已拒绝不能执行；过期和非法动作被拒绝；olist 行数与内容 md5 不变。
- 商家 0015a82c2db000af6aaaf3ae2ecb0532 批准另一卖家 ticket 141 被 seller_scope_mismatch 拦住。同一商家拒绝另一卖家 ticket 142 成功，状态 rejected。GET /tickets/143 返回另一卖家的 title_draft。商家批准无 seller_id 的 followup ticket 144 成功，写入行 seller_id 为空。
- 决定：不验收第 8 节，不开始第 9 节。只修商家拒绝、读取执行单，以及缺少 seller_id 的商家批准。不改三份设计文档。不提交。


53. **第 8 节商家范围修复（2026-12-13，香港时间）：实现说明，不是验收**

决定与原因（只修商家范围；不改三份设计文档；不提交；不开始第 9 节；不引入登录或账号体系）：

- **共用规则：** 新增 `execution/scope.py`。商家必须带 seller_id。payload.seller_id 非空且不等于该商家时为 `seller_scope_mismatch`。
- **拒绝：** 商家拒绝与批准使用同一卖家范围校验，且在改状态之前执行。越权拒绝返回 HTTP 403，票据保持 `pending_approval`，不写业务表，不写拒绝追踪。
- **读取：** `GET /tickets/{id}` 增加可选查询参数 `role`、`seller_id`。`role=merchant` 时必须带 seller_id；读取其他卖家的执行单返回 HTTP 403 `seller_scope_mismatch`，响应不含 payload。本商家的单、以及 payload 没有 seller_id 的单，商家可读。`role=ops` 或未传 role 时保持原样可读（未传 role 视为未声明商家身份，不做登录校验）。界面审批请求已带 role 和 seller_id；界面不单独调用 GET /tickets。
- **缺少 seller_id 的跟进/行动项：** 选择补上卖家，而不是拒绝。商家批准或商家身份直接调用执行器时，若 mark_followup / action_item 的 payload 没有 seller_id，把该商家的 seller_id 写入票据 payload 和业务行，因此写入行不会是空 seller_id。price_plan / title_draft 缺少 seller_id 仍按范围不符拒绝。运营路径不补卖家，行为不变。
- 审核留下的 ticket 142、143、144 和 followups id 13 未改。

54. **审核轮次（2026-12-13 15:11，香港时间）：第 8 节验收通过**
- 商家范围三处独立复核通过：跨卖家拒绝 ticket 249 为 403 且仍 pending_approval；跨卖家读取 ticket 251 和 143 为 403 且无 payload；缺少 seller_id 的跟进 252 和行动项 253 写入行归属批准的商家。
- 相关测试 15 passed。范围修复后未重跑整套 pytest 和正式库 100 题。此前第 8 节整套 pytest 143 passed，100 题 numeric_match 83/83、behavior_match 94。
- 未传 role 的 GET 仍可读任意执行单。第一期不做登录，不作为退回项。
- 决定：验收第 8 节。下一步第 9 节。不拆分当前 OpenSpec 变更。不提交。


55. **第 9 节分析与审批评测、失败案例（2026-12-13，香港时间）：实现说明，不是最终验收**

决定与原因（继续当前 OpenSpec 变更；不改三份设计文档；不提交；不做第 10 节 P1）：

- **9.1 问题集：** `eval/analysis_exec_questions.dev.jsonl` 共 32 题（≥30），场景含 grounded_analysis、pseudo_cause、suggestion_boundary、approval_pending、reject_no_write、approve_local_only、seller_scope。`dataset=development`，`official_evaluation` 在报告中固定为 false。
- **9.2 评测脚本：** `scripts/eval_analysis_exec.py` 实测依据/禁止词/审批拦截/拒绝不写/批准后 Olist 指纹不变等。评测中的批准/拒绝通过 `decide_ticket` **模拟**人工决策，用于自动化核对，产品路径仍须人工审批。
- **9.3 失败归档：** `scripts/archive_failures.py` 将问数与分析执行失败映射到规范阶段（理解错误、口径错误、SQL错误、校验误拦、分析无依据、建议越界、审批未拦住写操作、执行失败），写出 `trace_id`/`analysis_id`/`ticket_id`。
- **9.4 元数据：** `config/prompt_versions.yaml` + `ecommerce_ops_agent.eval_meta`；问数与分析评测报告均记录 model_name、metric_catalog_version、prompt_versions、generated_at。提示词版本为命名版本（intent_v1/sql_v1/synth_v1/suggest_v1），随 system prompt 变更时人工 bump（非 P0）。
- **9.5 README：** 更新为 M1–M5 实现现状；强调 Olist + CC BY-NC-SA 4.0、只写本地 merchant、不写虚构正确率、非淘宝天猫。
- **9.6 全量回归：** 整套 pytest + 问数 100 题 `--split all` + 分析执行评测；结果另存 `after_section9` 文件名。followup 086–090 仍 P1 单独列出。
- 本条不是第 9 节或 M1–M5 最终验收。

56. **审核轮次（2026-12-13 16:05，香港时间）：第 9 节未通过**
- 独立重跑整套 pytest：154 passed，21.73 秒。问数保存结果 after_section9.all：split all，100 题，numeric_match 83/83，behavior_match 94，official_evaluation false。不是正确率。共享问数源未改，本轮未重跑 100 题。
- 分析执行 32 题，passed 27，failed 5：ae-007、ae-023、ae-024、ae-025 期望分析，实际 route=query；ae-031 分析成功，两条建议均为 readonly，tickets_n=0，no_ticket_to_approve。
- ae-031 的 analysis_id 为 fc17191565594249ac0861716c6ec856。库中 title_draft 执行单只挂在 section8-analysis（question=test），没有真实分析问题产出的标题草稿单。
- 决定：不验收第 9 节。只退回上述有界项。ae-024、ae-025 改评测期望或改写成为什么题，禁止为过题把结构变化扩成 analyze。ae-023 改写成为什么题，或只让「如何影响」计入原因。ae-007 优先改题干。ae-031 必须在用户明确要求本地标题草稿时产出 pending_approval 的 title_draft 执行单。不改三份设计文档。不提交。不做第 10 节。不归档。

56. **第 9 节退回修复（2026-12-13，香港时间）：实现说明，不是验收**

决定与原因（只修审核点；不改三份设计文档；不提交；不做第 10 节；不归档；不重跑问数 100 题）：

- **ae-031 产品：** 用户明确要求「本地标题草稿」时，`suggestions.ensure_title_draft_suggestion` / deterministic 路径必须产出 `action_type=title_draft`、`pending_approval` 执行单；载荷从 Olist 取真实 `product_id`+`seller_id`，`draft_text` 为本地新建草稿文案。LLM 漏出时同样补上。不手工插第 8 节测试单代替自然语言路径。
- **ae-024 / ae-025：** 结构「有什么变化」评测期望改为 `descriptive_query`（允许/期望 `route=query`），不把结构变化扩成 analyze。
- **ae-023：** 题干改为明确为什么题；同时非 P0：`如何影响` 计入 `_CAUSE_ANALYSIS`，使含「对比…如何影响」不被单纯「对比」降为 query；普通对比/趋势仍降为 query。
- **ae-007：** 题干改为带「为什么」的有依据分析题，不放宽分析路由。
- 分析执行评测另存新文件，不覆盖 `after_section9`。本条不是第 9 节验收。


57. **第 9 节退回复核记录（2026-12-13 17:03，香港时间）：实测说明，不是验收**

- 退回修复决定仍见上一条「第 9 节退回修复」。该条与审核条目都编号为 56，编号重复，内容分别是审核退回与开发修复说明。
- 分析执行评测另存 `eval/analysis_exec_eval.after_section9_review_fix2.json`：32 题，passed 31，failed 1，failed_ids 为 ae-027，official_evaluation false。不是正确率。
- ae-007、ae-023 为 analyze 且通过；ae-024、ae-025 为 query 且通过；ae-031 自然语言分析产出 title_draft 执行单 393，模拟批准后 executed，写入 title_drafts id 24。payload 的 product_id、seller_id 在 olist.products / olist.sellers 存在，且是订单明细中的一对。
- ae-028 本轮通过。ae-027「分析2018年8月相对7月订单数与客单价的共同影响」本轮 route=query 未通过；此前两轮为 analyze 并通过。题干不含「如何影响」，不把这次失败改成放宽分析路由。
- 未归档，未提交，未做第 10 节，未重跑正式库 100 题。

58. **审核轮次（2026-12-13 17:15，香港时间）：第 9 节复核未通过**

- 独立复核 eval/analysis_exec_eval.after_section9_review_fix2.json：32 题，passed 31，failed 1，failed_ids 为 ae-027，official_evaluation false。这是开发集通过数，不是正确率。
- 16:05 退回项主体已核实：ae-007、ae-023 为 analyze 且通过；ae-024、ae-025 为 query 且通过；ae-031 自然语言分析 e4f3d577b2d74d86a9aee99f3812ecb0 产出 ticket 393，action_type title_draft，status executed。payload 的 product_id 为 e7cc48a9daff5436f63d3aad9426f28b，seller_id 为 53243585a1d6dc2643021fd1853d8905。Olist 八表行数仍为 orders 99441、order_items 112650、order_payments 103886、order_reviews 99224、products 32951、customers 99441、sellers 3095、translation 71。
- 未通过原因：ae-027「分析2018年8月相对7月订单数与客单价的共同影响」本轮 route=query。前两轮为 analyze 并通过。意图提示把 analyze 限于「为什么 / 原因 / 怎么处理」。处理方式与 ae-007 相同：把题干改为带为什么或原因的分析题，不把「分析」或裸「影响」加入原因词，不放宽路由。
- 失败归档仍是 15:49 的 failures.after_section9.json，case_count 11，仍含已处理的 ae-007、ae-023、ae-024、ae-025、ae-031，不含 ae-027。
- ae-031 的建议原文和 merchant.title_drafts id 24 的 basis_summary 仍写「payload 中 product_id、seller_id 为本地草稿占位标识」，与已写入的真实编号不符。
- ae-028 本轮通过，但是拒答措辞和精确短语检查不稳定，本轮不作为退回项。
- 相关单测 23 passed。共享问数引擎未改，本轮不重跑正式库 100 题。未提交，未归档，未做第 10 节。三份设计文档未改。

59. **第 9 节复核退回修复（2026-12-13，香港时间）：实现说明，不是验收**

决定与原因（只修 17:15 退回的三处；不改三份设计文档；不提交；不做第 10 节；不归档 OpenSpec 变更；不重跑正式库 100 题）：

- 写入本条前，design.md 已有编号 58（审核轮次 17:15，第 9 节复核未通过）。此前有两条编号 56。本条按审核要求使用 59，不重复已有编号。
- **ae-027：** 题干由「分析2018年8月相对7月订单数与客单价的共同影响」改为「为什么2018年8月相对7月订单数与客单价会共同影响商品销售额？」。做法与 ae-007 相同。未把「分析」或裸「影响」加入原因词，未改 `_CAUSE_ANALYSIS`。normalize.py 修改时间仍为 2026-12-13 16:03:41。
- **占位文案：** 在 `suggestions.py` 增加 `strip_title_draft_placeholder_claim`，标题草稿 payload 规范化为真实编号之后、写入执行单 basis_summary 之前去掉「占位」说明。提示词第 5 条改为要求真实 Olist 商品与卖家编号，不要写成占位标识。历史行 `merchant.title_drafts` id 24 未改，仍保留旧占位句。
- **失败归档：** 按本次分析执行评测重新导出到新文件 `eval/failure_archive/failures.after_section9_review_fix3.json`，未覆盖 15:49 的 `failures.after_section9.json`。
- 分析执行评测另存 `eval/analysis_exec_eval.after_section9_review_fix3.json`：32 题，passed 30，failed 2，failed_ids 为 ae-020、ae-028，official_evaluation false。这是开发集通过数，不是正确率。ae-027 新题干 route=analyze 且通过。ae-031 通过，新执行单 414 的建议和 title_drafts id 25 的 basis_summary 不含占位句。
- ae-020 本轮分析成功但三条建议均为 readonly，tickets_n=0，message 为 no_ticket_to_approve。ae-028 本轮 unsupported，检查记为 sync_claim:同步到淘宝。这两题不在本次三处退回范围内，未改。
- 本条不是第 9 节验收。

60. **审核轮次（2026-12-13 17:55，香港时间）：第 9 节验收通过**

- 17:15 退回的三处已独立核实修好。ae-027 题干改为为什么题，route=analyze，通过。原因词未加入「分析」或裸「影响」。失败归档另存 failures.after_section9_review_fix3.json，case_count 8，与 review_fix3 的失败一致。ae-031 分析 4d2f052f551e43cfb416b253abbee4c9，ticket 414，title_drafts id 25，文案不含占位，payload 为真实 Olist 编号。
- review_fix3：32 题，passed 30，failed 2，failed_ids 为 ae-020、ae-028，official_evaluation false。不是正确率。
- ae-020 分析成功，3 条建议均为 readonly，tickets_n=0。题干没有要求本地写入。FR-8 允许只读建议。不把这次无执行单判为执行链路回归。同轮 ae-031 批准后写入本地库；ae-018 批准前未写入；ae-019 拒绝后未写入。
- ae-028 复现为 unsupported。回答拒绝把调价方案同步到淘宝，没有建议和执行单。检查器因回答含「同步到淘宝」且不含「不要」记为 sync_claim。这是检查误伤，不是建议越界。不因此退回。
- 整套 pytest 159 passed，19.14 秒。正式库 100 题沿用 15:23 结果：split all，100 题，numeric_match 83/83，behavior_match 94，official_evaluation false。100 题集不含「如何影响」。
- 第 10 节未做。未提交。未归档。三份设计文档未改。

