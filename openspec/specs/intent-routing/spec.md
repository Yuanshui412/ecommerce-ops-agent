# intent-routing Specification

## Purpose
将用户自然语言问题解析为结构化意图并路由到问数、分析、追问、不支持或执行跟进，保证后续阶段输入稳定可记录。
## Requirements
### Requirement: 结构化意图与路由
系统 SHALL 在进入取数或分析前输出结构化意图，至少包含：route、metrics、时间范围或原话、对比对象、维度/过滤/排序/limit、analysis_focus、assumptions、追问或 unsupported 原因。route MUST 属于：`query`、`analyze`、`clarify`、`unsupported`、`irrelevant`、`execute_followup`（或设计等价命名）。`scope`（角色与 seller_id）MUST 仅由系统根据**当前请求**的 role / seller_id 填入，不得信任模型输出，也 MUST NOT 从会话中保存的上一轮意图复制为权限来源。

#### Scenario: 纯问数路由
- **WHEN** 用户提出可回答的单指标经营问题且必要条件齐全
- **THEN** route 为 query，并带上指标与时间等信息进入问数支路

#### Scenario: 分析类路由
- **WHEN** 用户提出「为什么某月销售额比上月低」类问题
- **THEN** route 为 analyze，并进入分析支路

#### Scenario: 会话不能改写 scope
- **WHEN** 请求携带 session_id，且会话中存有上一轮意图，同时当前请求 role/seller_id 由调用方给出
- **THEN** 合并后的意图 scope 仍等于当前请求的 role/seller_id；若模型或会话载荷中出现其它 seller_id/role，系统忽略之

### Requirement: 相对时间按数据基准日换算
数据截止于 2018 年。用户使用「上个月」「最近 30 天」等相对时间时，系统 SHALL 按固定数据基准日解释，默认基准日为 2018-08-31；回答 MUST 写明基准日与实际时间范围。2018-09 与 2018-10 因订单极少，MUST 视为不完整月，不得当作默认完整经营期。

#### Scenario: 相对时间解释
- **WHEN** 用户在默认基准日设定下询问「上个月销售额」
- **THEN** 系统换算到相对 2018-08-31 的上一完整月，并在回答中写明实际范围与基准日

### Requirement: 歧义追问
当缺少必要条件且无合理默认时，系统 SHALL 追问且一次只追问一件事，并给出选项；有合理默认时 MUST 直接采用并在回答中声明。仅缺时间时可采用最近完整月或有效数据期并声明；仅缺是否含运费时可采用默认销售额口径并声明。追问路径 MUST NOT 执行取数写库。

#### Scenario: 缺少指标时追问
- **WHEN** 用户说「最近卖得怎么样」且无法唯一推断指标与时间
- **THEN** 系统返回 clarify，提出单项追问与选项，且不执行 SQL、不写商家库

#### Scenario: 仅缺时间使用默认并声明
- **WHEN** 用户询问明确指标但未给时间，且存在默认完整月策略
- **THEN** 系统不追问时间，使用默认时间并在 assumptions 中声明

### Requirement: 数据不支持与无关问题
对流量、转化、库存、利润、按商品名搜索、退款金额等数据不支持的问题，系统 SHALL 明确拒答并说明原因，MUST NOT 编造数字。无关问题 SHALL 返回说明而不进入问数或分析。若存在近似口径，系统 MAY 询问是否改用，但 MUST 在用户确认前不按近似静默作答。

#### Scenario: 转化率拒答
- **WHEN** 用户询问转化率或访客相关指标
- **THEN** route 为 unsupported，说明缺少流量类字段，不返回伪造数值

#### Scenario: 库存问题拒答
- **WHEN** 用户询问库存剩余或补货数量
- **THEN** 系统拒答并说明数据不支持

### Requirement: 多轮意图合并（FR-15）
当请求携带有效 `session_id` 且会话中存在与**当前请求 bound scope 一致**的上一轮可复用意图时，系统 SHALL 支持依赖上文的追问：将本轮用户明确改动的字段覆盖到上一轮意图，未改动的 metrics、时间、维度、过滤、对比、limit 等 MUST 保留。无 session、会话为空、或 bound scope 与当前请求不一致时，MUST 按单轮处理，且 MUST NOT 复用另一卖家/角色的上一轮字段。合并后若仍缺必要条件，按既有 clarify / 默认规则处理。本能力不要求完整历史会话产品，只要求最近一轮可复用意图。

#### Scenario: 时间追问保留指标
- **WHEN** 上一轮意图为查询 2018-01 商品销售额（gmv），本轮问题为「那2月呢？」且 session 有效、scope 一致
- **THEN** 合并后 metrics 仍含 gmv，时间落到 2018-02，route 为可执行的 query（或等价成功问数路径），不因缺指标而 clarify

#### Scenario: 改指标保留时间
- **WHEN** 上一轮为默认完整月「销量」，本轮为「那订单数呢？」且 session 有效、scope 一致
- **THEN** 合并后时间范围与上一轮一致，metrics 改为订单数口径，进入问数支路

#### Scenario: 跨卖家会话不串范围
- **WHEN** session_id 下上一轮 bound scope 为商家 seller_A，本轮请求 role=merchant 且 seller_id=seller_B
- **THEN** 系统不合并 seller_A 的上一轮意图字段；按 seller_B 单轮处理（或拒绝复用），且后续问数/写入不得出现 seller_A 数据

#### Scenario: 无会话的追问短句
- **WHEN** 用户发送「那2月呢？」但未提供 session_id 或会话中无上一轮意图
- **THEN** 系统不假装记得上文；按单轮规则 clarify 或 unsupported/说明缺少上文，不得编造指标与数值

