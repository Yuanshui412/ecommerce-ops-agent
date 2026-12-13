# 评测问题集与输出（开发用）

## 问数

- `query_questions.dev.jsonl`：100 题开发集，不是正式验收结论。
- 字段：`id`、`question`、`role`、`seller_id`、`expected_behavior`、`standard_sql`、`tags`、`split`。
- 跑法：`python scripts/eval_query.py --split all --out eval/<新文件>.json`
- 报告含 `official_evaluation`（开发集为 false）、模型名、口径版本、提示词版本、时间。
- followup `dev-q-086`–`090` 单独统计，多轮为 P1 未实现。

## 分析与执行

- `analysis_exec_questions.dev.jsonl`：≥30 题，覆盖有依据分析、伪原因拒答、建议越界、审批拦截、拒绝不写、批准仅写本地且 Olist 不变等。
- 跑法：`python scripts/eval_analysis_exec.py --out eval/<新文件>.json`
- 批准/拒绝由脚本调用本地 `decide_ticket` **模拟**人工审批，仅用于评测，不表示产品跳过审批门。

## 失败归档

- `python scripts/archive_failures.py --query-report ... --analysis-report ... --out eval/failure_archive/...`
- 按 `fail_stage` 分组；案例含 `trace_id` / `analysis_id` / `ticket_id` 以便回溯。

**不要**把未运行或开发集匹配数写成正确率。
