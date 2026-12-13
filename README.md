# 电商经营分析与执行 Agent

基于 **Olist Brazilian E-Commerce 公开数据集** 的经营问数 / 分析 / 本地审批执行原型。

## 重要声明

- 数据来源：Kaggle *Brazilian E-Commerce Public Dataset by Olist*
- 数据许可：**CC BY-NC-SA 4.0**（非商业；衍生作品需相同许可；**不得商用**）
- **不是**淘宝、天猫或任何真实线上店铺接入
- 执行只写入本地 PostgreSQL `merchant` schema，且必须先人工批准；拒绝不写库；**不修改** Olist 原始表
- 本地标题草稿为**新建草稿**（Olist 无原商品标题），文案不得宣称「已同步平台」
- **正确率 / 合格率只报告实测结果**；未跑评测时文档不写虚构百分比；`official_evaluation` 字段保持如实

## 当前进度（OpenSpec M1–M5 实现，非最终验收）

已落地（以 `openspec/changes/ecommerce-ops-agent/tasks.md` 勾选为准，勾选≠验收通过）：

1. 数据导入、问数视图、口径目录
2. 意图路由与只读问数引擎 + 开发用问数评测
3. 分析引擎与建议（有依据校验；可执行建议先挂 pending_approval）
4. 审批门与本地执行（批准后写 merchant；商家范围隔离）
5. 分析/执行评测集、失败案例归档、评测元数据

P1 已验收通过，变更已归档为 openspec/changes/archive/2026-12-13-p1-multi-turn-and-metric-direct-query：多轮追问（session_id + 上一轮意图合并；scope 只来自当前请求）与 POST /metrics/query 结构化指标直查（复用口径与问数引擎；AnalysisFetcher 仍进程内）。followup 086–090 需真实两轮评测，耗 key 前须审核同意。正确率只写实测。数据 CC BY-NC-SA 4.0；非淘宝/天猫店铺。

## 环境

1. Python 3.11+
2. PostgreSQL 14+（可用 `docker compose up -d` 仅启动数据库）
3. Olist 八张 CSV 放到 `data/olist/`（见该目录 README；许可 CC BY-NC-SA 4.0）
4. 复制 `.env.example` 为 `.env`；完整问数/分析需配置 `LLM_API_KEY` 等

## 快速开始

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
copy .env.example .env

# 数据库就绪后：
python scripts/init_db.py --verify-readonly
python scripts/import_olist.py

# 确定性单测：
pytest -q

# 进程内提问：
python -m ecommerce_ops_agent.cli ask "上个月商品销售额多少" --role ops

# HTTP 与界面（开发样例）：
uvicorn ecommerce_ops_agent.api:app --reload
# 浏览器打开 http://127.0.0.1:8000/
```


## 新前端（shadcn SPA）

独立目录 `web/`。先启动后端，再启动前端：

```powershell
# 仓库根目录
.venv\Scripts\activate
uvicorn ecommerce_ops_agent.api:app --reload --port 8000

# 另一终端
cd web
npm install
npm run dev
```

浏览器打开 Vite 提示的地址（默认 `http://127.0.0.1:5173/`）。开发代理把 `/ask`、`/tickets`、`/traces`、`/analyses` 转到 `http://127.0.0.1:8000`。原生样例页仍由 `GET /` 返回 `static/index.html`。详见 `web/README.md`。

## 评测（只报告实测）

```bash
# 问数开发集（100 题）；结果另存，勿覆盖历史文件
python scripts/eval_query.py --split all --out eval/query_eval.official.dev.after_section9.all.json

# 分析与执行开发集（≥30 题）
python scripts/eval_analysis_exec.py --out eval/analysis_exec_eval.after_section9.json

# 失败案例按 fail_stage 归档（可回溯 trace/analysis/ticket）
python scripts/archive_failures.py --query-report eval/query_eval.official.dev.after_section9.all.json --analysis-report eval/analysis_exec_eval.after_section9.json --out eval/failure_archive/failures.after_section9.json
```

报告中的匹配数 / 通过数是**当次实测**，`official_evaluation` 在开发集上为 `false`。不要把开发集匹配数写成正确率或验收结论。followup 题（086–090）为 P1 多轮，单独列出，不视为已实现。

## 简历表述注意

- 可写：基于公开 Olist 数据的本地问数 / 分析 / 审批执行原型；评测数字来自某次实测报告文件
- 不可写：已接入淘宝/天猫；已在平台改价/上架；未跑评测却写正确率；把开发集匹配数写成线上准确率

## 目录结构

- `src/ecommerce_ops_agent/` 应用代码（问数、分析、审批执行、API）
- `web/` 独立前端（Vite + React + shadcn；开发代理调用后端）
- `static/index.html` 原生样例页（新前端验收前保留；`GET /` 仍返回它）
- `config/metrics.yaml` 口径目录；`config/forbidden_terms.yaml` 禁止维度；`config/prompt_versions.yaml` 提示词版本元数据
- `sql/` 角色、schema、视图、merchant、agent_ops
- `scripts/` 初始化、导入、问数评测、分析执行评测、失败归档
- `eval/` 问题集与评测输出（开发用）
- `data/olist/` CSV 放置处（不入库）
- `openspec/changes/ecommerce-ops-agent/` 变更规划

## 数据库说明

见 `docs/DATABASE.md`（连接方式、角色、Docker Compose 可选步骤）。
