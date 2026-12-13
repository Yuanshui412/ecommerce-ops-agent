# 数据库运行说明

本项目使用 PostgreSQL 14+，同一实例三个 schema：

| Schema | 用途 | 应用权限 |
| --- | --- | --- |
| `olist` | 原始 8 表 + 问数视图 | 只读（`ecom_readonly` / `ecom_app` 均不可写） |
| `merchant` | 本地执行结果 | `ecom_app` 可写 |
| `agent_ops` | 追踪与评测元数据 | `ecom_app` 可写 |

## 方式 A：Docker Compose（可选）

仓库根目录有 `docker-compose.yml`，**仅**启动 PostgreSQL 16。

前置：本机 Docker Desktop 已安装且服务在运行。

```bash
docker compose up -d
```

默认：

- host port `5432`
- database `ecommerce_ops`
- user/password `postgres` / `postgres`

然后：

```bash
set ADMIN_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/ecommerce_ops
python scripts/init_db.py --verify-readonly
```

并把 `.env` 中的 `DATABASE_URL` / `DATABASE_URL_READONLY` 配成 `ecom_app` / `ecom_readonly`（密码见 `sql/001_roles_and_schemas.sql`，请在真实环境改掉 `change_me`）。

## 方式 B：本机已安装的 PostgreSQL 14+

1. 创建数据库：`CREATE DATABASE ecommerce_ops;`
2. 用超级用户连接串执行 `python scripts/init_db.py --verify-readonly`
3. 确认 `ecom_readonly` 对 `olist` 的 INSERT 被拒绝

若本机 `C:\Program Files\PostgreSQL\16` 为空或未安装服务，需要先安装 PostgreSQL 或启用 Docker Desktop；**本仓库脚本不会自动安装系统级软件。**

## 验证只读隔离

`scripts/init_db.py --verify-readonly` 会用 `DATABASE_URL_READONLY` 尝试写入 `olist.import_meta`，期望被拒绝。
