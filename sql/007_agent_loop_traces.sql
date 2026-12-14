-- PRD 2.0 agent loop tracing extensions (nullable for backward compatibility)

ALTER TABLE agent_ops.query_traces ADD COLUMN IF NOT EXISTS turn_id TEXT;
ALTER TABLE agent_ops.query_traces ADD COLUMN IF NOT EXISTS pi_started BOOLEAN;
ALTER TABLE agent_ops.query_traces ADD COLUMN IF NOT EXISTS outer_tool_calls INTEGER;
ALTER TABLE agent_ops.query_traces ADD COLUMN IF NOT EXISTS stop_reason TEXT;
ALTER TABLE agent_ops.query_traces ADD COLUMN IF NOT EXISTS tool_calls JSONB;

ALTER TABLE agent_ops.analysis_traces ADD COLUMN IF NOT EXISTS turn_id TEXT;
ALTER TABLE agent_ops.analysis_traces ADD COLUMN IF NOT EXISTS pi_started BOOLEAN;
ALTER TABLE agent_ops.analysis_traces ADD COLUMN IF NOT EXISTS outer_tool_calls INTEGER;
ALTER TABLE agent_ops.analysis_traces ADD COLUMN IF NOT EXISTS stop_reason TEXT;
ALTER TABLE agent_ops.analysis_traces ADD COLUMN IF NOT EXISTS tool_calls JSONB;
ALTER TABLE agent_ops.analysis_traces ADD COLUMN IF NOT EXISTS intent JSONB;
