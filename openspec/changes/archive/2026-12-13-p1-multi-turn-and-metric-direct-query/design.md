## Context

已归档变更 `openspec/changes/archive/2026-12-13-ecommerce-ops-agent` 完成 M1–M5 P0。当前代码（HEAD `ff9c58c`）中：

- `POST /ask`（`api.py`）接受 `session_id`，但只在响应里回显，**不**传入 `pipeline.ask.ask`，也无会话存储。
- 意图模型（`intent/models.py`）已区分系统 `scope` 与模型可填字段；路由提示禁止模型输出 scope。
- 分析侧已有进程内结构化取数 `analysis/fetch.py`（`AnalysisFetcher` → `QueryEngine`），第一期按归档设计**未**对外暴露 HTTP。
- 问数评测将 followup `dev-q-086`～`090` 单独列出；题面带 `context` 表示上一轮问题，多轮仍为 P1 未实现。

本变更对应归档 tasks **第 10 节**与 PRD §3.3 前两项（FR-15、结构化指标直查）。**不做** PRD §3.3「更丰富的本地执行动作」。不修改 `docs/PRD.md`、`docs/项目设计.md`、`docs/技术选型.md` 与已归档变更目录。

## Goals / Non-Goals

**Goals:**

- FR-15：同 `session_id` 下保留上一轮未改意图字段，支持「那 2 月呢 / 按卖家拆开 / 改成含运费 / 只看圣保罗州 / 那订单数呢」类追问。
- 结构化指标直查：按 metric_id 跳过自然语言理解，复用口径目录 + 问数校验/只读执行/商家范围。
- 商家范围不因会话串卖家；scope 永不由模型或会话意图改写。
- 控制真实模型 key：确定性单测默认不调模型；实现阶段再跑必要评测；**本规划阶段不跑模型评测**。

**Non-Goals:**

- 完整历史会话产品、可翻阅聊天存档、跨进程持久会话（Redis/DB 会话表）。
- 更丰富的本地执行动作类型；改审批白名单动作集合。
- 第二套指标口径或独立「问数产品」。
- MCP、多 Agent、LangChain/LangGraph、微调、Graph RAG、数据标注。
- 接入淘宝/天猫/真实店铺；修改 Olist 原始数据。
- 继续打磨第 9 节已验收范围外的 ae-020 / ae-028；重跑正式库 100 题不为 P1 规划所需。

## Decisions

### D1 会话存储：继续进程内内存

与归档设计 D8 / Open Question「会话上下文第一期只放内存」一致：实现 `SessionStore`（dict，key=`session_id`），值至少包含 `bound_scope`（role、seller_id）与 `last_intent`（可序列化意图子集）。进程重启丢失可接受。PRD「不做完整历史会话产品」→ 只保留**最近一轮**可复用意图，不存全历史。

### D2 scope 与跨卖家隔离

- 每次 `/ask` 的 scope **只**来自当前请求 `role` / `seller_id`（`build_scope`），写入合并后意图时覆盖任何模型/会话中的 scope。
- Session 在首次成功写入时绑定 `bound_scope`。若后续请求 `session_id` 相同但 role/seller_id 与 `bound_scope` 不一致：**不合并**上一轮意图，按单轮处理，并将该 session 重绑到新 scope（或等价地丢弃旧意图）。禁止把卖家 A 的 metrics/时间/过滤应用到卖家 B。
- 运营 `seller_id=null` 与商家某 seller 视为不同 bound scope。

### D3 多轮合并策略

1. 若无 session / 无 last_intent / scope 不一致 → 单轮 `route_question`。
2. 若有可复用上文：将上一轮意图摘要（metrics、time、dimensions、filters、compare、limit、route 偏好等）注入意图理解提示，并在模型输出校验后做**字段级合并**：本轮模型显式给出的非空字段覆盖；空/缺省字段保留上一轮。时间短句（「那2月呢」）应产生新的 time_expression，保留 metrics。
3. 合并后再跑现有相对时间换算、默认月、unsupported/clarify 规则。
4. 仅在本轮产生了可保存的意图（成功 query/analyze，或带完整字段的 clarify 策略由实现选定）时更新 `last_intent`；具体「失败是否刷新会话」实现时写清并单测，默认：**failed/unsupported 不覆盖**上一轮成功意图，以免追问链被一次拒答打断（若与评审意见冲突以评审为准）。

### D4 结构化直查 API

- 路径：**`POST /metrics/query`**（锁定）。
- 入参：`metric_id`、`role`、`seller_id?`、`time_start`/`time_end` 或 `time_expression`、`dimensions?`、`filters?`、`order_by?`、`limit?`、`as_of_date?`。
- 处理：校验 metric_id ∈ 口径目录（不支持类 id 走明确拒答）；`Intent(route=query, metrics=[metric_id], …, scope=build_scope(...))`；调用现有 `QueryEngine.run`；**不**调用 `route_question` / 意图 LLM。
- 与 `AnalysisFetcher` 关系：分析内部取数保持进程内；直查 HTTP 与 fetcher 都经 Intent→QueryEngine，共享校验与范围。不新建口径 YAML。

### D5 缓解归档「第一期不暴露内部 HTTP」

归档 Open Question 3 规定 M1 阶段分析取数不暴露内部 HTTP。P1 任务 10.2 / PRD §3.3 明确要求「结构化指标直查接口」。**本变更决定：** 保持 `AnalysisFetcher` 为进程内；**新增**面向客户端的 `POST /metrics/query` 作为 P1 直查，不把分析内部 HTTP 化，也不修改归档文档。若审核认为直查应仍仅进程内、无 HTTP，则属方向冲突，需审核裁定后再改 design（见 Open Questions）。

### D6 评测与 key 用量

- pytest：会话合并纯函数、scope 不一致不合并、直查请求校验、`validate_sql` 商家过滤——默认 **0 次**真实模型调用。
- 问数评测 followup：实现后用「先跑 context 题写入 session → 再跑追问」或评测脚本注入 last_intent；可加 `--ids` / `--followup-only` 减少全量。
- **本 OpenSpec 规划阶段：禁止运行会调用模型的评测或集成。**
- 正确率只写实测；本文不写任何正确率数字。

### D7 前端

原生 HTML 单页：生成或保持 `session_id`（如 `crypto.randomUUID`），每次 `/ask` 带上；切换角色/卖家时 **更换** session_id（或清空），避免跨 scope 复用。直查可为简单调试表单或暂仅 API，不阻塞 P1 核心。

### D8 明确不做

PRD §3.3 第三项更丰富本地执行动作；不改三份设计文档与归档变更；不提交/不推送作为本规划步骤的一部分。

## Risks / Trade-offs

- **[Risk] 模型仍可能把追问打成 clarify** → 字段级合并 + 用例单测 + followup 评测；必要时对明显时间替换/指标替换加确定性启发式（仍禁止模型写 scope）。
- **[Risk] 内存会话在多 worker 下不共享** → 第一期单进程 uvicorn 可接受；文档注明；不引入 Redis。
- **[Risk] 直查仍走 LLM SQL 生成，可能耗 key** → 与现网问数相同；单测绕过 SQL 生成测校验；评测控制题量。
- **[Trade-off] 只保留上一轮意图** → 满足 FR-15 示例，不做聊天产品。
- **[Trade-off] scope 不一致时丢弃上文** → 优先防串卖家，牺牲跨角色「同一 session 续问」。

## Migration Plan

- 绿场增量：新模块 + API 行为扩展；旧客户端不传 session_id 时行为与现网单轮一致。
- 无需 DB migration。
- 回滚：关闭会话合并与直查路由即可；不影响 merchant/olist 数据。

## Open Questions

1. **直查是否必须暴露 HTTP：** 本 design 按 PRD/tasks 选择 `POST /metrics/query`。若审核要求 P1 仍仅进程内函数、无新 HTTP，请裁定后改 agent-interface delta。
2. **失败轮是否覆盖 last_intent：** 默认不覆盖成功上文；若希望每次响应都刷新，请确认。
3. **文档冲突记录（不自行改方向）：** 归档设计「第一期不暴露内部 HTTP」vs 本 P1「结构化指标直查接口」——已用 D5 解释为阶段不同；待审核确认。三份设计文档正文不改。

## 实现期记录

1. 会话存储：实现进程内 SessionStore（intent/session.py），按 session_id 存 bound_scope + last_intent；重启丢失。跨 seller / merchant↔ops 时 get_reusable_intent 清空旧意图、不合并。
2. 失败不覆盖：pipeline.ask 仅在 query/analyze 且 status==ok 时 put 会话；failed / unsupported / clarify / irrelevant 不覆盖上一轮成功意图（单测覆盖）。
3. 多轮合并：intent/merge.py 字段级合并；route_question(..., previous_intent=) 注入上一轮摘要并合并；无上文的短追问走 clarify，不编造。
4. 直查 HTTP：锁定并实现 POST /metrics/query（query/direct.py + api.py）。跳过 route_question，经 build_direct_intent → QueryEngine.run；AnalysisFetcher 仍进程内，不改成 HTTP。共用同一 YAML 口径与校验。
5. 评测接线：scripts/eval_query.py 增加 --ids / --followup-only / --followup-mode；followup 默认 two_turn（真实两轮 ask + 同 session_id）。086–090 本实现轮未跑（等审核同意耗 key）。
6. 前端：static/index.html 保持 session_id；切换角色/卖家更换 session。
7. 范围：未做更丰富本地执行动作；未改三份设计文档与归档变更；未提交/未推送。
8. 默认月不覆盖上一轮时间：assemble_intent 在本轮问题没有时间提示时清掉模型时间，_apply_time 随后为带指标的 query 填入默认月，且发生在 merge_intent_fields 之前。合并时若本轮 time_range.is_default 为真且上一轮已有时间，保留上一轮时间；本轮若是用户指定时间，仍覆盖上一轮时间。丢弃的默认月所附带的默认时间假设不写入合并结果，避免说明里出现已被保留时间之外的默认区间。未改路由原因词、商家范围规则或无关问数行为。新增单测经 route_question 的合并路径（模型桩，不调用真实模型）。
9. 裸月份追问落到上一轮年份：多轮合并后，若本轮追问是不带年份的月份（如「那2月呢？」「2月」），且上一轮时间范围或表达式含年份，则用该年份把该月解析为日历起止，并写入合并后的 time_range.start/end。之后 router 再次调用 _apply_time 时，resolve_relative_time 在已有 explicit_start/explicit_end 时原样保留，不会清掉这些日期。不改没有上一轮意图的单轮时间解析，不改路由原因词和商家范围。单测用模型桩经 route_question 断言上一轮 2018-01 的 gmv 后，「那2月呢？」得到 metrics 仍含 gmv，时间为 2018-02-01 至 2018-02-28。
10. 无上文短追问判定误伤单轮趋势题：looks_like_bare_followup 的正则含「按.+看」，router 在 previous_intent 为空时把「按月看商品销售额趋势」「按周看订单数」「按季度看商品销售额」「按日看订单数」以及 dev-q-021 至 dev-q-035 的完整单轮趋势题判成短追问，直接返回「缺少上一轮问题上下文」的 clarify。修改：从该正则去掉「按.+看」，保留「按.+拆」，因此「按卖家拆开看看」仍算短追问。无上文时，「那2月呢？」「按卖家拆开看看」「改成含运费的」「只看圣保罗州」「那订单数呢？」仍 clarify，不编造上文。补了不调用模型的单测。未改默认月保留上一轮时间，也未改裸月份追问落到上一轮年份。
11. 短追问被标成 execute_followup 时回到上一轮 query：验收两轮评测中 dev-q-089 的上一轮「订单数是多少？」成功且 route 为 query，追问「只看圣保罗州」得到 got_route=execute_followup、got_status=not_implemented。merge_intent_fields 从 current.route 取值，只有本轮是 clarify 或 unsupported 时才会回到上一轮 query；本轮若是 execute_followup 会原样保留，ask.py 随后把 execute_followup 返回为 not_implemented。修改：仅当存在可复用上一轮、上一轮 route 是 query、本轮是短追问、本轮 route 是 execute_followup、合并后已有 metrics、且本轮不是执行指令（执行、批准、草稿、执行单）时，把合并后的 route 改回上一轮的 query。无上文短追问仍 clarify。不把完整单轮趋势题重新判成短追问。不把真实执行请求改成问数。未改直查、商家范围、三份设计文档和已归档变更。补了不调用真实模型的单测。
