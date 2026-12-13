# data-foundation Specification

## Purpose
建立 Olist 公开数据导入、只读问数视图与多 schema 隔离，使问数与执行分别落在只读与本地可写分区上。
## Requirements
### Requirement: 导入 Olist 八张核心表
系统 SHALL 将 Olist Brazilian E-Commerce 公开数据集的八张 CSV 导入 PostgreSQL，并保留原始表名与字段名；地理坐标表（geolocation）第一期 MUST NOT 导入。导入 MUST 可重复执行，且导入后行数 MUST 与源 CSV 一致：orders 99,441；order_items 112,650；order_payments 103,886；order_reviews 99,224；products 32,951；customers 99,441；sellers 3,095；product_category_name_translation 71。系统 SHALL 记录数据来源、许可（CC BY-NC-SA 4.0）与导入时间。系统 MUST NOT 将数据表述为已接入淘宝、天猫或真实线上店铺后台。

#### Scenario: 首次导入成功且行数核对通过
- **WHEN** 操作者对齐全八张 CSV 执行导入流程
- **THEN** 八张表均存在且行数与上述验收数一致，并留下来源与许可记录

#### Scenario: 重复导入保持一致
- **WHEN** 在已有导入结果上再次执行同一导入流程
- **THEN** 系统仍可完成导入，且最终行数仍与源 CSV 一致

#### Scenario: 不导入地理坐标表
- **WHEN** 导入流程完成
- **THEN** 数据库中不存在 geolocation 原始业务表作为问数数据源

### Requirement: 多 schema 与只读隔离
系统 SHALL 在同一 PostgreSQL 实例内划分至少三个逻辑分区：`olist`（原始表与问数视图，应用只读）、`merchant`（本地商家库，可写）、`agent_ops`（追踪与评测元数据，可写）。问数执行所用数据库角色 MUST 无法对 `olist` 原始表与问数视图执行 INSERT、UPDATE 或 DELETE。应用写库角色 MUST NOT 拥有修改 `olist` 数据的权限。

#### Scenario: 只读角色拒绝改写 Olist
- **WHEN** 使用问数只读角色对任意 `olist` 表或视图发起写语句
- **THEN** 数据库拒绝该写操作

#### Scenario: 写库角色不能改 Olist
- **WHEN** 使用应用写库角色尝试修改 `olist` 原始表
- **THEN** 数据库拒绝该写操作

### Requirement: 问数视图封装易错逻辑
系统 SHALL 提供仅供问数访问的派生视图，至少包括订单明细级 `v_order_items`、订单×卖家级 `v_orders`、订单评价去重级 `v_order_reviews`、支付级 `v_payments`，封装卖家归属、状态与时间字段、类目英文名、延迟送达与送达天数等派生字段。原始表与问数视图 SHALL 存放在单一 `olist` schema 中。`v_order_reviews` MUST 按订单去重：同一订单有多条评价时，取 `review_answer_timestamp` 最新的一条。问数路径 MUST 只访问问数视图白名单，不得直接依赖未授权的原始表拼装。

#### Scenario: 同一订单多条评价只保留最新一条
- **WHEN** 某订单在 `order_reviews` 中有多条评价
- **THEN** `v_order_reviews` 中该订单只有一条评价，且为 `review_answer_timestamp` 最新的一条

#### Scenario: 问数只走视图白名单
- **WHEN** 问数引擎生成并校验 SQL
- **THEN** 允许引用的关系仅限问数视图白名单中的对象

### Requirement: 本地商家库表结构就绪
系统 SHALL 在 `merchant` schema 中提供本地可执行动作所需表，至少包括：跟进标记（followups）、本地调价方案（price_plans）、标题/说明草稿（title_drafts）、行动项/备注（action_items）、执行单（execution_tickets）。这些表 MUST 逻辑关联 product_id / seller_id，但 MUST NOT 通过数据库外键强制改写 Olist。标题草稿表示新建草稿，因为 Olist 不含原商品标题。

#### Scenario: merchant 表可用于本地写入
- **WHEN** 审批通过后的本地执行器写入跟进标记或标题草稿
- **THEN** 数据落入 `merchant` 对应表，且 `olist` 原始表行数与内容不变

