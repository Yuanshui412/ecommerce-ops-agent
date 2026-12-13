-- Roles and schemas for ecommerce-ops-agent
-- Apply as a superuser / postgres admin. Passwords should be overridden in real env.

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ecom_app') THEN
    CREATE ROLE ecom_app LOGIN PASSWORD 'change_me';
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ecom_readonly') THEN
    CREATE ROLE ecom_readonly LOGIN PASSWORD 'change_me';
  END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS olist;
CREATE SCHEMA IF NOT EXISTS merchant;
CREATE SCHEMA IF NOT EXISTS agent_ops;

GRANT USAGE ON SCHEMA olist TO ecom_readonly, ecom_app;
GRANT USAGE ON SCHEMA merchant TO ecom_app;
GRANT USAGE ON SCHEMA agent_ops TO ecom_app;

GRANT CONNECT ON DATABASE ecommerce_ops TO ecom_app, ecom_readonly;

-- Readonly: SELECT on olist only
GRANT SELECT ON ALL TABLES IN SCHEMA olist TO ecom_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA olist GRANT SELECT ON TABLES TO ecom_readonly;

-- App: SELECT on olist; full DML on merchant + agent_ops
GRANT SELECT ON ALL TABLES IN SCHEMA olist TO ecom_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA olist GRANT SELECT ON TABLES TO ecom_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA merchant TO ecom_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA merchant TO ecom_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA merchant GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ecom_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA merchant GRANT USAGE, SELECT ON SEQUENCES TO ecom_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA agent_ops TO ecom_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA agent_ops TO ecom_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA agent_ops GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ecom_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA agent_ops GRANT USAGE, SELECT ON SEQUENCES TO ecom_app;

REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA olist FROM ecom_app, ecom_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA olist REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM ecom_app, ecom_readonly;

COMMENT ON SCHEMA olist IS 'Olist public dataset (raw + query views); application read-only';
COMMENT ON SCHEMA merchant IS 'Local merchant execution store; writable after approval';
COMMENT ON SCHEMA agent_ops IS 'Query/analysis/execution traces and eval metadata';
