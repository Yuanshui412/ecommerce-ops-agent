## MODIFIED Requirements

### Requirement: 结构化意图与路由
系统 SHALL 在进入取数、分析或工具循环前输出结构化意图，至少包含：route、metrics、时间范围或原话、对比对象、维度/过滤/排序/limit、analysis_focus、assumptions、追问或 unsupported 原因。route MUST 属于：`query`、`analyze`、`clarify`、`unsupported`、`irrelevant`、`execute_followup`、`report`。`scope`（角色与 seller_id）MUST 仅由系统根据**当前请求**的 role / seller_id 填入，不得信任模型输出，也 MUST NOT 从会话中保存的上一轮意图复制为权限来源。意图识别 MUST 放在进入工具之前，由现有 Python 路由完成，MUST NOT 作为模型可自由调用的工具。

#### Scenario: 纯问数路由
- **WHEN** 用户提出可回答的单指标经营问题且必要条件齐全
- **THEN** route 为 query，并带上指标与时间等信息进入问数支路

#### Scenario: 分析类路由
- **WHEN** 用户提出「为什么某月销售额比上月低」类问题
- **THEN** route 为 analyze，并进入分析支路

#### Scenario: 会话不能改写 scope
- **WHEN** 请求携带 session_id，且会话中存有上一轮意图，同时当前请求 role/seller_id 由调用方给出
- **THEN** 合并后的意图 scope 仍等于当前请求的 role/seller_id；若模型或会话载荷中出现其它 seller_id/role，系统忽略之

#### Scenario: 报告请求
- **WHEN** 用户在对话中要求生成经营报告，且该请求不需要追问、也不是不支持或无关
- **THEN** route 为 `report`，随后才允许启动 Pi 外层循环

#### Scenario: 范围仍由服务端填入
- **WHEN** 模型输出中带有 role 或 seller_id
- **THEN** 系统忽略模型给出的范围，scope 仍等于当前请求的角色和卖家

## ADDED Requirements

### Requirement: 直接返回的路由不启动 Pi
当 route 为 `clarify`、`unsupported` 或 `irrelevant` 时，系统 SHALL 直接返回，MUST NOT 启动 Pi。当 route 为 `execute_followup` 时，系统 SHALL 不启动 Pi，保持现有直接返回，且 MUST NOT 写库。

#### Scenario: 追问不启动 Pi
- **WHEN** 意图识别结果为 `clarify`
- **THEN** 系统返回追问，并且不启动 Pi

#### Scenario: 不支持或无关不启动 Pi
- **WHEN** 意图识别结果为 `unsupported` 或 `irrelevant`
- **THEN** 系统直接返回，并且不启动 Pi

#### Scenario: 执行跟进不启动 Pi
- **WHEN** 意图识别结果为 `execute_followup`
- **THEN** 系统不启动 Pi，保持现有直接返回，并且不写库
