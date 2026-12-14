## Purpose

规定 Pi 外层工具循环、业务工具白名单、服务端范围绑定，以及有上限的重试。

## ADDED Requirements

### Requirement: Pi 选工具，Python 管真相与写库
系统 SHALL 让 Pi 只选择业务工具并组织自然语言。口径校验、SQL 只读校验、商家数据范围、重试上限、待审批执行单和写库 MUST 以 Python 服务的结构化结果为准。自然语言组织 MUST NOT 覆盖数字、口径、结论依据和待审批内容。批准、拒绝和写库 MUST NOT 做成工具，MUST 只走 `POST /tickets/{id}/decision`。

#### Scenario: 文字与结构化结果冲突
- **WHEN** Pi 组织的回答文字与 Python 返回的结构化数字、口径、依据或待审批内容不一致
- **THEN** 对外结果以 Python 结构化结果为准，不采用冲突文字中的数字或待审批内容

#### Scenario: 批准不是工具
- **WHEN** 模型或 Pi 试图批准、拒绝或直接写库
- **THEN** 该动作不是已注册业务工具，本地商家库不因此被写入；批准或拒绝仍只能由 `POST /tickets/{id}/decision` 完成

### Requirement: 业务工具白名单
外层循环 SHALL 只向模型暴露四个业务工具：查指标口径、问数、经营分析、生成经营报告。Pi 默认的文件和命令工具 MUST NOT 可被模型调用。建议 MUST 包含在分析里，MUST NOT 另拆建议工具。待审批执行单 MUST 由现有逻辑在分析或报告结果中生成。

#### Scenario: 只注册业务工具
- **WHEN** 服务端启动 Pi 外层循环
- **THEN** 模型可调用的工具只有查指标口径、问数、经营分析、生成经营报告，默认的 `read`、`bash`、`edit`、`write` 不可调用

### Requirement: 本机 HTTP 与服务端范围
Pi 注册的业务工具 SHALL 经本机 HTTP 调用 Python。每个工具 MUST 有固定输入输出，参数不合法 MUST 拒绝。角色和卖家范围 MUST 由服务端按当前请求带入，模型 MUST NOT 填写或改写。查指标口径 MUST 包装现有 YAML 口径目录，MUST NOT 为此新增面向浏览器的产品接口。

#### Scenario: 模型不能改卖家
- **WHEN** 工具参数中出现与当前请求不同的 role 或 seller_id
- **THEN** 服务端不采用该参数，按当前请求绑定的范围执行或拒绝该调用

#### Scenario: 口径工具只读目录
- **WHEN** Pi 调用查指标口径
- **THEN** 返回现有 YAML 口径目录中的指标定义与默认过滤等只读信息

### Requirement: 有上限重试与外层步数
问数 SQL 生成 SHALL 最多重试 2 次。校验或执行失败后的修复 SHALL 最多重试 2 次，且与生成预算分开。分析结论合成 SHALL 最多重试 2 次。其他工具 SHALL 最多重试 2 次，且只重试可恢复错误。口径不支持、越权、参数错误、审批未通过 MUST NOT 重试。外层循环每轮用户提问 SHALL 最多 8 次工具调用；到达上限 MUST 停止并说明停在哪一步。8 是设计上限，不是实测值。

#### Scenario: 不可恢复错误不重试
- **WHEN** 工具因口径不支持、越权、参数错误或审批未通过而失败
- **THEN** 系统不重试该失败，并说明失败原因

#### Scenario: 外层达到 8 次
- **WHEN** 同一轮用户提问的业务工具调用达到 8 次
- **THEN** 外层循环停止，回答说明停在哪一步
