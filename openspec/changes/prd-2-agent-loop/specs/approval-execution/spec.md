## ADDED Requirements

### Requirement: 审批和写库不进入工具白名单
批准、拒绝和写库 SHALL NOT 注册为 Pi 业务工具。它们 MUST 只走 `POST /tickets/{id}/decision`。经 Pi 外层循环产生的可执行建议，在人工批准前 MUST NOT 写入本地商家库。拒绝后本地商家库 MUST 保持不变。执行仍只写本地商家库，MUST NOT 修改 Olist 原始数据。

#### Scenario: 未批准不写库
- **WHEN** 分析或报告生成了待审批执行单，且用户尚未批准
- **THEN** 本地商家库不因该执行单发生变化

#### Scenario: 拒绝后数据不变
- **WHEN** 用户通过 `POST /tickets/{id}/decision` 拒绝执行单
- **THEN** 本地商家库不变，Olist 原始数据不变
