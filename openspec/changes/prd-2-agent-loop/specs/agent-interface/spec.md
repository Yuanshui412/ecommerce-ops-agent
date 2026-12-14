## ADDED Requirements

### Requirement: 浏览器只经 FastAPI 接入 Pi 外层循环
浏览器 SHALL 只调用现有 FastAPI。`POST /ask` 的入参轮廓保持 `question`、`role`、`seller_id`、`session_id`、`as_of_date`。服务端在意图识别和范围检查之后，仅对需要业务工具的请求在内部启动 Pi。浏览器 MUST NOT 直接连接 Pi。问数和报告的图表 MUST 由前端按结果形态渲染，图表数值 MUST 与同次返回的已校验查询结果一致。系统 MUST NOT 把图表专用接口字段作为必达。

#### Scenario: 浏览器不直连 Pi
- **WHEN** 用户在前端提问
- **THEN** 前端只请求 FastAPI，不连接 Pi

#### Scenario: 图表不依赖模型字段
- **WHEN** `POST /ask` 返回已校验的 `columns` 和 `rows`
- **THEN** 前端代码据此决定是否画图以及图类型；响应不要求模型生成的图表字段
