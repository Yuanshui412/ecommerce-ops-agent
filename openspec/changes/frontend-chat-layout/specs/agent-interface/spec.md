## ADDED Requirements

### Requirement: 三栏聊天布局
界面 SHALL 采用三栏聊天布局：左栏 SHALL 显示当前角色与范围（角色选择、卖家、可选基准日），MUST NOT 作为会话历史列表；中栏 SHALL 为聊天框，包含当前 session 内的问答轮次与底部输入框，用户在此提问、查看回答、继续追问，审批卡片 SHALL 出现在对应的对话轮次内；右栏 SHALL 为详情栏，默认收起，用户点击展开后显示所选轮次的详情。提问、收到回答或追问 MUST NOT 自动展开右栏。界面 SHALL 保持简约：MUST NOT 在主界面显示 session 徽标、请求状态行（如 `status=… route=…`）、trace_id/analysis_id 输入框，以及架构说明、session 切换说明、快捷键说明等次要说明文字；分区 MUST NOT 依赖「回答」「分析结论 findings」「建议 suggestions」等标题来说明内容。

#### Scenario: 首次进入为左栏加聊天框
- **WHEN** 用户打开界面且尚未操作
- **THEN** 左栏显示角色与卖家选择，中栏显示聊天区与输入框，右栏详情不可见

#### Scenario: 展开与收起右侧详情
- **WHEN** 用户点击右栏开关
- **THEN** 右栏展开并显示所选轮次的详情；再次点击后右栏收起

#### Scenario: 回答不会自动展开右栏
- **WHEN** 用户提问并收到回答，或继续追问
- **THEN** 回答显示在中栏，右栏保持收起

### Requirement: 用户内容与调试信息分层
中栏助手回答 SHALL 只显示用户关心的内容：回答文本或澄清问题、分析结论（findings 的 statement）、建议文本（suggestions 的 text），以及对话内审批卡片与回执。右栏详情 SHALL 显示所选轮次的结果表等明细，并包含一个默认折叠的调试区。调试区 SHALL 收纳给开发人员看的信息：SQL、口径/假设（assumptions）、status、route、fail_stage、retries、trace_id、analysis_id、query_trace_ids、findings 与建议的内部字段、审批 payload 与回执的原始 JSON、session_id、指定 trace_id / analysis_id 的查询入口，以及 `GET /traces/{trace_id}` 与 `GET /analyses/{analysis_id}` 返回的追踪摘要。调试区 MUST 默认折叠，只有用户点击展开后才显示。上次前端变更要求界面展示的回答、口径、SQL、结果表、分析结论、建议、审批回执与追踪摘要 MUST 仍然可达，只是分布在对话、右栏详情与调试区中。

#### Scenario: 问数结果默认不显示调试信息
- **WHEN** 用户完成一次问数提问并收到含 SQL、assumptions、结果表与 trace_id 的回答
- **THEN** 中栏显示回答文本，页面上看不到 SQL、口径/假设与 trace_id；展开右栏后看到结果表，调试区仍折叠；再展开调试区后看到 SQL、口径/假设与 trace_id

#### Scenario: 分析结论与建议面向用户
- **WHEN** 用户完成一次分析提问并收到 findings 与 suggestions
- **THEN** 中栏显示结论 statement 与建议 text，不显示 metric_id、evidence_ids、kind、basis_finding_ids 等内部字段；这些内部字段在展开调试区后可见

#### Scenario: 对话内审批与回执
- **WHEN** 用户在对话内的审批卡片上批准或拒绝
- **THEN** 请求仍调用 `POST /tickets/{id}/decision` 并携带 role 与 seller_id，卡片内显示一行回执文字；批准表明写入本地商家库，拒绝表明未写库；回执原始 JSON 默认不可见

#### Scenario: 在调试区查看追踪摘要
- **WHEN** 开发人员展开右栏与调试区，查看最近一次或指定的 trace_id / analysis_id
- **THEN** 界面调用对应 GET 接口并在调试区展示追踪摘要

### Requirement: 布局调整不改变后端与既有行为
本布局调整 MUST 沿用现有接口 `POST /ask`、`POST /tickets/{id}/decision`、`GET /tickets/{id}`、`GET /traces/{trace_id}`、`GET /analyses/{analysis_id}`，MUST NOT 要求后端新增路由或改变响应语义。同一 session 多轮追问、切换角色或卖家时更换 `session_id`、商家范围与审批门由后端强制、保留 `static/index.html`、不做图表与完整历史会话产品等既有要求 MUST 继续成立。前端验收 SHALL 优先使用响应夹具或 mock，MUST NOT 为验证布局调用真实大模型。

#### Scenario: 布局调整后追问仍复用会话
- **WHEN** 用户在新布局中先提问，再发送依赖上文的追问
- **THEN** 第二次 `POST /ask` 携带同一 session_id，新一轮回答追加在中栏对话中

#### Scenario: 布局调整后切换卖家更换会话
- **WHEN** 用户在左栏把卖家从 A 改为 B 后继续提问
- **THEN** 界面使用新的 session_id，清空 A 的对话与右栏详情
