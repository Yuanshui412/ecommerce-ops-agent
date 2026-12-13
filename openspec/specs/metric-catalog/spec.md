# metric-catalog Specification

## Purpose
以 YAML 维护唯一指标口径目录，供问数解释与分析引用同一套业务定义，避免口头口径漂移。
## Requirements
### Requirement: 口径目录字段完整
系统 SHALL 以 YAML 维护指标口径目录。每个指标 MUST 包含：名称、同义说法、业务定义、计算公式、粒度、默认过滤、时间字段、单位、注意事项、是否派生。口径目录 SHALL 是回答中「口径说明」与分析结论引用的唯一来源。

#### Scenario: 回答引用目录中的口径
- **WHEN** 用户完成一次成功的商品销售额问数
- **THEN** 回答中的口径说明与目录中该指标定义一致，并声明默认过滤与是否含运费

### Requirement: 已确认销售与默认时间口径
系统 SHALL 将默认时间字段定义为 `order_purchase_timestamp`，金额单位为巴西雷亚尔（BRL）。商品销售额 MUST 定义为 `SUM(order_items.price)`，不含运费，并排除 `canceled` 与 `unavailable`；用户明确要求含运费时 MUST 使用 `price + freight_value`。卖家侧销售额 MUST 以明细 `price` 为准，不得用订单级 `payment_value` 拆分多卖家订单。目录 MUST 覆盖销售、订单、评价、履约、客户地区、支付（运营）等类别。统计客户数 MUST 使用 `customer_unique_id`，不得用订单级 `customer_id` 计数。

#### Scenario: 客户数按 customer_unique_id 统计
- **WHEN** 用户询问客户数或复购客户数
- **THEN** 系统按 `customer_unique_id` 去重统计，不按 `customer_id` 计数

#### Scenario: 默认销售额不含运费
- **WHEN** 用户询问销售额且未声明含运费
- **THEN** 系统按商品销售额口径计算并在回答中声明不含运费及状态过滤

#### Scenario: 卖家销售额不用支付金额拆分
- **WHEN** 商家角色查询本卖家销售额
- **THEN** 计算基于 order_items.price 归属，不按 payment_value 按卖家拆分

### Requirement: 客单价与件单价默认口径
系统 SHALL 将客单价默认定义为含运费成交额 / 订单数，其中含运费成交额为 `SUM(price + freight_value)` 并沿用商品销售额的状态过滤；回答 MUST 说明客单价采用该默认口径。件单价 MUST 定义为商品销售额 / 销量（销量为 `order_items` 行数）。

#### Scenario: 客单价使用默认口径并说明
- **WHEN** 用户询问客单价且未另行指定口径
- **THEN** 系统按含运费成交额 / 订单数计算，并在回答中说明该默认口径

#### Scenario: 件单价按商品销售额计算
- **WHEN** 用户询问件单价
- **THEN** 系统按商品销售额 / 销量计算，商品销售额不含运费

### Requirement: 退款等无原始字段的口径诚实性
对数据中不存在的退款金额记录，口径与问数行为 MUST 将其视为不支持；若提供近似，MUST 明确说明可用取消订单近似且需用户确认，不得静默当作退款。

#### Scenario: 退款问题不静默冒充
- **WHEN** 用户询问退款金额
- **THEN** 系统说明数据无退款记录；若提示取消订单近似，必须标明近似性质

