# web — 电商经营 Agent 前端

独立前端工程：Vite + React + TypeScript + Tailwind CSS + shadcn/ui。

通过 HTTP 调用现有后端，**不改后端语义**。开发期用 Vite 代理，不为前端加 CORS。

## 启动

先启动后端（仓库根目录）：

```powershell
.venv\Scripts\activate
uvicorn ecommerce_ops_agent.api:app --reload --port 8000
```

再启动本前端：

```powershell
cd web
npm install
npm run dev
```

浏览器打开终端提示的本地地址（默认 `http://127.0.0.1:5173/`）。

代理：`/ask`、`/tickets`、`/traces`、`/analyses` → `http://127.0.0.1:8000`。

原生样例页仍由后端 `GET /` 返回 `static/index.html`，新前端验收前保留。

## 常用命令

```powershell
npm run dev       # 开发
npm run build     # 类型检查 + 生产构建
npm run preview   # 预览构建产物
npm test          # vitest（夹具/mock，不调用真实模型）
```

## 覆盖能力

- 角色 / 卖家 / 可选基准日；商家未填卖家时前端提示且不发送
- 提问与当前 session 线程；切换角色或卖家更换 session_id
- 回答、口径、SQL、结果表、findings、suggestions
- 审批卡片：备注、批准（二次确认）、拒绝、回执；请求带 role / seller_id
- 问数追踪 / 分析追踪 Sheet 摘要
- 多轮追问（同一 session_id）

不做：图表、BI、完整历史会话产品、登录、直查表单（`POST /metrics/query` 非必达）。
