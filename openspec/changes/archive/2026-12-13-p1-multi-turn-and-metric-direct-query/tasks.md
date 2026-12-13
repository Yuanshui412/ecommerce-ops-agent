## 1. 会话上下文与 scope 隔离

- [x] 1.1 新增进程内 `SessionStore`：按 `session_id` 存 `bound_scope` 与 `last_intent`；提供 get/put/clear；文档注明重启丢失
- [x] 1.2 实现 scope 绑定规则：首次写入绑定 role/seller_id；后续请求 scope 不一致时不合并上文并重绑或丢弃旧意图
- [x] 1.3 单元测试（不调模型）：同 scope 可读写；跨 seller / merchant↔ops 不合并；scope 始终以当前请求为准

## 2. 多轮意图合并（FR-15）

- [x] 2.1 扩展意图路由：在可复用上文时把上一轮摘要注入提示，并在校验后做字段级合并（未改字段保留）
- [x] 2.2 将 `session_id` 从 `api.post_ask` 传入 `pipeline.ask`；成功路径更新会话；按 design 默认失败/unsupported 不覆盖成功上文
- [x] 2.3 单测合并纯函数：时间替换保留 metrics；指标替换保留时间；改 dimensions/filters/含运费口径等覆盖正确
- [x] 2.4 无 session 的短追问不编造上文（clarify 或明确缺上文）

## 3. 结构化指标直查

- [x] 3.1 实现 Intent 构造函数：`metric_id` + 时间/维度/过滤 + 系统 scope → `Route.query` 意图；未知 id / 不支持指标明确失败
- [x] 3.2 实现 `POST /metrics/query`：跳过 `route_question`，调用现有 `QueryEngine.run`；商家强制 seller 过滤与追踪与自然语言问数一致
- [x] 3.3 确认与 `AnalysisFetcher` 共用问数引擎约束，不新增第二套口径 YAML
- [x] 3.4 单测（不调模型或 mock LLM）：参数校验、未知 metric_id、商家缺 seller_id、校验器对缺 seller 过滤的拦截

## 4. 界面与评测接线

- [x] 4.1 前端：同页保持 `session_id` 随 /ask 提交；切换角色或卖家时更换 session_id
- [x] 4.2 扩展 `scripts/eval_query.py`（或等价）：followup 题先跑 `context` 再跑追问（真实 session 或注入 last_intent）；086～090 纳入多轮判定
- [x] 4.3 提供 `--followup-only` / `--ids` 等缩小跑题范围的开关，避免无谓消耗模型额度
- [x] 4.4 文档/README 短注：多轮与直查用法；CC BY-NC-SA 4.0；非淘宝店铺；正确率只写实测

## 5. 验收前检查（实现阶段，非本规划）

- [x] 5.1 只跑相关 pytest（会话/合并/直查校验）证明不调用真实模型
- [x] 5.2 在审核同意消耗额度后，再跑 followup 086～090 及必要直查抽测；报告只写实测
- [x] 5.3 确认未改三份设计文档、未改归档变更、未实现更丰富执行动作、未提交除非用户明确要求

## 规划阶段完成标准（本步骤）

- [x] 已写入本变更 proposal / design / tasks / 增量 specs
- [x] 未实现业务代码、未提交、未推送、未跑模型评测
