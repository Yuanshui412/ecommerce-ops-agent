-- Tracing and evaluation metadata

CREATE TABLE IF NOT EXISTS agent_ops.query_traces (
  trace_id TEXT PRIMARY KEY,
  question TEXT,
  role TEXT,
  seller_id TEXT,
  intent JSONB,
  sql TEXT,
  validation JSONB,
  retries INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL,
  fail_stage TEXT,
  latency_ms INTEGER,
  result_preview JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_ops.analysis_traces (
  analysis_id TEXT PRIMARY KEY,
  question TEXT,
  query_trace_ids JSONB,
  findings JSONB,
  suggestions JSONB,
  blocked_ungrounded BOOLEAN DEFAULT FALSE,
  status TEXT NOT NULL,
  fail_stage TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_ops.execution_traces (
  id BIGSERIAL PRIMARY KEY,
  ticket_id BIGINT,
  decision TEXT,
  payload JSONB,
  result JSONB,
  error TEXT,
  analysis_id TEXT,
  related_trace_ids JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_ops.eval_runs (
  run_id TEXT PRIMARY KEY,
  suite TEXT NOT NULL,
  model_name TEXT,
  metric_catalog_version TEXT,
  prompt_version TEXT,
  started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at TIMESTAMPTZ,
  summary JSONB,
  notes TEXT
);
