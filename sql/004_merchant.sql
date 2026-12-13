-- Local merchant execution tables (writable). No FK into olist.

CREATE TABLE IF NOT EXISTS merchant.followups (
  id BIGSERIAL PRIMARY KEY,
  object_type TEXT NOT NULL,
  object_id TEXT NOT NULL,
  seller_id TEXT,
  priority TEXT,
  reason_summary TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  basis_refs JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS merchant.price_plans (
  id BIGSERIAL PRIMARY KEY,
  product_id TEXT NOT NULL,
  seller_id TEXT NOT NULL,
  proposed_price NUMERIC NOT NULL,
  currency TEXT NOT NULL DEFAULT 'BRL',
  basis_refs JSONB,
  active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS merchant.title_drafts (
  id BIGSERIAL PRIMARY KEY,
  product_id TEXT NOT NULL,
  seller_id TEXT NOT NULL,
  draft_text TEXT NOT NULL,
  basis_refs JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS merchant.action_items (
  id BIGSERIAL PRIMARY KEY,
  body TEXT NOT NULL,
  role TEXT,
  seller_id TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  basis_refs JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS merchant.execution_tickets (
  id BIGSERIAL PRIMARY KEY,
  action_type TEXT NOT NULL,
  payload JSONB NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending_approval',
  analysis_id TEXT,
  basis_summary TEXT,
  decision_note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  decided_at TIMESTAMPTZ,
  executed_at TIMESTAMPTZ,
  error TEXT,
  expires_at TIMESTAMPTZ DEFAULT (NOW() + INTERVAL '7 days'),
  CONSTRAINT execution_tickets_status_chk CHECK (
    status IN ('pending_approval', 'approved', 'rejected', 'executed', 'failed')
  )
);
