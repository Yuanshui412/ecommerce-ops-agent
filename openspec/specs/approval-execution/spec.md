# approval-execution Specification

## Purpose
对会改数据的建议施行人工审批门，仅在批准后将白名单动作写入本地商家库，并保证 Olist 原始数据不被修改。
## Requirements
### Requirement: 审批展示与决定
任何可执行建议在写入前 MUST 展示：动作类型、将写入的字段与值、数据依据摘要、影响范围。用户 MUST 能选择批准或拒绝。拒绝时 MUST NOT 写库，并记录拒绝（可选原因）与时间。批准后 MUST 执行写入并记录成功或失败；失败 MUST 标记失败，不得假装成功。

#### Scenario: 用户拒绝不改库
- **WHEN** 用户对某执行单选择拒绝
- **THEN** 执行单状态为 rejected，目标 merchant 表无对应新写入，并留下拒绝记录

#### Scenario: 用户批准后写入并回执
- **WHEN** 用户批准合法执行单且载荷通过 schema 校验
- **THEN** 系统写入本地商家库并返回执行结果与记录 ID；状态为 executed 或 failed

### Requirement: 无批准禁止写
代码层 MUST 强制：没有「已批准」（approved）状态的执行单，写入接口直接拒绝。执行器入口 MUST 断言票据状态为 approved 且未过期，否则拒绝写库。

#### Scenario: 未批准调用写入口被拒
- **WHEN** 在 pending_approval 或 rejected 状态下直接调用本地执行器
- **THEN** 写入被拒绝，merchant 数据不变

### Requirement: 仅写本地商家库
批准后的写操作 MUST 只写入 `merchant` schema 白名单表与动作类型。系统 MUST NOT 修改 Olist 原始表与问数视图。系统 MUST NOT 写入或宣称「已在平台上架 / 已真实扣减库存 / 已同步淘宝或天猫」等虚假线上状态。本地调价方案与标题草稿均为本地记录；标题草稿为新建，因 Olist 无原商品标题。

#### Scenario: 批准后 Olist 不变
- **WHEN** 用户批准并成功写入本地调价方案或标题草稿
- **THEN** Olist 原始表行数与内容保持不变，仅 merchant 表增加对应记录

#### Scenario: 非法动作类型拒绝
- **WHEN** 执行单 action_type 不在白名单或 payload 未通过 schema 校验
- **THEN** 系统拒绝执行该写入

